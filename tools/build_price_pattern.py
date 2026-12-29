"""Build src/pvviability/data/price_pattern.csv: how Swedish spot prices vary over day and year.

Source: Ember, European wholesale electricity prices, hourly, https://ember-energy.org, CC BY 4.0,
based on ENTSO-E. Pass the path of Sweden.csv from the ZIP file. Only averaged ratios are stored:
month and local hour, relative to the yearly mean, over 2023 to 2025. No prices are stored.
"""

import sys
from pathlib import Path

import pandas as pd

OUT = Path(__file__).parents[1] / "src" / "pvviability" / "data" / "price_pattern.csv"

raw = pd.read_csv(sys.argv[1])
price = pd.Series(raw["Price (EUR/MWhe)"].to_numpy(),
                  pd.to_datetime(raw["Datetime (UTC)"], utc=True)).tz_convert("Europe/Stockholm")
years = []
for year in (2023, 2024, 2025):
    one = price[price.index.year == year]
    years.append((one / one.mean()).groupby([one.index.month, one.index.hour]).mean().unstack())
(sum(years) / len(years)).round(3).to_csv(OUT, index_label="month")
