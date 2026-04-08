"""Chatbot Routes — NL to SQL"""
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from app.models import DynamicTable
from app.services.chatbot_service import handle_question, get_chat_history

chatbot_bp = Blueprint('chatbot', __name__)


@chatbot_bp.route('/ask', methods=['POST'])
@jwt_required()
def ask():
    data = request.get_json()
    if not data or not data.get('question') or not data.get('table_name'):
        return jsonify({'error': 'question and table_name required'}), 400

    table = DynamicTable.query.filter_by(table_name=data['table_name']).first()
    if not table:
        return jsonify({'error': 'Table not found'}), 404

    try:
        result = handle_question(
            question=data['question'],
            table_name=data['table_name'],
            schema=table.columns,
            user_id=int(get_jwt_identity())
        )
        return jsonify(result)
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@chatbot_bp.route('/history', methods=['GET'])
@jwt_required()
def history():
    table_name = request.args.get('table_name')
    user_id = int(get_jwt_identity())
    return jsonify(get_chat_history(user_id=user_id, table_name=table_name))
