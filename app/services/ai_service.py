"""
AI Insights Service
Uses Anthropic Claude to generate business intelligence insights,
trend summaries, anomaly explanations, and strategic recommendations.
"""
import os
import json
import logging
from datetime import datetime

import anthropic

from app import db
from app.models import AIInsight
from app.services.etl_service import get_dataframe, get_table_stats
from app.services.analytics_service import (
    calculate_kpis, revenue_trend, top_n_by_column,
    region_performance, descriptive_stats
)

logger = logging.getLogger(__name__)

MODEL = "claude-sonnet-4-20250514"


def _get_client():
    api_key = os.getenv('ANTHROPIC_API_KEY')
    if not api_key:
        raise ValueError("ANTHROPIC_API_KEY not set in environment variables")
    return anthropic.Anthropic(api_key=api_key)


# ════════════════════════════════════════════════════════════════
# BUILD DATA CONTEXT FOR PROMPT
# ════════════════════════════════════════════════════════════════

def _build_data_context(table_name: str, schema: list) -> str:
    """Prepare a compact data summary to inject into the AI prompt"""
    df = get_dataframe(table_name, limit=1000)

    kpis = calculate_kpis(table_name, schema)
    stats = descriptive_stats(table_name, schema)

    num_cols = [s['name'] for s in schema if s['python_type'] in ('int', 'float')]
    text_cols = [s['name'] for s in schema if s['python_type'] == 'text']

    # Top category distributions
    cat_summary = []
    for col in text_cols[:3]:
        if col in df.columns:
            top = df[col].value_counts().head(5)
            cat_summary.append(f"{col}: {', '.join(f'{k}({v})' for k,v in top.items())}")

    # Numeric stats
    num_summary = []
    for col, s in list(stats.items())[:6]:
        num_summary.append(f"{col}: sum={s['sum']}, mean={s['mean']:.2f}, min={s['min']}, max={s['max']}")

    ctx = f"""
Dataset: {table_name}
Rows: {len(df)} | Columns: {len(df.columns)}
Schema: {', '.join(f"{s['name']}({s['python_type']})" for s in schema)}

KPIs:
- Total Revenue: {kpis.get('total_revenue', 'N/A')}
- Total Orders: {kpis.get('total_orders', 'N/A')}
- Unique Customers: {kpis.get('unique_customers', 'N/A')}
- Avg Revenue: {kpis.get('avg_revenue', 'N/A')}

Numeric Summary:
{chr(10).join(num_summary) if num_summary else 'No numeric columns'}

Category Distributions:
{chr(10).join(cat_summary) if cat_summary else 'No categorical columns'}
"""
    return ctx.strip()


# ════════════════════════════════════════════════════════════════
# GENERATE INSIGHTS
# ════════════════════════════════════════════════════════════════

def generate_insights(table_name: str, schema: list,
                      focus_area: str = 'All Insights',
                      business_context: str = '',
                      user_id: int = None) -> list:
    """
    Generate AI-powered business insights using Claude.
    Returns list of insight dicts and saves them to the database.
    """
    client = _get_client()
    data_context = _build_data_context(table_name, schema)

    focus_instruction = {
        'All Insights': 'Provide a comprehensive analysis covering trends, anomalies, and recommendations.',
        'Revenue Trends': 'Focus on revenue growth patterns, seasonality, and revenue drivers.',
        'Customer Behavior': 'Focus on customer buying patterns, loyalty, and churn signals.',
        'Product Performance': 'Focus on which products/categories are performing and underperforming.',
        'Regional Analysis': 'Focus on geographic performance differences and opportunities.',
        'Recommendations': 'Focus entirely on actionable strategic recommendations.'
    }.get(focus_area, 'Provide comprehensive analysis.')

    prompt = f"""You are a senior business intelligence analyst. Analyze the following sales data and generate actionable insights.

{data_context}

Business Context: {business_context if business_context else 'General sales analysis'}
Focus: {focus_instruction}

Generate 6-8 insights. Each insight must be specific, reference actual numbers from the data, and be immediately actionable.

Respond ONLY with valid JSON in this exact format:
{{
  "insights": [
    {{
      "type": "trend",
      "title": "Short descriptive title (max 10 words)",
      "content": "2-3 sentences. Use specific numbers. End with a recommendation.",
      "impact": "high"
    }}
  ]
}}

type must be one of: trend | anomaly | recommend | predict
impact must be one of: high | medium | low
Return ONLY the JSON object. No markdown, no preamble."""

    message = client.messages.create(
        model=MODEL,
        max_tokens=2000,
        messages=[{"role": "user", "content": prompt}]
    )

    raw = message.content[0].text.strip()
    # Strip any accidental markdown fences
    raw = raw.replace('```json', '').replace('```', '').strip()

    parsed = json.loads(raw)
    insights_data = parsed.get('insights', [])

    # Save to database
    saved = []
    for ins in insights_data:
        record = AIInsight(
            table_name=table_name,
            insight_type=ins.get('type', 'trend'),
            title=ins.get('title', ''),
            content=ins.get('content', ''),
            impact=ins.get('impact', 'medium'),
            focus_area=focus_area,
            model_used=MODEL,
            tokens_used=message.usage.input_tokens + message.usage.output_tokens,
            generated_by=user_id
        )
        db.session.add(record)
        saved.append(ins)

    db.session.commit()
    logger.info(f"[AI] Generated {len(saved)} insights for {table_name}")
    return saved


# ════════════════════════════════════════════════════════════════
# RECOMMENDATION ENGINE
# ════════════════════════════════════════════════════════════════

def generate_recommendations(table_name: str, schema: list,
                              anomalies: list = None,
                              user_id: int = None) -> list:
    """
    Generate specific action recommendations based on data + anomalies.
    """
    client = _get_client()
    data_context = _build_data_context(table_name, schema)

    anomaly_context = ''
    if anomalies:
        anomaly_context = f"\n\nDetected Anomalies:\n" + \
            '\n'.join(f"- {a['column_name']}: {a['direction']} at value {a['value']} (row {a['row_index']})"
                      for a in anomalies[:10])

    prompt = f"""You are a business strategy consultant. Based on this sales data, provide strategic recommendations.

{data_context}{anomaly_context}

Provide 4-5 specific, actionable business recommendations. Each recommendation must:
1. Reference a specific data point or trend
2. Suggest a concrete action
3. Estimate potential business impact

Respond ONLY with valid JSON:
{{
  "recommendations": [
    {{
      "title": "Short action title",
      "content": "Specific recommendation with data reference and expected outcome",
      "priority": "high",
      "category": "revenue | cost | customer | product | operations"
    }}
  ]
}}"""

    message = client.messages.create(
        model=MODEL,
        max_tokens=1500,
        messages=[{"role": "user", "content": prompt}]
    )

    raw = message.content[0].text.strip().replace('```json', '').replace('```', '').strip()
    parsed = json.loads(raw)
    return parsed.get('recommendations', [])


def get_saved_insights(table_name: str = None, limit: int = 50) -> list:
    """Fetch saved insights from database"""
    q = AIInsight.query
    if table_name:
        q = q.filter_by(table_name=table_name)
    return [i.to_dict() for i in q.order_by(AIInsight.created_at.desc()).limit(limit).all()]
