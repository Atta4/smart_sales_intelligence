"""
Chatbot Service — Natural Language to SQL
Takes a user question, uses Claude to generate SQL,
executes it on PostgreSQL, and returns a natural language answer.
"""
import os
import json
import logging
import re

import anthropic
from sqlalchemy import text

from app import db
from app.models import ChatHistory
from app.services.etl_service import query_table

logger = logging.getLogger(__name__)

MODEL = "claude-sonnet-4-20250514"


def _get_client():
    api_key = os.getenv('ANTHROPIC_API_KEY')
    if not api_key:
        raise ValueError("ANTHROPIC_API_KEY not set. Please set it in .env file.")
    return anthropic.Anthropic(api_key=api_key)


# ════════════════════════════════════════════════════════════════
# MAIN CHAT HANDLER
# ════════════════════════════════════════════════════════════════

def handle_question(question: str, table_name: str, schema: list,
                    user_id: int = None) -> dict:
    """
    1. Use Claude to convert question → SQL
    2. Execute SQL on PostgreSQL
    3. Use Claude again to explain results in plain English
    4. Save to chat history
    """
    client = _get_client()

    # Build schema description for prompt
    schema_str = '\n'.join(
        f"  {s['name']} {s['pg_type']}  -- sample: {', '.join(str(x) for x in s.get('sample', [])[:3])}"
        for s in schema
    )

    # ── Step 1: Generate SQL ──────────────────────────────────────
    sql_prompt = f"""You are a PostgreSQL expert. Convert the user's question to a SQL query.

Table: {table_name}
Columns:
{schema_str}

Rules:
- Only generate SELECT statements
- Use proper PostgreSQL syntax
- Handle NULL values with COALESCE where appropriate
- For aggregations, use clear column aliases
- Limit results to 50 rows max unless user asks for more
- If a question is ambiguous, make a reasonable assumption

User question: {question}

Respond ONLY with valid JSON:
{{
  "sql": "SELECT ...",
  "explanation": "Brief explanation of what this query does",
  "assumptions": "Any assumptions made (or empty string)"
}}"""

    sql_response = client.messages.create(
        model=MODEL,
        max_tokens=600,
        messages=[{"role": "user", "content": sql_prompt}]
    )

    raw_sql = sql_response.content[0].text.strip().replace('```json', '').replace('```', '').strip()

    try:
        sql_parsed = json.loads(raw_sql)
    except json.JSONDecodeError:
        # Fallback: try to extract SQL from text
        sql_match = re.search(r'SELECT.*?;', raw_sql, re.DOTALL | re.IGNORECASE)
        sql_parsed = {
            'sql': sql_match.group(0) if sql_match else '',
            'explanation': 'SQL generated',
            'assumptions': ''
        }

    generated_sql = sql_parsed.get('sql', '').strip()
    if not generated_sql:
        return {
            'question': question,
            'sql': '',
            'answer': "I could not generate a valid SQL query for your question. Please rephrase it.",
            'result': [],
            'error': 'No SQL generated'
        }

    # ── Step 2: Execute SQL ───────────────────────────────────────
    result_rows = []
    sql_error = None
    try:
        result_rows = query_table(table_name, generated_sql)
    except Exception as e:
        sql_error = str(e)
        logger.warning(f"[Chat] SQL execution error: {e} — SQL: {generated_sql}")

    # ── Step 3: Generate natural language answer ──────────────────
    if sql_error:
        answer = f"I encountered an error executing the query: {sql_error}. Try rephrasing your question."
    elif not result_rows:
        answer = "The query returned no results. The data might not match your criteria."
    else:
        result_preview = json.dumps(result_rows[:10], default=str)
        answer_prompt = f"""The user asked: "{question}"

SQL executed: {generated_sql}

Query results (first 10 rows): {result_preview}
Total rows returned: {len(result_rows)}

Write a clear, concise answer (2-3 sentences) explaining what the data shows.
Use specific numbers. Be direct and helpful. Don't mention SQL."""

        answer_response = client.messages.create(
            model=MODEL,
            max_tokens=400,
            messages=[{"role": "user", "content": answer_prompt}]
        )
        answer = answer_response.content[0].text.strip()

    # ── Step 4: Save to history ───────────────────────────────────
    history = ChatHistory(
        user_id=user_id,
        question=question,
        sql_query=generated_sql,
        answer=answer,
        result_data=result_rows[:20],  # store max 20 rows
        table_used=table_name,
        tokens_used=(
            sql_response.usage.input_tokens + sql_response.usage.output_tokens +
            (answer_response.usage.input_tokens + answer_response.usage.output_tokens if not sql_error and result_rows else 0)
        )
    )
    db.session.add(history)
    db.session.commit()

    return {
        'id': history.id,
        'question': question,
        'sql': generated_sql,
        'sql_explanation': sql_parsed.get('explanation', ''),
        'answer': answer,
        'result': result_rows[:50],
        'total_rows': len(result_rows),
        'error': sql_error
    }


def get_chat_history(user_id: int = None, table_name: str = None, limit: int = 50) -> list:
    """Fetch chat history"""
    q = ChatHistory.query
    if user_id:
        q = q.filter_by(user_id=user_id)
    if table_name:
        q = q.filter_by(table_used=table_name)
    return [h.to_dict() for h in q.order_by(ChatHistory.created_at.desc()).limit(limit).all()]
