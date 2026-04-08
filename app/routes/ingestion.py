"""
Ingestion Routes
CSV upload, schema preview, ETL pipeline trigger
"""
import os
from flask import Blueprint, request, jsonify, current_app
from flask_jwt_extended import jwt_required, get_jwt_identity

from app.models import IngestionLog, DynamicTable
from app.services.etl_service import ETLPipeline, detect_schema
import pandas as pd

ingestion_bp = Blueprint('ingestion', __name__)

ALLOWED_EXTENSIONS = {'csv'}


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


@ingestion_bp.route('/upload', methods=['POST'])
@jwt_required()
def upload_csv():
    """Upload CSV and run full ETL pipeline"""
    user_id = int(get_jwt_identity())

    if 'file' not in request.files:
        return jsonify({'error': 'No file in request'}), 400

    file = request.files['file']
    if not file.filename or not allowed_file(file.filename):
        return jsonify({'error': 'Only CSV files allowed'}), 400

    # Save file
    filename = file.filename.replace(' ', '_')
    upload_dir = current_app.config['UPLOAD_FOLDER']
    filepath = os.path.join(upload_dir, filename)
    file.save(filepath)

    # Get ETL config from form data
    table_name = request.form.get('table_name', filename.replace('.csv', ''))
    null_strategy = request.form.get('null_strategy', 'fill_mean')
    dup_strategy = request.form.get('dup_strategy', 'remove')

    # Run ETL
    pipeline = ETLPipeline(
        filepath=filepath,
        table_name=table_name,
        user_id=user_id,
        null_strategy=null_strategy,
        dup_strategy=dup_strategy
    )
    result = pipeline.run()

    if result['status'] == 'failed':
        return jsonify({'error': result['error'], 'details': result}), 500

    return jsonify(result), 200


@ingestion_bp.route('/preview', methods=['POST'])
@jwt_required()
def preview_schema():
    """Quick schema detection without loading into DB"""
    if 'file' not in request.files:
        return jsonify({'error': 'No file'}), 400

    file = request.files['file']
    if not allowed_file(file.filename):
        return jsonify({'error': 'Only CSV files'}), 400

    # Read only first 100 rows for preview
    df = pd.read_csv(file, nrows=100, encoding='utf-8', low_memory=False)
    schema = detect_schema(df)

    return jsonify({
        'filename': file.filename,
        'rows_preview': 100,
        'columns': len(df.columns),
        'schema': schema,
        'sample_data': df.head(5).to_dict('records')
    })


@ingestion_bp.route('/tables', methods=['GET'])
@jwt_required()
def list_tables():
    """List all ingested tables"""
    tables = DynamicTable.query.order_by(DynamicTable.created_at.desc()).all()
    return jsonify([t.to_dict() for t in tables])


@ingestion_bp.route('/tables/<table_name>', methods=['GET'])
@jwt_required()
def get_table(table_name):
    """Get table metadata"""
    table = DynamicTable.query.filter_by(table_name=table_name).first()
    if not table:
        return jsonify({'error': 'Table not found'}), 404
    return jsonify(table.to_dict())


@ingestion_bp.route('/logs', methods=['GET'])
@jwt_required()
def ingestion_logs():
    """Get ingestion history"""
    logs = IngestionLog.query.order_by(IngestionLog.created_at.desc()).limit(50).all()
    return jsonify([l.to_dict() for l in logs])


@ingestion_bp.route('/tables/<table_name>', methods=['DELETE'])
@jwt_required()
def delete_table(table_name):
    """Drop a dynamic table"""
    from sqlalchemy import text
    from app import db

    DynamicTable.query.filter_by(table_name=table_name).delete()
    try:
        with db.engine.connect() as conn:
            conn.execute(text(f'DROP TABLE IF EXISTS {table_name}'))
            conn.commit()
    except Exception as e:
        return jsonify({'error': str(e)}), 500

    db.session.commit()
    return jsonify({'message': f'Table {table_name} deleted'})
