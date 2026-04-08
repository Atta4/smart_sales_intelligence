"""
Database Models
All SQLAlchemy ORM models for the Smart Sales Intelligence System
"""
from datetime import datetime
from app import db


# ════════════════════════════════════════════════════════════════
# USER & AUTH
# ════════════════════════════════════════════════════════════════

class User(db.Model):
    __tablename__ = 'users'

    id         = db.Column(db.Integer, primary_key=True)
    username   = db.Column(db.String(80), unique=True, nullable=False)
    email      = db.Column(db.String(120), unique=True, nullable=False)
    password   = db.Column(db.String(256), nullable=False)
    role       = db.Column(db.String(20), default='analyst')  # admin | analyst | business
    is_active  = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'username': self.username,
            'email': self.email,
            'role': self.role,
            'created_at': self.created_at.isoformat()
        }


# ════════════════════════════════════════════════════════════════
# INGESTION & ETL TRACKING
# ════════════════════════════════════════════════════════════════

class IngestionLog(db.Model):
    __tablename__ = 'ingestion_logs'

    id             = db.Column(db.Integer, primary_key=True)
    filename       = db.Column(db.String(255), nullable=False)
    table_name     = db.Column(db.String(100), nullable=False)
    rows_total     = db.Column(db.Integer, default=0)
    rows_loaded    = db.Column(db.Integer, default=0)
    rows_skipped   = db.Column(db.Integer, default=0)
    columns        = db.Column(db.JSON)           # list of column names
    schema_info    = db.Column(db.JSON)           # detected types
    status         = db.Column(db.String(20), default='pending')  # pending|running|done|failed
    error_message  = db.Column(db.Text)
    uploaded_by    = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at     = db.Column(db.DateTime, default=datetime.utcnow)
    completed_at   = db.Column(db.DateTime)

    def to_dict(self):
        return {
            'id': self.id,
            'filename': self.filename,
            'table_name': self.table_name,
            'rows_total': self.rows_total,
            'rows_loaded': self.rows_loaded,
            'rows_skipped': self.rows_skipped,
            'columns': self.columns,
            'schema_info': self.schema_info,
            'status': self.status,
            'error_message': self.error_message,
            'created_at': self.created_at.isoformat(),
            'completed_at': self.completed_at.isoformat() if self.completed_at else None
        }


class DynamicTable(db.Model):
    """Registry of all dynamically created tables from CSV uploads"""
    __tablename__ = 'dynamic_tables'

    id           = db.Column(db.Integer, primary_key=True)
    table_name   = db.Column(db.String(100), unique=True, nullable=False)
    display_name = db.Column(db.String(200))
    columns      = db.Column(db.JSON)     # [{name, type, pg_type, nullable}]
    row_count    = db.Column(db.Integer, default=0)
    source_file  = db.Column(db.String(255))
    created_by   = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at   = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at   = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'table_name': self.table_name,
            'display_name': self.display_name,
            'columns': self.columns,
            'row_count': self.row_count,
            'source_file': self.source_file,
            'created_at': self.created_at.isoformat()
        }


# ════════════════════════════════════════════════════════════════
# CORE SALES TABLES (created from CSV — also stored dynamically)
# ════════════════════════════════════════════════════════════════

class SalesRecord(db.Model):
    __tablename__ = 'sales'

    id            = db.Column(db.Integer, primary_key=True)
    order_id      = db.Column(db.String(100))
    sale_date     = db.Column(db.Date)
    customer_name = db.Column(db.String(200))
    customer_id   = db.Column(db.String(100))
    product_name  = db.Column(db.String(200))
    product_id    = db.Column(db.String(100))
    category      = db.Column(db.String(100))
    region        = db.Column(db.String(100))
    quantity      = db.Column(db.Integer, default=0)
    unit_price    = db.Column(db.Numeric(12, 2), default=0)
    revenue       = db.Column(db.Numeric(15, 2), default=0)
    cost          = db.Column(db.Numeric(15, 2), default=0)
    profit        = db.Column(db.Numeric(15, 2), default=0)
    extra_data    = db.Column(db.JSON)          # any extra CSV columns
    ingestion_id  = db.Column(db.Integer, db.ForeignKey('ingestion_logs.id'))
    created_at    = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'order_id': self.order_id,
            'sale_date': self.sale_date.isoformat() if self.sale_date else None,
            'customer_name': self.customer_name,
            'product_name': self.product_name,
            'category': self.category,
            'region': self.region,
            'quantity': self.quantity,
            'unit_price': float(self.unit_price or 0),
            'revenue': float(self.revenue or 0),
            'cost': float(self.cost or 0),
            'profit': float(self.profit or 0),
        }


# ════════════════════════════════════════════════════════════════
# ANOMALY ALERTS
# ════════════════════════════════════════════════════════════════

class AnomalyAlert(db.Model):
    __tablename__ = 'anomaly_alerts'

    id           = db.Column(db.Integer, primary_key=True)
    table_name   = db.Column(db.String(100))
    column_name  = db.Column(db.String(100))
    method       = db.Column(db.String(50))   # zscore | iqr | moving_avg
    value        = db.Column(db.Float)
    z_score      = db.Column(db.Float)
    row_index    = db.Column(db.Integer)
    direction    = db.Column(db.String(10))   # spike | drop
    severity     = db.Column(db.String(10))   # high | medium | low
    is_resolved  = db.Column(db.Boolean, default=False)
    detected_at  = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'table_name': self.table_name,
            'column_name': self.column_name,
            'method': self.method,
            'value': self.value,
            'z_score': round(self.z_score, 3) if self.z_score else None,
            'row_index': self.row_index,
            'direction': self.direction,
            'severity': self.severity,
            'is_resolved': self.is_resolved,
            'detected_at': self.detected_at.isoformat()
        }


# ════════════════════════════════════════════════════════════════
# AI INSIGHTS
# ════════════════════════════════════════════════════════════════

class AIInsight(db.Model):
    __tablename__ = 'ai_insights'

    id           = db.Column(db.Integer, primary_key=True)
    table_name   = db.Column(db.String(100))
    insight_type = db.Column(db.String(50))   # trend | anomaly | recommend | predict
    title        = db.Column(db.String(300))
    content      = db.Column(db.Text)
    impact       = db.Column(db.String(20))   # high | medium | low
    focus_area   = db.Column(db.String(100))
    model_used   = db.Column(db.String(100))
    tokens_used  = db.Column(db.Integer)
    generated_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at   = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'table_name': self.table_name,
            'insight_type': self.insight_type,
            'title': self.title,
            'content': self.content,
            'impact': self.impact,
            'focus_area': self.focus_area,
            'model_used': self.model_used,
            'created_at': self.created_at.isoformat()
        }


# ════════════════════════════════════════════════════════════════
# CHATBOT HISTORY
# ════════════════════════════════════════════════════════════════

class ChatHistory(db.Model):
    __tablename__ = 'chat_history'

    id           = db.Column(db.Integer, primary_key=True)
    user_id      = db.Column(db.Integer, db.ForeignKey('users.id'))
    question     = db.Column(db.Text, nullable=False)
    sql_query    = db.Column(db.Text)
    answer       = db.Column(db.Text)
    result_data  = db.Column(db.JSON)
    table_used   = db.Column(db.String(100))
    tokens_used  = db.Column(db.Integer)
    created_at   = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'question': self.question,
            'sql_query': self.sql_query,
            'answer': self.answer,
            'result_data': self.result_data,
            'table_used': self.table_used,
            'created_at': self.created_at.isoformat()
        }


# ════════════════════════════════════════════════════════════════
# REPORTS
# ════════════════════════════════════════════════════════════════

class Report(db.Model):
    __tablename__ = 'reports'

    id            = db.Column(db.Integer, primary_key=True)
    title         = db.Column(db.String(200))
    report_type   = db.Column(db.String(50))
    table_name    = db.Column(db.String(100))
    file_path     = db.Column(db.String(500))
    status        = db.Column(db.String(20), default='pending')
    generated_by  = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at    = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'title': self.title,
            'report_type': self.report_type,
            'table_name': self.table_name,
            'file_path': self.file_path,
            'status': self.status,
            'created_at': self.created_at.isoformat()
        }
