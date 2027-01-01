# Electricity use

**The question:** how much electricity does the household use in every hour?

Solar power used at home is worth often two to three times as much as power that is sold. So it matters *when* the household uses electricity, not only how much.

## The idea

There are two ways to know:

- **From a meter file.** The grid company has the use for every hour or quarter. This is much better, and it takes a few minutes to download.
- **From the figure for the year.** Then the tool takes the days of a real house, and scales them to that figure.

Loads that will come later, such as an electric car or a heat pump, are added to either of them.

## A typical house

The pattern is one real house in Germany, measured in 2019, from the open data set WPuQ. An *average* of many houses would look smoother than any real one, and would make solar power look better than it is.

Each day takes the day of 2019 that is nearest in the calendar *and has the same weekday*, because a Sunday differs from a Monday.

### Example 1: which day is used?

15 June 2026 is a Monday, but 15 June 2019 was a Saturday. The nearest Monday in 2019 was 17 June:

```python
>>> import datetime as dt
>>> days = [dt.date(2019, 6, 15) + dt.timedelta(days=n) for n in range(-3, 4)]
>>> str(next(day for day in days if day.weekday() == dt.date(2026, 6, 15).weekday()))
'2019-06-17'
>>> import pandas as pd
>>> from pvviability.consumption import typical_use
>>> from pvviability.project import Household
>>> def day(date, home):
...     hours = pd.date_range(date, periods=24, freq="h", tz="Europe/Stockholm").tz_convert("UTC")
...     return typical_use(home, hours, "Europe/Stockholm", pd.Series(10.0, hours))
>>> home = Household(yearly_kwh=5000)
>>> [round(use, 2) for use in day("2026-06-15", home)[17:21]]             # kWh from 17 to 21
[0.34, 0.35, 0.33, 0.33]
>>> [round(use, 2) for use in day("2019-06-17", home)[17:21]]
[0.34, 0.35, 0.33, 0.33]
```

## Heating

If part of the electricity heats the house, that part follows the weather:

- **20% is spread evenly** over the year, for hot water.
- **80% follows the cold.** An hour counts by how far the average of the last 24 hours is below 17 °C. Above that, the sun, the people and the devices keep the house warm. The average is used because a house cools slowly.

$$
\text{heating in an hour} = Q \left( \frac{0.2}{8766} + 0.8 \cdot \frac{(17 - T_{24})^+}{\sum (17 - T_{24})^+} \right)
$$

The sum runs over one year. $Q$ is the heating of a year in kWh, and 8,766 is the number of hours in an average year. $(\dots)^+$ means that a negative number counts as 0.

### Example 2: half a year of winter

A made-up year has 7 °C in the first half and 20 °C in the second. A house uses 4,000 kWh a year for heating, and nothing else.

```python
>>> hours = pd.date_range("2026-01-01", "2027-01-01", freq="h", tz="UTC", inclusive="left")
>>> half = len(hours) // 2
>>> winter = 4000 * (0.2 / 8766 + 0.8 * (17 - 7) / (half * (17 - 7)))
>>> summer = 4000 * 0.2 / 8766
>>> print(f"{winter:.2f} and {summer:.2f} kWh an hour")
0.82 and 0.09 kWh an hour
>>> temperature = pd.Series([7.0] * half + [20.0] * half, hours)
>>> use = typical_use(Household(yearly_kwh=4000, heating_kwh=4000), hours, "UTC", temperature)
>>> print(f"{use.iloc[1000]:.2f} and {use.iloc[-1000]:.2f} kWh an hour")
0.82 and 0.09 kWh an hour
```

## An electric car

It charges every night from the chosen hour, with the chosen power, until the need of one day is met:

### Example 3: 2,500 kWh a year with a small charger

```python
>>> daily = 2500 / 365
>>> print(f"{daily:.2f} kWh: 3.7 from 22 to 23, and {daily - 3.7:.2f} from 23 to 24")
6.85 kWh: 3.7 from 22 to 23, and 3.15 from 23 to 24
>>> from pvviability.consumption import added_loads
>>> car = Household(yearly_kwh=5000, ev_kwh=2500, ev_start_hour=22, ev_power_kw=3.7)
>>> charging = added_loads(car, hours, "UTC", temperature)
>>> [round(kwh, 2) for kwh in charging.iloc[20:26]]                       # from 20 to 02
[0.0, 0.0, 3.7, 3.15, 0.0, 0.0]
```

## A meter file

The file can have steps of 60, 30 or 15 minutes, with local time, with time in UTC, or with standard time all year. How it is read is described under [Your own files](../../use/files.md).

- **Gaps** of up to 3 hours are filled with straight lines. For longer ones, the tool asks first. Then it takes the average for the same weekday and time.
- **The last 365 days** of the file decide the year that is calculated, with the sun and the prices of the same days.
- **More price years than measured years:** the use is repeated from 52 weeks later. 52 weeks are 364 days, so the weekday stays right.

## What is assumed

| Assumption | Effect |
| --- | --- |
| Without a meter file, the days of one German house | **The largest uncertainty on this page.** A home where someone is in during the day uses more of its own solar power |
| No heating above 17 °C, and one fifth for hot water | As in the Swedish degree days. New houses need heating later |
| The heating of a warm and a cold year differ | The figure for the year is the average over the calculated period |
| The car charges every day, also at weekends, and never from the sun at noon | Charging by day would make solar power worth more. Choose another hour to see it |

## How it is checked

- `test_consumption.py` checks the sum over the year, the weekdays, the cold months, the car at night, and many forms of meter files.
- `test_meter_data_is_repeated_on_the_same_weekday_in_the_other_years` checks the repeated use.
- The examples on this page are tests too.

## Where it is in the code

| What | Where |
| --- | --- |
| Today's use | `typical_use` in [consumption.py](../../../src/pvviability/consumption.py) |
| The car and the heat pump | `added_loads` in [consumption.py](../../../src/pvviability/consumption.py) |
| Reading a meter file | `read_meter` in [consumption.py](../../../src/pvviability/consumption.py) |
| The use, the sun and the prices of the same hours | `build_period` in [matching.py](../../../src/pvviability/matching.py) |
| Making the typical house from the measured data | [build_household_profile.py](../../../tools/build_household_profile.py) |

**If you change something here,** run `python -m pytest tests/test_consumption.py tests/test_matching_and_value.py`. The figures of the examples in `examples/` change with the profile.
