import io
import json
import threading
import time
from datetime import datetime, timedelta

import pandas as pd
import plotly
import plotly.graph_objects as go
import requests
from flask import Flask, Response, render_template, jsonify

from data import fetch_all
from fci import VAR_LABELS, compute_fci

app = Flask(__name__)

# ── official Fed monthly series ────────────────────────────────────────────────
_OFFICIAL_URLS = {
    '3y': 'https://www.federalreserve.gov/econres/notes/feds-notes/fci_g_public_monthly_3yr.csv',
    '1y': 'https://www.federalreserve.gov/econres/notes/feds-notes/fci_g_public_monthly_1yr.csv',
}
_OFFICIAL_COL = {
    '3y': 'FCI-G Index (baseline)',
    '1y': 'FCI-G Index (one-year lookback)',
}


def _fetch_official() -> dict[str, pd.Series]:
    out = {}
    for key, url in _OFFICIAL_URLS.items():
        resp = requests.get(url, headers={'User-Agent': 'Mozilla/5.0'}, timeout=15)
        resp.raise_for_status()
        df = pd.read_csv(io.StringIO(resp.text), parse_dates=['date'], index_col='date')
        out[key] = df[_OFFICIAL_COL[key]].rename(f'official_{key}')
    return out


# ── data cache ────────────────────────────────────────────────────────────────
_cache_lock = threading.Lock()
_cache: dict = {}


def _auto_refresh():
    """Background thread: clear cache at midnight and noon each day."""
    while True:
        now = datetime.now()
        midnight = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        noon = now.replace(hour=12, minute=0, second=0, microsecond=0)
        if noon <= now:
            noon += timedelta(days=1)
        sleep_seconds = (min(midnight, noon) - now).total_seconds()
        time.sleep(sleep_seconds)
        with _cache_lock:
            _cache.clear()


threading.Thread(target=_auto_refresh, daemon=True).start()


def _get_cache():
    with _cache_lock:
        if _cache:
            return _cache
        raw = fetch_all()
        fci_3y, contrib_3y, deltas_3y = compute_fci(raw, '3y')
        fci_1y, _, _                  = compute_fci(raw, '1y')

        valid = fci_3y.dropna().index
        _cache['raw']        = raw.loc[valid]
        _cache['fci_3y']     = fci_3y.loc[valid]
        _cache['fci_1y']     = fci_1y.loc[valid]
        _cache['contrib_3y'] = contrib_3y.loc[valid]
        _cache['deltas']     = deltas_3y.loc[valid]
        _cache['official']   = _fetch_official()
        return _cache


# ── chart builders ────────────────────────────────────────────────────────────

# Contribution bar colors — richer, distinguishable palette
COLORS = {
    'ffr':     '#d62728',   # red
    'teny':    '#ff7f0e',   # orange
    'mortg':   '#8c564b',   # brown
    'bbb':     '#9467bd',   # purple
    'equity':  '#2ca02c',   # green
    'housing': '#1f77b4',   # blue
    'dollar':  '#e377c2',   # pink
}

# Line colors for FCI-G hero chart
# Daily computed: solid, full opacity
# Official monthly: same hue family but lighter / translucent
_C_DARK   = '#1a1a2e'           # deep navy-black  → daily 3yr
_C_RED    = '#c0392b'           # deep red         → daily 1yr
_C_DARK_L = 'rgba(26,26,46,0.30)'   # same hue, 30% opacity → official 3yr
_C_RED_L  = 'rgba(192,57,43,0.30)'  # same hue, 30% opacity → official 1yr


def _fci_figure(
    fci_3y: pd.Series,
    fci_1y: pd.Series,
    official: dict[str, pd.Series],
) -> dict:
    fig = go.Figure()

    # Official monthly series (behind, lighter)
    o3 = official.get('3y')
    if o3 is not None:
        fig.add_trace(go.Scatter(
            x=o3.index, y=o3.values,
            name='FCI-G Official 3yr (monthly)',
            mode='lines+markers',
            line=dict(color=_C_DARK_L, width=2),
            marker=dict(color=_C_DARK_L, size=3),
            hovertemplate='%{x|%Y-%m-%d}<br>%{y:.3f}<extra>Official 3yr</extra>',
        ))

    o1 = official.get('1y')
    if o1 is not None:
        fig.add_trace(go.Scatter(
            x=o1.index, y=o1.values,
            name='FCI-G Official 1yr (monthly)',
            mode='lines+markers',
            line=dict(color=_C_RED_L, width=2, dash='dot'),
            marker=dict(color=_C_RED_L, size=3),
            hovertemplate='%{x|%Y-%m-%d}<br>%{y:.3f}<extra>Official 1yr</extra>',
        ))

    # Daily computed series (front, full opacity)
    fig.add_trace(go.Scatter(
        x=fci_3y.index, y=fci_3y.values,
        name='FCI-G Daily 3yr',
        line=dict(color=_C_DARK, width=1.5),
        hovertemplate='%{x|%Y-%m-%d}<br>%{y:.3f}<extra>Daily 3yr</extra>',
    ))
    fig.add_trace(go.Scatter(
        x=fci_1y.index, y=fci_1y.values,
        name='FCI-G Daily 1yr',
        line=dict(color=_C_RED, width=1.2, dash='dot'),
        hovertemplate='%{x|%Y-%m-%d}<br>%{y:.3f}<extra>Daily 1yr</extra>',
    ))

    fig.add_hline(y=0, line_width=1, line_dash='dash', line_color='#adb5bd')
    fig.update_layout(
        title='Financial Conditions Impulse on Growth (FCI-G)',
        xaxis_title=None,
        yaxis_title='Headwind / Tailwind to 1-yr GDP growth (%)',
        legend=dict(orientation='h', yanchor='bottom', y=1.02, xanchor='right', x=1),
        hovermode='x unified',
        margin=dict(l=60, r=20, t=60, b=40),
        height=440,
        plot_bgcolor='#ffffff',
        paper_bgcolor='#ffffff',
    )
    return fig.to_dict()


def _contribution_figure(contrib: pd.DataFrame) -> dict:
    fig = go.Figure()
    for var in contrib.columns:
        fig.add_trace(go.Bar(
            x=contrib.index,
            y=contrib[var].values,
            name=VAR_LABELS[var],
            marker_color=COLORS[var],
            hovertemplate='%{x|%Y-%m-%d}<br>%{y:.3f}<extra>' + VAR_LABELS[var] + '</extra>',
        ))
    fig.update_layout(
        barmode='relative',
        title='Contributions to FCI-G (Daily, 3-year lookback)',
        xaxis_title=None,
        yaxis_title='Contribution to 1-yr GDP growth (%)',
        legend=dict(orientation='h', yanchor='bottom', y=1.02, xanchor='right', x=1),
        hovermode='x unified',
        margin=dict(l=60, r=20, t=60, b=40),
        height=380,
        bargap=0,
        plot_bgcolor='#ffffff',
        paper_bgcolor='#ffffff',
    )
    return fig.to_dict()


# ── routes ────────────────────────────────────────────────────────────────────
@app.route('/')
def index():
    c = _get_cache()
    fig1 = _fci_figure(c['fci_3y'], c['fci_1y'], c['official'])
    fig2 = _contribution_figure(c['contrib_3y'])
    last_updated = c['fci_3y'].index[-1].strftime('%Y-%m-%d')
    return render_template(
        'index.html',
        fig1=json.dumps(fig1, cls=plotly.utils.PlotlyJSONEncoder),
        fig2=json.dumps(fig2, cls=plotly.utils.PlotlyJSONEncoder),
        last_updated=last_updated,
    )


@app.route('/export/inputs')
def export_inputs():
    c = _get_cache()
    buf = io.StringIO()
    c['raw'].rename(columns={
        'ffr': 'FFR', 'teny': '10Y_Treasury', 'mortg': '30Y_Mortgage',
        'bbb': 'BBB_Corporate', 'equity': 'Equity_Index',
        'housing': 'House_Price_Index', 'dollar': 'Dollar_Index',
    }).to_csv(buf)
    return Response(
        buf.getvalue(),
        mimetype='text/csv',
        headers={'Content-Disposition': 'attachment; filename=fci_inputs.csv'},
    )


@app.route('/export/contributions')
def export_contributions():
    c = _get_cache()
    buf = io.StringIO()
    contrib = c['contrib_3y'].copy()
    contrib.columns = [VAR_LABELS[v] for v in contrib.columns]
    contrib['FCI-G'] = c['fci_3y']
    contrib.to_csv(buf)
    return Response(
        buf.getvalue(),
        mimetype='text/csv',
        headers={'Content-Disposition': 'attachment; filename=fci_contributions.csv'},
    )


@app.route('/refresh', methods=['POST'])
def refresh():
    with _cache_lock:
        _cache.clear()
    return jsonify({'status': 'ok'})


if __name__ == '__main__':
    app.run(debug=True, port=5050)
