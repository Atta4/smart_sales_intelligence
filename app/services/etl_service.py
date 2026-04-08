"""
ETL Service
Handles: CSV parsing → schema detection → cleaning → PostgreSQL loading
This is the brain of the data pipeline.
"""
import os
import re
import logging
from datetime import datetime

import pandas as pd
import numpy as np
from sqlalchemy import text, inspect

from app import db
from app.models import IngestionLog, DynamicTable

logger = logging.getLogger(__name__)


# ════════════════════════════════════════════════════════════════
# SCHEMA DETECTION
# ════════════════════════════════════════════════════════════════

def detect_column_type(series: pd.Series) -> dict:
    """
    Detect the type of a pandas Series.
    Returns: {python_type, pg_type, nullable_pct, sample_values}
    """
    non_null = series.dropna()
    total = len(series)
    null_count = total - len(non_null)
    null_pct = round(null_count / total * 100, 1) if total > 0 else 0

    sample = non_null.head(5).astype(str).tolist()

    if len(non_null) == 0:
        return {'python_type': 'text', 'pg_type': 'TEXT', 'null_pct': 100.0, 'sample': sample}

    # ── Try DATE ─────────────────────────────────────────────────
    date_patterns = [
        r'^\d{4}-\d{2}-\d{2}$',
        r'^\d{2}/\d{2}/\d{4}$',
        r'^\d{2}-\d{2}-\d{4}$',
        r'^\d{4}/\d{2}/\d{2}$',
    ]
    str_vals = non_null.astype(str).str.strip()
    if any(str_vals.str.match(p).mean() > 0.8 for p in date_patterns):
        return {'python_type': 'date', 'pg_type': 'DATE', 'null_pct': null_pct, 'sample': sample}

    # ── Try DATETIME ──────────────────────────────────────────────
    if str_vals.str.contains(r'\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}').mean() > 0.7:
        return {'python_type': 'datetime', 'pg_type': 'TIMESTAMP', 'null_pct': null_pct, 'sample': sample}

    # ── Try BOOLEAN ───────────────────────────────────────────────
    bool_vals = {'true', 'false', 'yes', 'no', '1', '0', 't', 'f'}
    if set(str_vals.str.lower().unique()) <= bool_vals:
        return {'python_type': 'bool', 'pg_type': 'BOOLEAN', 'null_pct': null_pct, 'sample': sample}

    # ── Try NUMERIC ───────────────────────────────────────────────
    cleaned = str_vals.str.replace(',', '', regex=False).str.replace('$', '', regex=False).str.strip()
    numeric_mask = pd.to_numeric(cleaned, errors='coerce').notna()
    if numeric_mask.mean() > 0.85:
        has_decimal = cleaned[numeric_mask].str.contains(r'\.').any()
        max_val = pd.to_numeric(cleaned[numeric_mask], errors='coerce').max()
        if has_decimal:
            pg_type = 'DECIMAL(18,4)'
            py_type = 'float'
        elif max_val is not None and max_val > 2_147_483_647:
            pg_type = 'BIGINT'
            py_type = 'int'
        else:
            pg_type = 'INTEGER'
            py_type = 'int'
        return {'python_type': py_type, 'pg_type': pg_type, 'null_pct': null_pct, 'sample': sample}

    # ── TEXT ──────────────────────────────────────────────────────
    max_len = non_null.astype(str).str.len().max()
    if max_len > 500:
        pg_type = 'TEXT'
    else:
        pg_type = f'VARCHAR({min(int(max_len * 2 + 10), 500)})'
    return {'python_type': 'text', 'pg_type': pg_type, 'null_pct': null_pct, 'sample': sample}


def detect_schema(df: pd.DataFrame) -> list:
    """
    Auto-detect schema for entire DataFrame.
    Returns list of column info dicts.
    """
    schema = []
    for col in df.columns:
        info = detect_column_type(df[col])
        info['name'] = col
        info['safe_name'] = _safe_column_name(col)
        schema.append(info)
    return schema


def _safe_column_name(name: str) -> str:
    """Convert column name to safe SQL identifier"""
    safe = re.sub(r'[^\w]', '_', str(name).strip().lower())
    safe = re.sub(r'_+', '_', safe).strip('_')
    if safe and safe[0].isdigit():
        safe = 'col_' + safe
    return safe or 'column'


# ════════════════════════════════════════════════════════════════
# ETL PIPELINE
# ════════════════════════════════════════════════════════════════

class ETLPipeline:
    """
    Full ETL pipeline:
    1. Parse CSV
    2. Detect schema
    3. Clean data
    4. Create PostgreSQL table dynamically
    5. Bulk insert
    6. Log results
    """

    def __init__(self, filepath: str, table_name: str, user_id: int = None,
                 null_strategy: str = 'fill_mean',
                 dup_strategy: str = 'remove',
                 normalize_text: bool = True):
        self.filepath = filepath
        self.table_name = _safe_column_name(table_name)
        self.user_id = user_id
        self.null_strategy = null_strategy
        self.dup_strategy = dup_strategy
        self.normalize_text = normalize_text
        self.log_entry = None
        self.schema = []
        self.df = None

    # ── Step 1: Parse ─────────────────────────────────────────────
    def parse(self) -> dict:
        logger.info(f"[ETL] Parsing: {self.filepath}")
        try:
            # Try different encodings
            for enc in ['utf-8', 'latin-1', 'cp1252']:
                try:
                    self.df = pd.read_csv(self.filepath, encoding=enc, low_memory=False)
                    break
                except UnicodeDecodeError:
                    continue

            if self.df is None:
                raise ValueError("Could not decode CSV file")

            rows, cols = self.df.shape
            logger.info(f"[ETL] Parsed {rows} rows × {cols} columns")
            return {'rows': rows, 'columns': list(self.df.columns)}
        except Exception as e:
            raise RuntimeError(f"Parse failed: {str(e)}")

    # ── Step 2: Validate & detect schema ─────────────────────────
    def validate(self) -> list:
        logger.info("[ETL] Detecting schema...")
        self.schema = detect_schema(self.df)

        # Rename columns to safe names
        rename_map = {s['name']: s['safe_name'] for s in self.schema}
        self.df.rename(columns=rename_map, inplace=True)
        for s in self.schema:
            s['name'] = s['safe_name']

        logger.info(f"[ETL] Schema: {[(s['name'], s['pg_type']) for s in self.schema]}")
        return self.schema

    # ── Step 3: Clean ─────────────────────────────────────────────
    def clean(self) -> dict:
        logger.info(f"[ETL] Cleaning (null={self.null_strategy}, dup={self.dup_strategy})")
        original_count = len(self.df)
        stats = {'duplicates_removed': 0, 'nulls_filled': 0, 'rows_dropped': 0}

        # Remove duplicates
        if self.dup_strategy == 'remove':
            before = len(self.df)
            self.df.drop_duplicates(inplace=True)
            stats['duplicates_removed'] = before - len(self.df)

        # Handle nulls
        if self.null_strategy == 'drop':
            before = len(self.df)
            self.df.dropna(how='any', inplace=True)
            stats['rows_dropped'] = before - len(self.df)

        elif self.null_strategy == 'fill_mean':
            for s in self.schema:
                col = s['name']
                if col not in self.df.columns:
                    continue
                if s['python_type'] in ('int', 'float'):
                    mean_val = pd.to_numeric(self.df[col], errors='coerce').mean()
                    if pd.notna(mean_val):
                        self.df[col].fillna(mean_val, inplace=True)
                        stats['nulls_filled'] += self.df[col].isna().sum()
                else:
                    mode_vals = self.df[col].mode()
                    if len(mode_vals) > 0:
                        self.df[col].fillna(mode_vals[0], inplace=True)

        elif self.null_strategy == 'fill_zero':
            for s in self.schema:
                col = s['name']
                if col not in self.df.columns:
                    continue
                if s['python_type'] in ('int', 'float'):
                    self.df[col].fillna(0, inplace=True)
                else:
                    self.df[col].fillna('', inplace=True)

        # Normalize text columns
        if self.normalize_text:
            for s in self.schema:
                if s['python_type'] == 'text':
                    col = s['name']
                    if col in self.df.columns:
                        self.df[col] = self.df[col].astype(str).str.strip().str.lower()

        # Cast numeric columns
        for s in self.schema:
            col = s['name']
            if col not in self.df.columns:
                continue
            if s['python_type'] == 'int':
                self.df[col] = pd.to_numeric(self.df[col], errors='coerce').fillna(0).astype('Int64')
            elif s['python_type'] == 'float':
                self.df[col] = pd.to_numeric(self.df[col], errors='coerce').fillna(0.0)
            elif s['python_type'] in ('date', 'datetime'):
                self.df[col] = pd.to_datetime(self.df[col], errors='coerce')

        logger.info(f"[ETL] Clean done: {stats}")
        return stats

    # ── Step 4: Create table in PostgreSQL ────────────────────────
    def create_table(self):
        logger.info(f"[ETL] Creating table: {self.table_name}")
        columns_sql = ',\n    '.join(
            f"{s['name']} {s['pg_type']}" for s in self.schema
        )
        ddl = f"""
            CREATE TABLE IF NOT EXISTS {self.table_name} (
                id         SERIAL PRIMARY KEY,
                {columns_sql},
                ingested_at TIMESTAMP DEFAULT NOW()
            );
        """
        with db.engine.connect() as conn:
            conn.execute(text(f"DROP TABLE IF EXISTS {self.table_name}"))
            conn.execute(text(ddl))
            conn.commit()
        logger.info(f"[ETL] Table created: {self.table_name}")

    # ── Step 5: Bulk insert ───────────────────────────────────────
    def load(self) -> int:
        logger.info(f"[ETL] Loading {len(self.df)} rows into {self.table_name}")

        # Convert to plain Python types for psycopg2
        clean_df = self.df.copy()
        for col in clean_df.columns:
            clean_df[col] = clean_df[col].where(pd.notna(clean_df[col]), None)

        clean_df.to_sql(
            self.table_name,
            db.engine,
            if_exists='replace',
            index=False,
            method='multi',
            chunksize=500
        )

        logger.info(f"[ETL] Loaded {len(clean_df)} rows")
        return len(clean_df)

    # ── Full pipeline ─────────────────────────────────────────────
    def run(self) -> dict:
        """Run full ETL and return summary"""
        result = {
            'status': 'pending',
            'table_name': self.table_name,
            'rows_total': 0,
            'rows_loaded': 0,
            'rows_skipped': 0,
            'schema': [],
            'clean_stats': {},
            'error': None,
            'sql_ddl': ''
        }

        # Create ingestion log entry
        self.log_entry = IngestionLog(
            filename=os.path.basename(self.filepath),
            table_name=self.table_name,
            status='running',
            uploaded_by=self.user_id
        )
        db.session.add(self.log_entry)
        db.session.commit()

        try:
            # Step 1
            parse_info = self.parse()
            result['rows_total'] = parse_info['rows']

            # Step 2
            schema = self.validate()
            result['schema'] = schema

            # Step 3
            clean_stats = self.clean()
            result['clean_stats'] = clean_stats

            # Step 4
            self.create_table()
            cols_sql = ',\n    '.join(f"{s['name']} {s['pg_type']}" for s in schema)
            result['sql_ddl'] = f"CREATE TABLE {self.table_name} (\n    id SERIAL PRIMARY KEY,\n    {cols_sql}\n);"

            # Step 5
            rows_loaded = self.load()
            result['rows_loaded'] = rows_loaded
            result['rows_skipped'] = result['rows_total'] - rows_loaded - clean_stats.get('rows_dropped', 0)
            result['status'] = 'done'

            # Register in dynamic_tables registry
            existing = DynamicTable.query.filter_by(table_name=self.table_name).first()
            if existing:
                existing.columns = schema
                existing.row_count = rows_loaded
                existing.updated_at = datetime.utcnow()
            else:
                dt = DynamicTable(
                    table_name=self.table_name,
                    display_name=self.table_name.replace('_', ' ').title(),
                    columns=schema,
                    row_count=rows_loaded,
                    source_file=os.path.basename(self.filepath),
                    created_by=self.user_id
                )
                db.session.add(dt)

            # Update log
            self.log_entry.status = 'done'
            self.log_entry.rows_total = result['rows_total']
            self.log_entry.rows_loaded = rows_loaded
            self.log_entry.columns = [s['name'] for s in schema]
            self.log_entry.schema_info = schema
            self.log_entry.completed_at = datetime.utcnow()
            db.session.commit()

            logger.info(f"[ETL] ✓ Pipeline complete: {rows_loaded} rows in {self.table_name}")

        except Exception as e:
            result['status'] = 'failed'
            result['error'] = str(e)
            if self.log_entry:
                self.log_entry.status = 'failed'
                self.log_entry.error_message = str(e)
                self.log_entry.completed_at = datetime.utcnow()
                db.session.commit()
            logger.error(f"[ETL] ✗ Pipeline failed: {e}")

        return result


# ════════════════════════════════════════════════════════════════
# QUERY HELPER — run raw SQL on dynamic tables
# ════════════════════════════════════════════════════════════════

def query_table(table_name: str, sql: str, params: dict = None) -> list:
    """Execute SQL on a dynamic table, return list of dicts"""
    # Safety: only allow SELECT
    clean_sql = sql.strip()
    if not clean_sql.upper().startswith('SELECT'):
        raise ValueError("Only SELECT queries are allowed")

    with db.engine.connect() as conn:
        result = conn.execute(text(clean_sql), params or {})
        rows = [dict(row._mapping) for row in result]
    return rows


def get_dataframe(table_name: str, limit: int = None) -> pd.DataFrame:
    """Load a dynamic table into a pandas DataFrame"""
    sql = f"SELECT * FROM {table_name}"
    if limit:
        sql += f" LIMIT {limit}"
    return pd.read_sql(sql, db.engine)


def get_table_stats(table_name: str) -> dict:
    """Get summary statistics for all numeric columns in a table"""
    df = get_dataframe(table_name)
    stats = {}
    for col in df.select_dtypes(include=[np.number]).columns:
        stats[col] = {
            'count': int(df[col].count()),
            'mean': round(float(df[col].mean()), 4),
            'median': round(float(df[col].median()), 4),
            'std': round(float(df[col].std()), 4),
            'min': round(float(df[col].min()), 4),
            'max': round(float(df[col].max()), 4),
            'sum': round(float(df[col].sum()), 4),
            'null_count': int(df[col].isna().sum())
        }
    return stats
