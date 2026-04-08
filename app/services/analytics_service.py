"""
Analytics Service
Revenue trends, top products, region performance, customer segmentation,
correlation analysis, KPI calculations — all using pandas + numpy.
"""
import logging
from collections import defaultdict

import numpy as np
import pandas as pd

from app.services.etl_service import get_dataframe

logger = logging.getLogger(__name__)


# ════════════════════════════════════════════════════════════════
# KPI CALCULATIONS
# ════════════════════════════════════════════════════════════════

def calculate_kpis(table_name: str, schema: list) -> dict:
    """Calculate top-level KPIs from a table"""
    df = get_dataframe(table_name)
    if df.empty:
        return {}

    num_cols = [s['name'] for s in schema if s['python_type'] in ('int', 'float')]
    text_cols = [s['name'] for s in schema if s['python_type'] == 'text']

    kpis = {
        'total_rows': len(df),
        'columns': len(df.columns),
        'numeric_columns': num_cols,
        'text_columns': text_cols,
    }

    # Revenue / primary metric
    rev_col = _find_col(num_cols, ['revenue', 'sales', 'amount', 'total', 'price', 'value'])
    if rev_col:
        kpis['total_revenue'] = round(float(df[rev_col].sum()), 2)
        kpis['avg_revenue'] = round(float(df[rev_col].mean()), 2)
        kpis['revenue_column'] = rev_col

    # Profit
    profit_col = _find_col(num_cols, ['profit', 'margin', 'net'])
    if profit_col:
        kpis['total_profit'] = round(float(df[profit_col].sum()), 2)
        kpis['profit_column'] = profit_col

    # Orders / quantity
    qty_col = _find_col(num_cols, ['quantity', 'qty', 'orders', 'units', 'count'])
    if qty_col:
        kpis['total_orders'] = int(df[qty_col].sum())
        kpis['quantity_column'] = qty_col
    else:
        kpis['total_orders'] = len(df)

    # Unique customers
    cust_col = _find_col(text_cols, ['customer', 'client', 'buyer', 'account'])
    if cust_col:
        kpis['unique_customers'] = int(df[cust_col].nunique())
        kpis['customer_column'] = cust_col

    # All numeric column sums
    kpis['column_sums'] = {
        col: round(float(df[col].sum()), 2)
        for col in num_cols
        if col in df.columns
    }

    return kpis


# ════════════════════════════════════════════════════════════════
# REVENUE TREND
# ════════════════════════════════════════════════════════════════

def revenue_trend(table_name: str, schema: list,
                  date_col: str = None, value_col: str = None,
                  period: str = 'month') -> dict:
    """
    Group a value column by time period.
    period: 'day' | 'week' | 'month' | 'quarter' | 'year'
    """
    df = get_dataframe(table_name)
    if df.empty:
        return {'labels': [], 'values': []}

    num_cols = [s['name'] for s in schema if s['python_type'] in ('int', 'float')]
    date_cols = [s['name'] for s in schema if s['python_type'] in ('date', 'datetime')]

    if not date_col:
        date_col = _find_col(date_cols, ['date', 'time', 'created', 'order_date', 'sale_date']) or (date_cols[0] if date_cols else None)
    if not value_col:
        value_col = _find_col(num_cols, ['revenue', 'sales', 'amount', 'total']) or (num_cols[0] if num_cols else None)

    if not date_col or not value_col:
        return {'labels': [], 'values': [], 'error': 'No date or value column found'}

    df[date_col] = pd.to_datetime(df[date_col], errors='coerce')
    df = df.dropna(subset=[date_col])

    freq_map = {'day': 'D', 'week': 'W', 'month': 'ME', 'quarter': 'QE', 'year': 'YE'}
    freq = freq_map.get(period, 'ME')

    grouped = df.groupby(pd.Grouper(key=date_col, freq=freq))[value_col].sum()
    grouped = grouped[grouped > 0]

    return {
        'labels': [str(k.date()) for k in grouped.index],
        'values': [round(float(v), 2) for v in grouped.values],
        'date_col': date_col,
        'value_col': value_col,
        'period': period
    }


# ════════════════════════════════════════════════════════════════
# TOP N AGGREGATION
# ════════════════════════════════════════════════════════════════

def top_n_by_column(table_name: str, schema: list,
                    group_col: str = None, value_col: str = None,
                    n: int = 10, ascending: bool = False) -> dict:
    """Get top N groups ranked by sum of value_col"""
    df = get_dataframe(table_name)
    if df.empty:
        return {'labels': [], 'values': []}

    num_cols = [s['name'] for s in schema if s['python_type'] in ('int', 'float')]
    text_cols = [s['name'] for s in schema if s['python_type'] == 'text']

    if not group_col:
        group_col = _find_col(text_cols, ['product', 'category', 'item', 'name']) or (text_cols[0] if text_cols else None)
    if not value_col:
        value_col = _find_col(num_cols, ['revenue', 'sales', 'amount', 'total']) or (num_cols[0] if num_cols else None)

    if not group_col or not value_col:
        return {'labels': [], 'values': []}

    grouped = df.groupby(group_col)[value_col].sum().sort_values(ascending=ascending).head(n)
    return {
        'labels': [str(k) for k in grouped.index],
        'values': [round(float(v), 2) for v in grouped.values],
        'group_col': group_col,
        'value_col': value_col
    }


# ════════════════════════════════════════════════════════════════
# REGION PERFORMANCE
# ════════════════════════════════════════════════════════════════

def region_performance(table_name: str, schema: list,
                       region_col: str = None, value_col: str = None) -> list:
    """Region-wise aggregation with share %"""
    df = get_dataframe(table_name)
    if df.empty:
        return []

    num_cols = [s['name'] for s in schema if s['python_type'] in ('int', 'float')]
    text_cols = [s['name'] for s in schema if s['python_type'] == 'text']

    if not region_col:
        region_col = _find_col(text_cols, ['region', 'area', 'zone', 'territory', 'country', 'city', 'state'])
    if not value_col:
        value_col = _find_col(num_cols, ['revenue', 'sales', 'amount', 'total']) or (num_cols[0] if num_cols else None)

    if not region_col or not value_col:
        return []

    grouped = df.groupby(region_col).agg(
        total=(value_col, 'sum'),
        count=(value_col, 'count'),
        avg=(value_col, 'mean')
    ).sort_values('total', ascending=False)

    total_sum = grouped['total'].sum()
    result = []
    for region, row in grouped.iterrows():
        result.append({
            'region': str(region),
            'total': round(float(row['total']), 2),
            'count': int(row['count']),
            'avg': round(float(row['avg']), 2),
            'share_pct': round(float(row['total'] / total_sum * 100), 1) if total_sum > 0 else 0
        })
    return result


# ════════════════════════════════════════════════════════════════
# CUSTOMER SEGMENTATION (RFM-style)
# ════════════════════════════════════════════════════════════════

def customer_segmentation(table_name: str, schema: list,
                           customer_col: str = None, value_col: str = None,
                           n_segments: int = 3) -> dict:
    """
    Segment customers by total value into n_segments groups.
    Returns segment summary + customer-to-segment mapping.
    """
    df = get_dataframe(table_name)
    if df.empty:
        return {}

    num_cols = [s['name'] for s in schema if s['python_type'] in ('int', 'float')]
    text_cols = [s['name'] for s in schema if s['python_type'] == 'text']

    if not customer_col:
        customer_col = _find_col(text_cols, ['customer', 'client', 'buyer', 'account', 'name'])
    if not value_col:
        value_col = _find_col(num_cols, ['revenue', 'sales', 'amount', 'total']) or (num_cols[0] if num_cols else None)

    if not customer_col or not value_col:
        return {'error': 'Could not find customer/value columns'}

    # Aggregate by customer
    agg = df.groupby(customer_col)[value_col].sum().reset_index()
    agg.columns = ['customer', 'total_value']
    agg = agg.sort_values('total_value')

    # Quantile-based segmentation
    seg_names = {3: ['Low', 'Mid', 'High'], 4: ['Bronze', 'Silver', 'Gold', 'Platinum'], 5: ['Tier 1', 'Tier 2', 'Tier 3', 'Tier 4', 'Elite']}
    names = seg_names.get(n_segments, [f'Segment {i+1}' for i in range(n_segments)])

    agg['segment'] = pd.qcut(agg['total_value'], q=n_segments, labels=names, duplicates='drop')

    segments = []
    for seg in names:
        seg_df = agg[agg['segment'] == seg]
        if len(seg_df) == 0:
            continue
        segments.append({
            'name': seg,
            'customer_count': len(seg_df),
            'total_value': round(float(seg_df['total_value'].sum()), 2),
            'avg_value': round(float(seg_df['total_value'].mean()), 2),
            'min_value': round(float(seg_df['total_value'].min()), 2),
            'max_value': round(float(seg_df['total_value'].max()), 2),
        })

    return {
        'segments': segments,
        'total_customers': len(agg),
        'customer_col': customer_col,
        'value_col': value_col
    }


# ════════════════════════════════════════════════════════════════
# CORRELATION MATRIX
# ════════════════════════════════════════════════════════════════

def correlation_matrix(table_name: str, schema: list) -> dict:
    """Pearson correlation matrix for all numeric columns"""
    df = get_dataframe(table_name)
    num_cols = [s['name'] for s in schema if s['python_type'] in ('int', 'float') and s['name'] in df.columns]

    if len(num_cols) < 2:
        return {'columns': [], 'matrix': []}

    corr = df[num_cols].corr().round(3)
    return {
        'columns': num_cols,
        'matrix': corr.values.tolist()
    }


# ════════════════════════════════════════════════════════════════
# DESCRIPTIVE STATS
# ════════════════════════════════════════════════════════════════

def descriptive_stats(table_name: str, schema: list) -> dict:
    """Per-column descriptive statistics"""
    df = get_dataframe(table_name)
    num_cols = [s['name'] for s in schema if s['python_type'] in ('int', 'float') and s['name'] in df.columns]

    stats = {}
    for col in num_cols:
        s = df[col].dropna()
        if len(s) == 0:
            continue
        stats[col] = {
            'count': int(s.count()),
            'mean': round(float(s.mean()), 4),
            'median': round(float(s.median()), 4),
            'std': round(float(s.std()), 4),
            'min': round(float(s.min()), 4),
            'max': round(float(s.max()), 4),
            'sum': round(float(s.sum()), 4),
            'q25': round(float(s.quantile(0.25)), 4),
            'q75': round(float(s.quantile(0.75)), 4),
            'skewness': round(float(s.skew()), 4),
            'kurtosis': round(float(s.kurt()), 4),
        }
    return stats


# ════════════════════════════════════════════════════════════════
# UTILS
# ════════════════════════════════════════════════════════════════

def _find_col(columns: list, keywords: list) -> str:
    """Find first column whose name contains any keyword"""
    for kw in keywords:
        for col in columns:
            if kw in col.lower():
                return col
    return None
