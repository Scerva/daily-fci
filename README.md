# Daily FCI-G

A Flask web app that replicates the Federal Reserve Board's **Financial Conditions Impulse on Growth (FCI-G)** index at daily frequency, with an interactive Plotly dashboard.

## What it does

The FCI-G measures how much current financial conditions are expected to add to or subtract from real GDP growth over the following year (in percentage points). Positive values are headwinds; negative values are tailwinds.

This app computes the index daily by forward-filling monthly/quarterly inputs and using 63-business-day rolling windows in place of calendar quarter-end observations. It also overlays the official monthly series published by the Federal Reserve Board for reference.

**Seven input variables:**

| Variable | Source |
|---|---|
| Federal Funds Rate | FRED `DFF` |
| 10-Year Treasury Yield | Fed Board Svensson yield curve (`SVENPY10`) |
| 30-Year Mortgage Rate | FRED `MORTGAGE30US` |
| BBB Corporate Yield | FRED `DBAA` (Moody's Baa) |
| Equity Prices (DJIA) | Yahoo Finance `^DJI` |
| House Prices (Zillow HPI) | FRED `USAUCSFRCONDOSMSAMID` |
| Broad Dollar Index | FRED `DTWEXBGS` (spliced with `DTWEXM` pre-2006) |

## Features

- Interactive FCI-G timeseries chart (3-year and 1-year lookback, daily computed + official monthly)
- Stacked bar chart of per-variable contributions
- CSV exports for input data and contributions
- Auto-refresh at midnight and noon daily
- Manual refresh button

## Setup

**1. Clone the repo**
```bash
git clone https://github.com/Scerva/daily-fci.git
cd daily-fci
```

**2. Create a virtual environment and install dependencies**
```bash
python -m venv .venv
source .venv/bin/activate
pip install flask pandas plotly requests yfinance python-dotenv
```

**3. Set your FRED API key**

Get a free key at [fred.stlouisfed.org/docs/api/api_key.html](https://fred.stlouisfed.org/docs/api/api_key.html), then create a `.env` file:
```
FRED_API_KEY=your_key_here
```

**4. Run**
```bash
python app.py
```

Open [http://localhost:5050](http://localhost:5050).

## Methodology

Weights are the VAR impulse responses from Table 1 of:

> Edge, R. M., and Rudd, J. B. (2023). "A New Index to Measure U.S. Financial Conditions." *FEDS Notes*. Board of Governors of the Federal Reserve System. — [Source](https://www.federalreserve.gov/econres/notes/feds-notes/a-new-index-to-measure-us-financial-conditions-20230630.html)

3-month changes are computed as:
- **Rates** (FFR, 10Y, mortgage, BBB): `rolling(63).mean() − shift(63).rolling(63).mean()`
- **Prices** (equity, housing): `100 × log(Xₜ / Xₜ₋₆₃)`
- **Dollar**: `100 × log(rolling(63).mean() / shift(63).rolling(63).mean())`

Contributions are the weighted sums across 12 quarterly lags (3-year) or 4 lags (1-year).
