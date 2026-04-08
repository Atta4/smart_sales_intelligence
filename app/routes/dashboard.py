"""Dashboard Route - aggregated summary for frontend"""
from flask import Blueprint, jsonify
from flask_jwt_extended import jwt_required
from app.models import DynamicTable, AnomalyAlert, AIInsight, IngestionLog

dashboard_bp = Blueprint('dashboard', __name__)


@dashboard_bp.route('/summary', methods=['GET'])
@jwt_required()
def summary():
    tables = DynamicTable.query.all()
    total_rows = sum(t.row_count or 0 for t in tables)
    unresolved_alerts = AnomalyAlert.query.filter_by(is_resolved=False).count()
    insights_count = AIInsight.query.count()
    recent_ingestions = IngestionLog.query.order_by(
        IngestionLog.created_at.desc()
    ).limit(5).all()

    return jsonify({
        'total_tables': len(tables),
        'total_rows': total_rows,
        'unresolved_alerts': unresolved_alerts,
        'insights_generated': insights_count,
        'tables': [t.to_dict() for t in tables],
        'recent_ingestions': [i.to_dict() for i in recent_ingestions]
    })
