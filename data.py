import pandas as pd
import yfinance as yf
from fn import fred, load_nom_yld

START = '1990-01-01'

# FRED series IDs (equity replaced by yfinance; see fetch_all)
FRED_SERIES = {
    'ffr':     'DFF',                  # daily
    'mortg':   'MORTGAGE30US',         # weekly → ffill
    'bbb':     'DBAA',                 # Moody's Baa daily (≈ BBB), back to 1986
    'housing': 'USAUCSFRCONDOSMSAMID', # Zillow HPI monthly → ffill
    'dollar':  'DTWEXBGS',             # nominal broad dollar daily (from 2006)
    'dollar_m': 'DTWEXM',             # monthly broad dollar (backfill pre-2006)
}


def _fetch_fred_series() -> dict[str, pd.Series]:
    ids = list(FRED_SERIES.values())
    raw = fred(ids)
    out = {}
    for key, sid in FRED_SERIES.items():
        s = raw[sid].copy()
        s.index = pd.to_datetime(s.index)
        out[key] = s.sort_index()
    return out


def _fetch_equity() -> pd.Series:
    """Dow Jones Industrial Average via yfinance (full history, no FRED licensing restriction)."""
    df = yf.download('^DJI', start=START, auto_adjust=True, progress=False)
    s = df['Close'].squeeze()
    s.name = 'equity'
    return s.sort_index()


def _stitch_dollar(daily: pd.Series, monthly: pd.Series) -> pd.Series:
    """Extend pre-2006 dollar history using monthly broad index, rescaled at splice."""
    if daily.dropna().empty:
        return daily
    cutoff = daily.dropna().index[0]
    monthly_bd = monthly.dropna().resample('B').ffill()
    splice_m = monthly_bd.loc[:cutoff].iloc[-1] if not monthly_bd.loc[:cutoff].empty else None
    splice_d = daily.dropna().iloc[0]
    scale = (splice_d / splice_m) if splice_m else 1.0
    pre = monthly_bd.loc[:cutoff] * scale
    combined = pd.concat([pre, daily.dropna()])
    return combined[~combined.index.duplicated(keep='last')]


def fetch_all() -> pd.DataFrame:
    """Return a business-day-indexed DataFrame with the 7 FCI-G input series."""
    raw = _fetch_fred_series()

    # 10-year Treasury par yield from Fed Board Svensson model; fall back to DGS10
    try:
        teny_raw = load_nom_yld()
        teny_raw.index = pd.to_datetime(teny_raw.index)
    except Exception:
        teny_raw = fred('DGS10')
        teny_raw.index = pd.to_datetime(teny_raw.index)

    equity_raw = _fetch_equity()
    dollar_full = _stitch_dollar(raw['dollar'], raw['dollar_m'])

    end = pd.Timestamp.today().normalize()
    idx = pd.bdate_range(START, end)

    def align(s: pd.Series) -> pd.Series:
        # dropna removes NaN placeholders FRED returns for non-trading days;
        # reindex ffill propagates NaN when NaN itself is the last value
        return s.dropna().reindex(idx, method='ffill')

    return pd.DataFrame({
        'ffr':     align(raw['ffr']),
        'teny':    align(teny_raw),
        'mortg':   align(raw['mortg']),
        'bbb':     align(raw['bbb']),
        'equity':  align(equity_raw),
        'housing': align(raw['housing']),
        'dollar':  align(dollar_full),
    })
