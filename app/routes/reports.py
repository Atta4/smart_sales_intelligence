"""Reports Routes - PDF generation and download"""
import os
from flask import Blueprint, request, jsonify, send_file
from flask_jwt_extended import jwt_required, get_jwt_identity
from app import db
from app.models import DynamicTable, Report, AIInsight
from app.services.report_service import generate_pdf_report

reports_bp = Blueprint('reports', __name__)


@reports_bp.route('/generate', methods=['POST'])
@jwt_required()
def generate():
    data = request.get_json() or {}
    table_name = data.get('table_name')
    if not table_name:
        return jsonify({'error': 'table_name required'}), 400

    table = DynamicTable.query.filter_by(table_name=table_name).first()
    if not table:
        return jsonify({'error': 'Table not found'}), 404

    report_type = data.get('report_type', 'Executive Summary')
    include_raw = data.get('include_raw_data', False)

    # Fetch saved insights if requested
    insights = []
    if data.get('include_insights', True):
        insights = [i.to_dict() for i in AIInsight.query.filter_by(
            table_name=table_name
        ).order_by(AIInsight.created_at.desc()).limit(10).all()]

    try:
        filepath = generate_pdf_report(
            table_name=table_name,
            schema=table.columns,
            report_type=report_type,
            include_raw_data=include_raw,
            insights=insights,
            generated_by=f"User #{get_jwt_identity()}"
        )

        report = Report(
            title=f"{report_type} — {table_name}",
            report_type=report_type,
            table_name=table_name,
            file_path=filepath,
            status='done',
            generated_by=int(get_jwt_identity())
        )
        db.session.add(report)
        db.session.commit()

        return jsonify({'report_id': report.id, 'file': os.path.basename(filepath)})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@reports_bp.route('/download/<int:report_id>', methods=['GET'])
@jwt_required()
def download(report_id):
    report = Report.query.get_or_404(report_id)
    if not os.path.exists(report.file_path):
        return jsonify({'error': 'File not found'}), 404
    return send_file(report.file_path, as_attachment=True,
                     download_name=os.path.basename(report.file_path))


@reports_bp.route('/list', methods=['GET'])
@jwt_required()
def list_reports():
    reports = Report.query.order_by(Report.created_at.desc()).limit(50).all()
    return jsonify([r.to_dict() for r in reports])
