"""Analytics Routes"""
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required
from app.models import DynamicTable
from app.services.analytics_service import (
    calculate_kpis, revenue_trend, top_n_by_column,
    region_performance, customer_segmentation,
    correlation_matrix, descriptive_stats
)

analytics_bp = Blueprint('analytics', __name__)


def _get_table(table_name):
    table = DynamicTable.query.filter_by(table_name=table_name).first()
    if not table:
        return None, None
    return table, table.columns


@analytics_bp.route('/<table_name>/kpis')
@jwt_required()
def kpis(table_name):
    table, schema = _get_table(table_name)
    if not table:
        return jsonify({'error': 'Table not found'}), 404
    return jsonify(calculate_kpis(table_name, schema))


@analytics_bp.route('/<table_name>/trend')
@jwt_required()
def trend(table_name):
    table, schema = _get_table(table_name)
    if not table:
        return jsonify({'error': 'Table not found'}), 404
    period = request.args.get('period', 'month')
    date_col = request.args.get('date_col')
    value_col = request.args.get('value_col')
    return jsonify(revenue_trend(table_name, schema, date_col, value_col, period))


@analytics_bp.route('/<table_name>/top')
@jwt_required()
def top(table_name):
    table, schema = _get_table(table_name)
    if not table:
        return jsonify({'error': 'Table not found'}), 404
    n = int(request.args.get('n', 10))
    group_col = request.args.get('group_col')
    value_col = request.args.get('value_col')
    return jsonify(top_n_by_column(table_name, schema, group_col, value_col, n))


@analytics_bp.route('/<table_name>/regions')
@jwt_required()
def regions(table_name):
    table, schema = _get_table(table_name)
    if not table:
        return jsonify({'error': 'Table not found'}), 404
    return jsonify(region_performance(table_name, schema))


@analytics_bp.route('/<table_name>/segments')
@jwt_required()
def segments(table_name):
    table, schema = _get_table(table_name)
    if not table:
        return jsonify({'error': 'Table not found'}), 404
    n = int(request.args.get('n', 3))
    customer_col = request.args.get('customer_col')
    value_col = request.args.get('value_col')
    return jsonify(customer_segmentation(table_name, schema, customer_col, value_col, n))


@analytics_bp.route('/<table_name>/correlation')
@jwt_required()
def correlation(table_name):
    table, schema = _get_table(table_name)
    if not table:
        return jsonify({'error': 'Table not found'}), 404
    return jsonify(correlation_matrix(table_name, schema))


@analytics_bp.route('/<table_name>/stats')
@jwt_required()
def stats(table_name):
    table, schema = _get_table(table_name)
    if not table:
        return jsonify({'error': 'Table not found'}), 404
    return jsonify(descriptive_stats(table_name, schema))


@analytics_bp.route('/<table_name>/data')
@jwt_required()
def table_data(table_name):
    """Return paginated raw data"""
    from app.services.etl_service import get_dataframe
    table, schema = _get_table(table_name)
    if not table:
        return jsonify({'error': 'Table not found'}), 404

    page = int(request.args.get('page', 1))
    per_page = int(request.args.get('per_page', 50))
    search = request.args.get('search', '')

    df = get_dataframe(table_name)

    if search:
        mask = df.apply(lambda col: col.astype(str).str.contains(search, case=False, na=False)).any(axis=1)
        df = df[mask]

    total = len(df)
    start = (page - 1) * per_page
    page_df = df.iloc[start:start + per_page]

    return jsonify({
        'data': page_df.to_dict('records'),
        'total': total,
        'page': page,
        'per_page': per_page,
        'total_pages': (total + per_page - 1) // per_page
    })
