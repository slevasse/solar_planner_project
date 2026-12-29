"""Build src/pvviability/data/household_profile.csv from measured data. Needs h5py.

Source: Schlemminger et al. (2021), WPuQ, https://zenodo.org/records/5642902, CC BY 4.0.
Download 2019_data_60min.hdf5 and pass its path.

House SFH11 is used because it has no missing hours and is typical of the 37 measured houses:
it uses 3,105 kWh a year (median 3,046), 27.6% of it in winter and 22.3% in summer, and it would
use 40.7% of its own solar power (median 40.7%). An average of all houses would be smoother than
any real house, and would overstate self-use. Heating is not included.
"""

import sys
from pathlib import Path

import h5py
import pandas as pd

HOUSE = "NO_PV/SFH11/HOUSEHOLD/table"
OUT = Path(__file__).parents[1] / "src" / "pvviability" / "data" / "household_profile.csv"

table = h5py.File(sys.argv[1])[HOUSE]
power = pd.Series(table["P_TOT"], pd.to_datetime(table["index"], unit="s", utc=True))
local = power.tz_convert("Europe/Berlin")
local = local[local.index.year == 2019]
days = local.groupby([local.index.dayofyear, local.index.hour]).mean().unstack()
days = days.reindex(index=range(1, 366), columns=range(24))
days = days.interpolate(axis=1, limit_direction="both")  # the hour skipped in March
days = days / days.to_numpy().sum() * 1e6  # Wh per 1,000 kWh a year
days.round(1).to_csv(OUT, index_label="day_of_2019")
