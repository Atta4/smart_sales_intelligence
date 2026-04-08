"""Anomaly Detection Routes"""
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required
from app.models import DynamicTable, AnomalyAlert
from app.services.anomaly_service import run_zscore, run_iqr, run_moving_average, get_all_alerts

anomaly_bp = Blueprint('anomaly', __name__)


@anomaly_bp.route('/<table_name>/detect', methods=['POST'])
@jwt_required()
def detect(table_name):
    table = DynamicTable.query.filter_by(table_name=table_name).first()
    if not table:
        return jsonify({'error': 'Table not found'}), 404

    data = request.get_json() or {}
    column = data.get('column')
    method = data.get('method', 'zscore')
    threshold = float(data.get('threshold', 2.5))

    if not column:
        # Auto-pick first numeric column
        num_cols = [s['name'] for s in table.columns if s.get('python_type') in ('int', 'float')]
        if not num_cols:
            return jsonify({'error': 'No numeric columns found'}), 400
        column = num_cols[0]

    try:
        if method == 'zscore':
            result = run_zscore(table_name, column, threshold)
        elif method == 'iqr':
            result = run_iqr(table_name, column, threshold)
        elif method == 'moving_avg':
            window = int(data.get('window', 7))
            result = run_moving_average(table_name, column, window, threshold)
        else:
            return jsonify({'error': f'Unknown method: {method}'}), 400

        return jsonify(result)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@anomaly_bp.route('/alerts', methods=['GET'])
@jwt_required()
def alerts():
    table_name = request.args.get('table_name')
    return jsonify(get_all_alerts(table_name=table_name))


@anomaly_bp.route('/alerts/<int:alert_id>/resolve', methods=['PATCH'])
@jwt_required()
def resolve(alert_id):
    alert = AnomalyAlert.query.get_or_404(alert_id)
    alert.is_resolved = True
    from app import db
    db.session.commit()
    return jsonify({'message': 'Alert resolved'})
