import numpy as np
import pandas as pd

# Table 1 weights from the FRB paper, rows i=0..11 (3-year lookback)
WEIGHTS_3Y = {
    'ffr':     [.09994, .06858, .05093, .03039, .02569, .02001, .01581, .01135, .00739, .00396, .00171, .00039],
    'teny':    [-.00815, -.01400, -.01839, -.02152, -.02322, -.02437, -.02522, -.02591, -.02640, -.02670, -.02012, -.01345],
    'mortg':   [.21743, .14525, .11905, .07750, .06243, .04514, .03370, .02484, .01846, .01373, .00866, .00490],
    'bbb':     [.07927, .09118, .09864, .10047, .10065, .09958, .09766, .09535, .09277, .09008, .06654, .04368],
    'equity':  [-.02132, -.02022, -.01844, -.01616, -.01444, -.01302, -.01175, -.01066, -.00970, -.00887, -.00634, -.00404],
    'housing': [-.03223, -.03127, -.02970, -.02676, -.01978, -.01342, -.00605, .00077, .00424, .00667, .00786, .00886],
    'dollar':  [.048, .048, .045, .039, .031, .023, .017, .012, .008, .005, .002, .000],
}
WEIGHTS_1Y = {k: v[:4] for k, v in WEIGHTS_3Y.items()}

QUARTER_BDAYS = 63  # approximate business days per quarter

RATE_VARS = {'ffr', 'teny', 'mortg', 'bbb'}
PRICE_VARS = {'equity', 'housing'}
DOLLAR_VARS = {'dollar'}

VAR_LABELS = {
    'ffr':     'Fed Funds Rate',
    'teny':    '10-Year Treasury',
    'mortg':   '30-Year Mortgage',
    'bbb':     'BBB Corporate Yield',
    'equity':  'Equity Prices',
    'housing': 'House Prices',
    'dollar':  'Dollar Index',
}


def compute_deltas(data: pd.DataFrame) -> pd.DataFrame:
    """
    3-month changes per the paper's methodology, computed daily.

    Rates: avg(last 63 bdays) - avg(prior 63 bdays)
    Prices: 100 * log(today / 63-bdays-ago)   [point-to-point]
    Dollar: 100 * log(avg(last 63 bdays) / avg(prior 63 bdays))
    """
    q = QUARTER_BDAYS
    deltas = {}
    for var in data.columns:
        s = data[var]
        if var in RATE_VARS:
            deltas[var] = s.rolling(q).mean() - s.shift(q).rolling(q).mean()
        elif var in PRICE_VARS:
            deltas[var] = 100.0 * (np.log(s) - np.log(s.shift(q)))
        elif var in DOLLAR_VARS:
            avg_now = s.rolling(q).mean()
            avg_prev = s.shift(q).rolling(q).mean()
            deltas[var] = 100.0 * (np.log(avg_now) - np.log(avg_prev))
    return pd.DataFrame(deltas, index=data.index)


def compute_contributions(deltas: pd.DataFrame, weights: dict) -> pd.DataFrame:
    """Apply lagged weights to delta series to get per-variable contributions."""
    q = QUARTER_BDAYS
    contribs = {}
    for var, w_list in weights.items():
        c = pd.Series(0.0, index=deltas.index)
        for i, w in enumerate(w_list):
            c = c + w * deltas[var].shift(i * q)
        contribs[var] = c
    return pd.DataFrame(contribs, index=deltas.index)


def compute_fci(data: pd.DataFrame, lookback: str = '3y'):
    """
    Returns (fci, contributions, deltas) as DataFrames/Series.
    lookback: '3y' (baseline) or '1y'
    """
    weights = WEIGHTS_3Y if lookback == '3y' else WEIGHTS_1Y
    deltas = compute_deltas(data)
    contribs = compute_contributions(deltas, weights)
    fci = contribs.sum(axis=1)
    return fci, contribs, deltas
