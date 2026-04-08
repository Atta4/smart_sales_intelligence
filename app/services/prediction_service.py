"""
Prediction / Forecasting Service
Models: Linear Regression, Moving Average, Exponential Smoothing
Uses scikit-learn for ML-based forecasting.
"""
import logging
import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.preprocessing import PolynomialFeatures
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from app.services.etl_service import get_dataframe

logger = logging.getLogger(__name__)


# ════════════════════════════════════════════════════════════════
# LINEAR REGRESSION FORECAST
# ════════════════════════════════════════════════════════════════

def linear_regression_forecast(table_name: str, schema: list,
                                target_col: str, periods: int = 6,
                                degree: int = 1) -> dict:
    """
    Train a polynomial linear regression on the target column
    and forecast `periods` future values.
    degree=1 → linear, degree=2 → quadratic
    """
    df = get_dataframe(table_name)
    if df.empty or target_col not in df.columns:
        return {'error': f'Column {target_col} not found'}

    series = pd.to_numeric(df[target_col], errors='coerce').dropna().reset_index(drop=True)
    n = len(series)

    if n < 5:
        return {'error': 'Need at least 5 data points to forecast'}

    # Feature: time index
    X = np.arange(n).reshape(-1, 1)
    y = series.values

    if degree > 1:
        poly = PolynomialFeatures(degree=degree)
        X_transformed = poly.fit_transform(X)
    else:
        X_transformed = X

    model = LinearRegression()
    model.fit(X_transformed, y)

    # In-sample predictions
    y_pred_in = model.predict(X_transformed)

    # Metrics
    mae = float(mean_absolute_error(y, y_pred_in))
    rmse = float(np.sqrt(mean_squared_error(y, y_pred_in)))
    r2 = float(r2_score(y, y_pred_in))

    # Future forecast
    future_X = np.arange(n, n + periods).reshape(-1, 1)
    if degree > 1:
        future_X = poly.transform(future_X)
    forecast = model.predict(future_X).tolist()

    return {
        'model': f'Polynomial Regression (degree={degree})',
        'target_col': target_col,
        'historical': {
            'labels': [f'P{i+1}' for i in range(n)],
            'actual': [round(float(v), 4) for v in y],
            'fitted': [round(float(v), 4) for v in y_pred_in]
        },
        'forecast': {
            'labels': [f'F{i+1}' for i in range(periods)],
            'values': [round(float(v), 4) for v in forecast]
        },
        'metrics': {
            'mae': round(mae, 4),
            'rmse': round(rmse, 4),
            'r2': round(r2, 4),
            'mape': round(_mape(y, y_pred_in), 2)
        }
    }


# ════════════════════════════════════════════════════════════════
# MOVING AVERAGE FORECAST
# ════════════════════════════════════════════════════════════════

def moving_average_forecast(table_name: str, target_col: str,
                             window: int = 5, periods: int = 6) -> dict:
    """Simple moving average forecast — last window average projected forward"""
    df = get_dataframe(table_name)
    if df.empty or target_col not in df.columns:
        return {'error': f'Column {target_col} not found'}

    series = pd.to_numeric(df[target_col], errors='coerce').dropna().reset_index(drop=True)
    n = len(series)
    window = min(window, n)

    rolling_avg = series.rolling(window=window).mean()
    last_avg = float(rolling_avg.iloc[-1])

    # Add slight linear trend from the window
    if n >= window * 2:
        trend = float(series.iloc[-1] - series.iloc[-(window * 2)])
        trend_per_step = trend / window
    else:
        trend_per_step = 0

    forecast = [round(last_avg + trend_per_step * (i + 1), 4) for i in range(periods)]

    fitted = rolling_avg.fillna(series.mean()).tolist()
    mae = float(mean_absolute_error(series, fitted))
    rmse = float(np.sqrt(mean_squared_error(series, fitted)))

    return {
        'model': f'Moving Average (window={window})',
        'target_col': target_col,
        'historical': {
            'labels': [f'P{i+1}' for i in range(n)],
            'actual': [round(float(v), 4) for v in series],
            'fitted': [round(float(v), 4) for v in fitted]
        },
        'forecast': {
            'labels': [f'F{i+1}' for i in range(periods)],
            'values': forecast
        },
        'metrics': {
            'mae': round(mae, 4),
            'rmse': round(rmse, 4),
            'r2': None,
            'mape': round(_mape(series, fitted), 2)
        }
    }


# ════════════════════════════════════════════════════════════════
# EXPONENTIAL SMOOTHING
# ════════════════════════════════════════════════════════════════

def exponential_smoothing_forecast(table_name: str, target_col: str,
                                    alpha: float = 0.3, periods: int = 6) -> dict:
    """Simple exponential smoothing"""
    df = get_dataframe(table_name)
    if df.empty or target_col not in df.columns:
        return {'error': f'Column {target_col} not found'}

    series = pd.to_numeric(df[target_col], errors='coerce').dropna().reset_index(drop=True).tolist()
    n = len(series)

    smoothed = [series[0]]
    for i in range(1, n):
        s = alpha * series[i] + (1 - alpha) * smoothed[-1]
        smoothed.append(s)

    last = smoothed[-1]
    forecast = [round(last, 4)] * periods   # flat forecast (SES)

    mae = float(mean_absolute_error(series, smoothed))
    rmse = float(np.sqrt(mean_squared_error(series, smoothed)))

    return {
        'model': f'Exponential Smoothing (α={alpha})',
        'target_col': target_col,
        'historical': {
            'labels': [f'P{i+1}' for i in range(n)],
            'actual': [round(float(v), 4) for v in series],
            'fitted': [round(float(v), 4) for v in smoothed]
        },
        'forecast': {
            'labels': [f'F{i+1}' for i in range(periods)],
            'values': forecast
        },
        'metrics': {
            'mae': round(mae, 4),
            'rmse': round(rmse, 4),
            'r2': None,
            'mape': round(_mape(series, smoothed), 2)
        }
    }


def _mape(actual, predicted) -> float:
    """Mean Absolute Percentage Error"""
    actual = np.array(actual, dtype=float)
    predicted = np.array(predicted, dtype=float)
    non_zero = actual != 0
    if non_zero.sum() == 0:
        return 0.0
    return float(np.mean(np.abs((actual[non_zero] - predicted[non_zero]) / actual[non_zero])) * 100)
