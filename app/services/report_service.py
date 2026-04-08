"""
Report Generation Service
Generates PDF reports using ReportLab with KPIs, charts descriptions,
and AI insights.
"""
import os
import logging
from datetime import datetime

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch, cm
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    HRFlowable, PageBreak
)
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT

from app.services.analytics_service import (
    calculate_kpis, top_n_by_column, region_performance,
    descriptive_stats
)
from app.services.etl_service import get_dataframe

logger = logging.getLogger(__name__)

REPORTS_DIR = os.path.join(os.path.dirname(__file__), '..', '..', 'reports')


def _ensure_reports_dir():
    os.makedirs(REPORTS_DIR, exist_ok=True)
    return REPORTS_DIR


# ════════════════════════════════════════════════════════════════
# STYLE DEFINITIONS
# ════════════════════════════════════════════════════════════════

def _get_styles():
    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        'CustomTitle', parent=styles['Title'],
        fontSize=24, textColor=colors.HexColor('#1e293b'),
        spaceAfter=6, alignment=TA_CENTER, fontName='Helvetica-Bold'
    )
    heading_style = ParagraphStyle(
        'CustomHeading', parent=styles['Heading1'],
        fontSize=14, textColor=colors.HexColor('#0f172a'),
        spaceBefore=16, spaceAfter=6, fontName='Helvetica-Bold',
        borderPad=4
    )
    sub_style = ParagraphStyle(
        'CustomSub', parent=styles['Heading2'],
        fontSize=11, textColor=colors.HexColor('#334155'),
        spaceBefore=10, spaceAfter=4, fontName='Helvetica-Bold'
    )
    body_style = ParagraphStyle(
        'CustomBody', parent=styles['Normal'],
        fontSize=10, textColor=colors.HexColor('#475569'),
        spaceAfter=4, leading=16
    )
    caption_style = ParagraphStyle(
        'Caption', parent=styles['Normal'],
        fontSize=8, textColor=colors.HexColor('#94a3b8'),
        alignment=TA_CENTER
    )
    kpi_style = ParagraphStyle(
        'KPI', parent=styles['Normal'],
        fontSize=18, textColor=colors.HexColor('#0284c7'),
        fontName='Helvetica-Bold', alignment=TA_CENTER
    )

    return {
        'title': title_style,
        'heading': heading_style,
        'sub': sub_style,
        'body': body_style,
        'caption': caption_style,
        'kpi': kpi_style,
        'normal': styles['Normal']
    }


# ════════════════════════════════════════════════════════════════
# KPI TABLE BUILDER
# ════════════════════════════════════════════════════════════════

def _build_kpi_table(kpis: dict, styles: dict):
    items = [
        ('Total Revenue', f"${kpis.get('total_revenue', 0):,.2f}"),
        ('Total Orders', f"{kpis.get('total_orders', 0):,}"),
        ('Avg Revenue', f"${kpis.get('avg_revenue', 0):,.2f}"),
        ('Unique Customers', f"{kpis.get('unique_customers', 'N/A')}"),
        ('Total Profit', f"${kpis.get('total_profit', 0):,.2f}" if kpis.get('total_profit') else 'N/A'),
        ('Total Records', f"{kpis.get('total_rows', 0):,}"),
    ]

    data = [
        [Paragraph(label, styles['body']), Paragraph(value, styles['kpi'])]
        for label, value in items
    ]

    table = Table(data, colWidths=[3*inch, 3*inch])
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#f8fafc')),
        ('ROWBACKGROUNDS', (0, 0), (-1, -1), [colors.HexColor('#f1f5f9'), colors.white]),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e2e8f0')),
        ('ALIGN', (1, 0), (1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('LEFTPADDING', (0, 0), (-1, -1), 12),
        ('RIGHTPADDING', (0, 0), (-1, -1), 12),
        ('ROUNDEDCORNERS', [4, 4, 4, 4]),
    ]))
    return table


# ════════════════════════════════════════════════════════════════
# DATA TABLE BUILDER
# ════════════════════════════════════════════════════════════════

def _build_data_table(data_rows: list, headers: list, styles: dict, max_rows: int = 20):
    if not data_rows or not headers:
        return None

    header_row = [Paragraph(str(h).replace('_', ' ').title(), ParagraphStyle(
        'TH', fontSize=9, fontName='Helvetica-Bold', textColor=colors.white
    )) for h in headers]

    body_rows = []
    for row in data_rows[:max_rows]:
        body_rows.append([
            Paragraph(str(row.get(h, '') or '')[:50], ParagraphStyle('TD', fontSize=8, textColor=colors.HexColor('#334155')))
            for h in headers
        ])

    all_rows = [header_row] + body_rows
    col_width = 6.5 * inch / len(headers)
    table = Table(all_rows, colWidths=[col_width] * len(headers))
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0f172a')),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.HexColor('#f8fafc'), colors.white]),
        ('GRID', (0, 0), (-1, -1), 0.3, colors.HexColor('#e2e8f0')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
        ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ('RIGHTPADDING', (0, 0), (-1, -1), 6),
    ]))
    return table


# ════════════════════════════════════════════════════════════════
# MAIN REPORT GENERATOR
# ════════════════════════════════════════════════════════════════

def generate_pdf_report(table_name: str, schema: list,
                        report_type: str = 'Executive Summary',
                        include_raw_data: bool = False,
                        insights: list = None,
                        generated_by: str = 'System') -> str:
    """
    Generate a full PDF report.
    Returns: filepath to the generated PDF.
    """
    reports_dir = _ensure_reports_dir()
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f"{report_type.replace(' ', '_')}_{table_name}_{timestamp}.pdf"
    filepath = os.path.join(reports_dir, filename)

    doc = SimpleDocTemplate(
        filepath, pagesize=A4,
        rightMargin=2*cm, leftMargin=2*cm,
        topMargin=2*cm, bottomMargin=2*cm
    )
    styles = _get_styles()
    story = []

    # ── Cover ──────────────────────────────────────────────────
    story.append(Spacer(1, 1*inch))
    story.append(Paragraph("Smart Sales Intelligence System", styles['title']))
    story.append(Paragraph(report_type, ParagraphStyle(
        'Sub', fontSize=16, textColor=colors.HexColor('#64748b'),
        alignment=TA_CENTER, spaceAfter=8
    )))
    story.append(HRFlowable(width='100%', thickness=1, color=colors.HexColor('#e2e8f0')))
    story.append(Spacer(1, 6))

    meta = [
        ['Dataset', table_name],
        ['Generated', datetime.now().strftime('%B %d, %Y at %H:%M')],
        ['Generated By', generated_by],
        ['Report Type', report_type],
    ]
    meta_table = Table(meta, colWidths=[2*inch, 4.5*inch])
    meta_table.setStyle(TableStyle([
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('TEXTCOLOR', (0, 0), (0, -1), colors.HexColor('#64748b')),
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    story.append(meta_table)
    story.append(Spacer(1, 0.5*inch))

    # ── KPIs ───────────────────────────────────────────────────
    kpis = calculate_kpis(table_name, schema)
    story.append(Paragraph("Key Performance Indicators", styles['heading']))
    story.append(_build_kpi_table(kpis, styles))
    story.append(Spacer(1, 0.3*inch))

    # ── Top Products ───────────────────────────────────────────
    top = top_n_by_column(table_name, schema, n=10)
    if top.get('labels'):
        story.append(Paragraph("Top 10 Performers", styles['heading']))
        story.append(Paragraph(
            f"Ranked by {top.get('value_col', 'value')} grouped by {top.get('group_col', 'category')}",
            styles['body']
        ))
        rank_data = [
            [Paragraph('Rank', styles['body']),
             Paragraph('Name', styles['body']),
             Paragraph('Value', styles['body'])]
        ]
        for i, (label, val) in enumerate(zip(top['labels'], top['values']), 1):
            rank_data.append([
                Paragraph(str(i), styles['body']),
                Paragraph(str(label), styles['body']),
                Paragraph(f"{val:,.2f}", styles['body'])
            ])
        rank_table = Table(rank_data, colWidths=[0.8*inch, 4*inch, 1.7*inch])
        rank_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e293b')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.HexColor('#f8fafc'), colors.white]),
            ('GRID', (0, 0), (-1, -1), 0.3, colors.HexColor('#e2e8f0')),
            ('TOPPADDING', (0, 0), (-1, -1), 5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
            ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ]))
        story.append(rank_table)
        story.append(Spacer(1, 0.3*inch))

    # ── Regional Performance ───────────────────────────────────
    regions = region_performance(table_name, schema)
    if regions:
        story.append(Paragraph("Regional Performance", styles['heading']))
        reg_data = [[
            Paragraph(h, ParagraphStyle('H', fontSize=9, fontName='Helvetica-Bold', textColor=colors.white))
            for h in ['Region', 'Total', 'Orders', 'Avg', 'Share %']
        ]]
        for r in regions[:10]:
            reg_data.append([
                Paragraph(str(r['region']), styles['body']),
                Paragraph(f"${r['total']:,.2f}", styles['body']),
                Paragraph(str(r['count']), styles['body']),
                Paragraph(f"${r['avg']:,.2f}", styles['body']),
                Paragraph(f"{r['share_pct']}%", styles['body']),
            ])
        reg_table = Table(reg_data, colWidths=[2*inch, 1.5*inch, 1*inch, 1.5*inch, 0.5*inch])
        reg_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0f172a')),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.HexColor('#f8fafc'), colors.white]),
            ('GRID', (0, 0), (-1, -1), 0.3, colors.HexColor('#e2e8f0')),
            ('TOPPADDING', (0, 0), (-1, -1), 5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
            ('LEFTPADDING', (0, 0), (-1, -1), 8),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
        ]))
        story.append(reg_table)
        story.append(Spacer(1, 0.3*inch))

    # ── Statistical Summary ────────────────────────────────────
    stats = descriptive_stats(table_name, schema)
    if stats:
        story.append(Paragraph("Statistical Summary", styles['heading']))
        stat_data = [[
            Paragraph(h, ParagraphStyle('H', fontSize=9, fontName='Helvetica-Bold', textColor=colors.white))
            for h in ['Column', 'Count', 'Mean', 'Std Dev', 'Min', 'Max', 'Sum']
        ]]
        for col, s in list(stats.items())[:8]:
            stat_data.append([
                Paragraph(col, styles['body']),
                Paragraph(str(s['count']), styles['body']),
                Paragraph(f"{s['mean']:,.2f}", styles['body']),
                Paragraph(f"{s['std']:,.2f}", styles['body']),
                Paragraph(f"{s['min']:,.2f}", styles['body']),
                Paragraph(f"{s['max']:,.2f}", styles['body']),
                Paragraph(f"{s['sum']:,.2f}", styles['body']),
            ])
        stat_table = Table(stat_data, colWidths=[1.5*inch, 0.7*inch, 0.9*inch, 0.9*inch, 0.9*inch, 0.9*inch, 1.2*inch])
        stat_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0f172a')),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.HexColor('#f8fafc'), colors.white]),
            ('GRID', (0, 0), (-1, -1), 0.3, colors.HexColor('#e2e8f0')),
            ('TOPPADDING', (0, 0), (-1, -1), 5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
            ('LEFTPADDING', (0, 0), (-1, -1), 6),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
        ]))
        story.append(stat_table)
        story.append(Spacer(1, 0.3*inch))

    # ── AI Insights ─────────────────────────────────────────────
    if insights:
        story.append(PageBreak())
        story.append(Paragraph("AI-Generated Insights", styles['heading']))
        story.append(Paragraph(
            "The following insights were generated by Claude AI based on analysis of your data.",
            styles['body']
        ))
        story.append(Spacer(1, 12))

        type_colors = {
            'trend': colors.HexColor('#0284c7'),
            'anomaly': colors.HexColor('#dc2626'),
            'recommend': colors.HexColor('#059669'),
            'predict': colors.HexColor('#d97706')
        }
        for ins in insights:
            itype = ins.get('insight_type', ins.get('type', 'trend'))
            color = type_colors.get(itype, colors.HexColor('#64748b'))

            badge = Table(
                [[Paragraph(f" {itype.upper()} · {ins.get('impact', '').upper()} ", ParagraphStyle(
                    'Badge', fontSize=8, textColor=colors.white, fontName='Helvetica-Bold'
                ))]],
                colWidths=[1.2*inch]
            )
            badge.setStyle(TableStyle([('BACKGROUND', (0,0), (-1,-1), color), ('TOPPADDING', (0,0),(-1,-1),3), ('BOTTOMPADDING', (0,0),(-1,-1),3)]))

            story.append(badge)
            story.append(Paragraph(ins.get('title', ''), ParagraphStyle(
                'InsightTitle', fontSize=12, fontName='Helvetica-Bold',
                textColor=colors.HexColor('#1e293b'), spaceBefore=4, spaceAfter=2
            )))
            story.append(Paragraph(ins.get('content', ''), styles['body']))
            story.append(HRFlowable(width='100%', thickness=0.5, color=colors.HexColor('#e2e8f0'), spaceAfter=8, spaceBefore=8))

    # ── Raw Data (optional) ────────────────────────────────────
    if include_raw_data:
        story.append(PageBreak())
        story.append(Paragraph("Raw Data Sample (First 50 Rows)", styles['heading']))
        df = get_dataframe(table_name, limit=50)
        if not df.empty:
            cols = list(df.columns[:8])  # max 8 columns in table
            rows = df[cols].to_dict('records')
            tbl = _build_data_table(rows, cols, styles, max_rows=50)
            if tbl:
                story.append(tbl)

    # ── Footer note ────────────────────────────────────────────
    story.append(Spacer(1, 0.5*inch))
    story.append(HRFlowable(width='100%', thickness=1, color=colors.HexColor('#e2e8f0')))
    story.append(Paragraph(
        f"Generated by Smart Sales Intelligence System · {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        styles['caption']
    ))

    doc.build(story)
    logger.info(f"[Report] PDF generated: {filepath}")
    return filepath
