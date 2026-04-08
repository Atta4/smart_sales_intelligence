"""
Anomaly Detection Service
Methods: Z-Score, IQR, Moving Average deviation
Uses scipy + numpy for statistical computation.
"""
import logging
import numpy as np
import pandas as pd
from scipy import stats as scipy_stats
from datetime import datetime

from app import db
from app.models import AnomalyAlert
from app.services.etl_service import get_dataframe

logger = logging.getLogger(__name__)


def run_zscore(table_name: str, column: str, threshold: float = 2.5,
               save_to_db: bool = True) -> dict:
    """
    Z-Score anomaly detection.
    Any point with |z| > threshold is flagged.
    """
    df = get_dataframe(table_name)
    if df.empty or column not in df.columns:
        return {'error': f'Column {column} not found'}

    series = pd.to_numeric(df[column], errors='coerce').dropna()
    if len(series) < 4:
        return {'error': 'Not enough data points'}

    mean = float(series.mean())
    std = float(series.std())

    if std == 0:
        return {'anomalies': [], 'mean': mean, 'std': 0, 'threshold': threshold}

    z_scores = np.abs((series - mean) / std)
    anomaly_mask = z_scores > threshold

    anomalies = []
    for idx in series[anomaly_mask].index:
        val = float(series[idx])
        z = float(z_scores[idx])
        direction = 'spike' if val > mean else 'drop'
        severity = 'high' if z > threshold * 1.5 else 'medium' if z > threshold else 'low'

        anomalies.append({
            'row_index': int(idx),
            'value': round(val, 4),
            'z_score': round(z, 3),
            'direction': direction,
            'severity': severity,
            'mean': round(mean, 4),
            'std': round(std, 4)
        })

    if save_to_db and anomalies:
        _save_anomalies(table_name, column, 'zscore', anomalies)

    return {
        'method': 'zscore',
        'column': column,
        'threshold': threshold,
        'total_points': len(series),
        'anomaly_count': len(anomalies),
        'mean': round(mean, 4),
        'std': round(std, 4),
        'anomalies': anomalies
    }


def run_iqr(table_name: str, column: str, multiplier: float = 1.5,
            save_to_db: bool = True) -> dict:
    """
    IQR (Interquartile Range) anomaly detection.
    Flags values below Q1 - multiplier*IQR or above Q3 + multiplier*IQR.
    """
    df = get_dataframe(table_name)
    if df.empty or column not in df.columns:
        return {'error': f'Column {column} not found'}

    series = pd.to_numeric(df[column], errors='coerce').dropna()
    if len(series) < 4:
        return {'error': 'Not enough data points'}

    q1 = float(series.quantile(0.25))
    q3 = float(series.quantile(0.75))
    iqr = q3 - q1
    lower_bound = q1 - multiplier * iqr
    upper_bound = q3 + multiplier * iqr

    anomaly_mask = (series < lower_bound) | (series > upper_bound)

    anomalies = []
    for idx in series[anomaly_mask].index:
        val = float(series[idx])
        direction = 'spike' if val > upper_bound else 'drop'
        deviation = abs(val - upper_bound) if val > upper_bound else abs(val - lower_bound)
        severity = 'high' if deviation > iqr * 2 else 'medium'

        anomalies.append({
            'row_index': int(idx),
            'value': round(val, 4),
            'direction': direction,
            'severity': severity,
            'lower_bound': round(lower_bound, 4),
            'upper_bound': round(upper_bound, 4),
        })

    if save_to_db and anomalies:
        _save_anomalies(table_name, column, 'iqr', anomalies)

    return {
        'method': 'iqr',
        'column': column,
        'q1': round(q1, 4),
        'q3': round(q3, 4),
        'iqr': round(iqr, 4),
        'lower_bound': round(lower_bound, 4),
        'upper_bound': round(upper_bound, 4),
        'total_points': len(series),
        'anomaly_count': len(anomalies),
        'anomalies': anomalies
    }


def run_moving_average(table_name: str, column: str, window: int = 7,
                       std_multiplier: float = 2.0,
                       save_to_db: bool = True) -> dict:
    """
    Moving average deviation anomaly detection.
    Flags points that deviate > std_multiplier * rolling_std from rolling_mean.
    """
    df = get_dataframe(table_name)
    if df.empty or column not in df.columns:
        return {'error': f'Column {column} not found'}

    series = pd.to_numeric(df[column], errors='coerce').fillna(method='ffill')
    if len(series) < window * 2:
        return {'error': f'Need at least {window * 2} data points for window={window}'}

    rolling_mean = series.rolling(window=window, center=True).mean()
    rolling_std = series.rolling(window=window, center=True).std()

    upper = rolling_mean + std_multiplier * rolling_std
    lower = rolling_mean - std_multiplier * rolling_std
    anomaly_mask = (series > upper) | (series < lower)
    anomaly_mask = anomaly_mask.fillna(False)

    anomalies = []
    for idx in series[anomaly_mask].index:
        val = float(series[idx])
        expected = float(rolling_mean[idx])
        direction = 'spike' if val > expected else 'drop'
        anomalies.append({
            'row_index': int(idx),
            'value': round(val, 4),
            'expected': round(expected, 4),
            'direction': direction,
            'severity': 'medium'
        })

    if save_to_db and anomalies:
        _save_anomalies(table_name, column, 'moving_avg', anomalies)

    return {
        'method': 'moving_average',
        'column': column,
        'window': window,
        'total_points': len(series),
        'anomaly_count': len(anomalies),
        'anomalies': anomalies
    }


def _save_anomalies(table_name: str, column: str, method: str, anomalies: list):
    """Persist anomalies to database"""
    # Clear old detections for same table+column+method
    AnomalyAlert.query.filter_by(
        table_name=table_name, column_name=column, method=method
    ).delete()

    for a in anomalies:
        alert = AnomalyAlert(
            table_name=table_name,
            column_name=column,
            method=method,
            value=a.get('value'),
            z_score=a.get('z_score'),
            row_index=a.get('row_index'),
            direction=a.get('direction', 'spike'),
            severity=a.get('severity', 'medium')
        )
        db.session.add(alert)
    db.session.commit()


def get_all_alerts(table_name: str = None, resolved: bool = False) -> list:
    """Fetch stored anomaly alerts"""
    q = AnomalyAlert.query
    if table_name:
        q = q.filter_by(table_name=table_name)
    if not resolved:
        q = q.filter_by(is_resolved=False)
    return [a.to_dict() for a in q.order_by(AnomalyAlert.detected_at.desc()).all()]
