
from env import fred_api_key
import requests
import time
import pandas as pd
import io

def fred(series_id):
    if type(series_id) == list:
        dfs = []
        failed_vars = []
        for i in series_id:
            url = f'https://api.stlouisfed.org/fred/series/observations?series_id={i}&api_key={fred_api_key}&file_type=json'
            response = requests.get(url)
            data = response.json()
            try:
                observations = data['observations']
            except KeyError:
                failed_vars.append(i)
                continue
            df = pd.DataFrame(observations).set_index('date')
            df = df['value'].replace('.', pd.NA).astype(float).rename(i)
            time.sleep(0.5)
            dfs.append(df)
        df = pd.concat(dfs, axis=1)
        if failed_vars:
            print(f"Failed to fetch data for the following series_ids: {', '.join(failed_vars)}")
    elif type(series_id) == str:
        url = f'https://api.stlouisfed.org/fred/series/observations?series_id={series_id}&api_key={fred_api_key}&file_type=json'
        response = requests.get(url)
        data = response.json()
        observations = data['observations']
        df = pd.DataFrame(observations).set_index('date')
        df = df['value'].replace('.', pd.NA).astype(float).rename(series_id)
    else:
        raise ValueError('series_id must be a string or a list of strings')

    return df.sort_index()


def load_nom_yld():
    nom_yld_url = 'https://www.federalreserve.gov/data/yield-curve-tables/feds200628.csv'
    headers = {'User-Agent': 'Mozilla/5.0'}
    resp = requests.get(nom_yld_url, headers=headers)
    resp.raise_for_status()
    df = pd.read_csv(io.StringIO(resp.text), skiprows=9)
    df = df.rename(columns={'Date': 'date'})
    df['date'] = pd.to_datetime(df['date'])
    df = df.set_index('date')
    return df['SVENPY10']