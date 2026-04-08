"""AI Insights Routes"""
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from app.models import DynamicTable
from app.services.ai_service import generate_insights, generate_recommendations, get_saved_insights

ai_bp = Blueprint('ai', __name__)


@ai_bp.route('/<table_name>/insights', methods=['POST'])
@jwt_required()
def insights(table_name):
    table = DynamicTable.query.filter_by(table_name=table_name).first()
    if not table:
        return jsonify({'error': 'Table not found'}), 404

    data = request.get_json() or {}
    try:
        result = generate_insights(
            table_name=table_name,
            schema=table.columns,
            focus_area=data.get('focus_area', 'All Insights'),
            business_context=data.get('business_context', ''),
            user_id=int(get_jwt_identity())
        )
        return jsonify({'insights': result})
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        return jsonify({'error': f'AI generation failed: {str(e)}'}), 500


@ai_bp.route('/<table_name>/recommendations', methods=['POST'])
@jwt_required()
def recommendations(table_name):
    table = DynamicTable.query.filter_by(table_name=table_name).first()
    if not table:
        return jsonify({'error': 'Table not found'}), 404

    data = request.get_json() or {}
    try:
        result = generate_recommendations(
            table_name=table_name,
            schema=table.columns,
            anomalies=data.get('anomalies', []),
            user_id=int(get_jwt_identity())
        )
        return jsonify({'recommendations': result})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@ai_bp.route('/<table_name>/insights', methods=['GET'])
@jwt_required()
def get_insights(table_name):
    return jsonify(get_saved_insights(table_name))
