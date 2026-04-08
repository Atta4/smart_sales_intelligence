"""Prediction / Forecasting Routes"""
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required
from app.models import DynamicTable
from app.services.prediction_service import (
    linear_regression_forecast,
    moving_average_forecast,
    exponential_smoothing_forecast
)

prediction_bp = Blueprint('prediction', __name__)


@prediction_bp.route('/<table_name>/forecast', methods=['POST'])
@jwt_required()
def forecast(table_name):
    table = DynamicTable.query.filter_by(table_name=table_name).first()
    if not table:
        return jsonify({'error': 'Table not found'}), 404

    data = request.get_json() or {}
    target_col = data.get('target_col')
    periods = int(data.get('periods', 6))
    model = data.get('model', 'linear')

    if not target_col:
        num_cols = [s['name'] for s in table.columns if s.get('python_type') in ('int', 'float')]
        if not num_cols:
            return jsonify({'error': 'No numeric columns'}), 400
        target_col = num_cols[0]

    try:
        if model == 'linear':
            result = linear_regression_forecast(table_name, table.columns, target_col, periods)
        elif model == 'moving_avg':
            window = int(data.get('window', 5))
            result = moving_average_forecast(table_name, target_col, window, periods)
        elif model == 'exp_smoothing':
            alpha = float(data.get('alpha', 0.3))
            result = exponential_smoothing_forecast(table_name, target_col, alpha, periods)
        else:
            return jsonify({'error': f'Unknown model: {model}'}), 400

        return jsonify(result)
    except Exception as e:
        return jsonify({'error': str(e)}), 500
