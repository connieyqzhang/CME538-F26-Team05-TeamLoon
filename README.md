# Weather-Related Public Transit Delay Predictor

Predicting when weather will delay TTC buses, and which stops need infrastructure fixes first. **Team Loon**, CME538 (University of Toronto): Dana Bou Saab, Connie Zhang, Michelle DeLoyde, Nikita Chiduku.

<div align="center">
<a href="https://connieyqzhang.github.io/CME538-F26-Team05-TeamLoon/">
  <img src="deliverables/deliverable-2/figures/thessian_delay_plot.png" alt="Interactive map preview" width="30%">
</a>

  *Click the image to explore an interactive precipitation map for September 25, 2025*
</div>

---

## Contents
- [Overview](#overview)
- [Research question](#research-question)
- [Key results](#key-results)
- [Repository structure](#repository-structure)
- [Datasets](#datasets)
- [How to run](#how-to-run)
- [Methodology](#methodology)
- [Using the saved model](#using-the-saved-model)
- [Limitations](#limitations)
- [Future work](#future-work)
- [References](#references)

---

## Overview
Extreme precipitation events have become more common in the City of Toronto over the past several years. The city has been hit by several 100-year storms and blizzards, leading to floods and billions of dollars in infrastructure damage [1]. On 2 September 2026 a 100-year storm brought 100 to 150 mm of rain [2], and on 25 January 2026 Toronto had its snowiest day on record [3].

This project combines eleven years of TTC bus delay records with the City of Toronto rain gauge network, Environment and Climate Change Canada (ECCC) weather and snow data, and the TTC GTFS schedule to:

1. predict, hour by hour, the risk that a weather-related bus delay will start somewhere in the city, and
2. rank the bus stops that fail most often in storms compared with how much service they carry, to show where infrastructure fixes would help most.

The final report and presentation are in [`deliverables/final-report/`](deliverables/final-report/).

---

## Research question
**Given the weather of the past hours and days, will a weather-related TTC bus delay start in the coming hour? And which stops fail most often in storms?**

- **Target:** a weather-related bus delay starting anywhere in the city in a given hour (yes / no). The model output is a risk score from 0 to 1.
- **Users:**
  - **Riders** check the risk before travelling and leave extra time (alert threshold 0.5).
  - **TTC operations staff** use it to stage crews and spare buses before a storm (alert threshold 0.7, fewer false alarms).
  - **TTC and City infrastructure planners** use the stop ranking to decide where to check road grade, drainage and snow clearing first.

---

## Key results
All results are on **July 2025 to September 2026**, a period the model never saw in training. 95% confidence intervals come from resampling the test days 1,000 times.

| Result | Value | 95% CI |
|---|---|---|
| Hourly ROC-AUC (random forest, 13 features) | **0.956** | 0.941 to 0.967 |
| Daily ROC-AUC | **0.965** | 0.949 to 0.980 |
| Hourly PR-AUC (no-skill value 0.024) | 0.417 | 0.293 to 0.537 |
| Same model with no weather inputs (season and time only) | 0.731 | |

**Daily alerts** (431 test days, 58 with a weather delay):

| Alert | Delay days caught | Alerts that were real | False alarm days |
|---|---|---|---|
| Always "no delay" (86.5% "accurate") | 0% | – | 0 |
| Rule: freezing with any precipitation | 60% | 55% | 29 |
| Rule: 1+ cm snow or 10+ mm rain | 53% | 46% | 36 |
| **Model, rider threshold (0.5)** | **91%** | **60%** | 36 |
| **Model, TTC staff threshold (0.7)** | **72%** | **70%** | 18 |

**What we learned**
- **Snow on the ground is the main trigger.** It is the model's strongest input; every day with 5+ cm of snow had weather delays, and dry days with old snow cover still had delays about a quarter of the time.
- **Delays cluster before the morning rush.** 87% of weather delays (2025+) were December to March, and 30% started between 6 and 10 am. On 15 January 2026 the risk was about 0.8 from midnight, five hours before the first wave of delays.
- **The model misses short summer downpours.** All five missed delay days were warm-weather rain days. Most false alarms were cold days with old snow on the ground.
- **Location is only partly predictable.** Ranking 500 m cells within a storm day scores ROC-AUC 0.84, only slightly better than ranking by past delays (0.79).
- **A few places fail again and again.** Ranked by storm days per bus route (from GTFS), the top five locations for infrastructure fixes are:
  1. Haldon Ave, East York Acres (routes 64, 87)
  2. Southwood Dr at Glen Ames (64)
  3. Runnymede Rd at Morningside Ave (71, 77)
  4. Old Dundas St at Lundy Ave (55, 79)
  5. Dufferin St at Holmesdale Rd (29, 929)

  All 20 of the worst locations in 2015–2024 had weather delays again in 2025–2026. The 64 Main and 29/929 Dufferin corridors each have six locations in the top 50.

---

## Repository structure
```
README.md
index.html                         interactive precipitation map (GitHub Pages)
notebooks/
  requirements.txt                 Python packages
  TTC Bus Delay Creation.ipynb     Part 1: clean and geocode all 2014-2024 bus delays
                                   Part 2: label and place the weather delays, 2015-2026
  WeatherData.ipynb                rain gauges (hourly), ECCC temperature, daily snow, present weather
  Delay Modelling v2.ipynb         features, when and where models, baselines, confidence intervals,
                                   error analysis, thresholds, calibration; saves the model
  Weather Delay Insights.ipynb     exploratory analysis and stop infrastructure priority
  Cleaned_up_model_20261205.ipynb  earlier version of the model (kept for reference)
data/                              processed data read by the notebooks
models/
  delay_model.joblib               trained hourly model, its 13 inputs, thresholds and calibration
  model_info.json                  the same information in readable form
deliverables/
  deliverable-1/                   proposal and architecture diagram
  deliverable-2/                   progress report, figures, individual contributions
  final-report/                    final-report.pdf, presentation.pdf, workflow.png
```

### Data files
| File | Made by | What it is |
|---|---|---|
| `2015-2024 Scraped Weather Delays.csv` | (pre-2025 labelling) | Pre-2025 delays matched to weather posts from @TTCnotices |
| `tweets_TTCnotices_weather.csv` | (pre-2025 labelling) | The @TTCnotices posts behind those labels (kept as the source) |
| `2025-2026 Scraped Station Locations.csv` | (geocoding) | Coordinates for delay locations that did not match a GTFS stop, each checked on a map |
| `weather_bus_delays_gdf.geojson` | TTC Bus Delay Creation | **The target:** 2,194 weather-related bus delays with coordinates, 2015–2026 |
| `eda_delays_geo.csv.gz` | TTC Bus Delay Creation | Every located bus delay 2014–2024 (any cause), used for route shares |
| `stops.txt` | TTC GTFS | Stop names and coordinates used for geocoding |
| `hourly_rainfall_by_gauge.csv` | WeatherData | Hourly rain at each City gauge, 2015–2026 (missing kept as missing) |
| `gauges.geojson` | WeatherData | Rain gauge locations |
| `hourly_weather.csv` | WeatherData | Hourly temperature and dew point, Toronto City (ECCC) |
| `daily_weather.csv` | WeatherData | Daily snow on ground, snowfall and rain, Toronto Pearson (ECCC) |
| `hourly_weather_pearson.csv` | WeatherData | Weather reported each hour at Pearson (freezing rain, ice pellets, snow); "NA" = nothing reported |
| `gtfs_stop_service.csv` | Weather Delay Insights (appendix) | Bus routes and scheduled trips at each stop, from the full GTFS feed |
| `gtfs_route_service.csv` | Weather Delay Insights (appendix) | Weekday trips and bus-km per route |
| `stop_infrastructure_priority.csv` | Weather Delay Insights | **Output:** 677 weather-delay locations ranked for infrastructure fixes |
| `neighbourhoods.json` | City of Toronto | Neighbourhood outlines, used for the 500 m grid and maps |
| `rain data/` | City of Toronto | Neighbourhood shapefile (not used by the current notebooks) |

---

## Datasets
| Dataset | Source | Use | Period |
|---|---|---|---|
| TTC Bus Delay Data | [Toronto Open Data](https://open.toronto.ca/dataset/ttc-bus-delay-data/) | Weather-related delays (code MFWEA from 2025); all delays for route shares | 2014–2026 |
| Rain Gauge Locations and Precipitation | [Toronto Open Data](https://open.toronto.ca/dataset/rain-gauge-locations-and-precipitation/) | Hourly rain at 43 located gauges (5-minute readings) | 2015–2026 |
| ECCC hourly climate, Toronto City (6158355) | [ECCC climate-hourly API](https://api.weather.gc.ca/collections/climate-hourly) | Temperature, dew point | 2015–2026 |
| ECCC daily climate, Toronto Pearson (6158731) | [ECCC climate-daily API](https://api.weather.gc.ca/collections/climate-daily) | Snow on ground, snowfall, rain | 2015–2026 |
| ECCC hourly present weather, Toronto Pearson (6158731) | [ECCC climate-hourly API](https://api.weather.gc.ca/collections/climate-hourly) | Freezing rain, freezing drizzle, ice pellets | 2015–2026 |
| TTC GTFS routes and schedules | [Toronto Open Data](https://open.toronto.ca/dataset/merged-gtfs-ttc-routes-and-schedules/) | Bus routes and trips at each stop (Nov–Dec 2026 schedule) | 2026 |
| @TTCnotices service alerts | [X](https://x.com/TTCnotices) | Labelling weather delays before 2025 | 2015–2024 |
| Open-Meteo forecast API | [Open-Meteo](https://open-meteo.com/) | Live weather for the API | Real time |
| TTC GTFS Realtime | [Toronto Open Data](https://open.toronto.ca/dataset/ttc-gtfs-realtime-gtfs-rt/) | Live service disruptions | Real time |

---

## How to run
```bash
pip install -r notebooks/requirements.txt
```
Python 3.11 or newer. Open the notebooks from the repository root or from `notebooks/`; each one finds the `data/` folder either way.

Run in this order. The processed files are already in `data/`, so you can start at step 3 without repeating any downloads.

| Step | Notebook | Downloads | Writes | Time |
|---|---|---|---|---|
| 1 | TTC Bus Delay Creation | Bus delay files, GTFS (Toronto Open Data) | `weather_bus_delays_gdf.geojson`, `eda_delays_geo.csv.gz` | ~5 min |
| 2 | WeatherData | Rain gauges, ECCC hourly, daily and present weather | `hourly_rainfall_by_gauge.csv`, `gauges.geojson`, `hourly_weather.csv`, `daily_weather.csv`, `hourly_weather_pearson.csv` | ~3 min |
| 3 | Delay Modelling v2 | none | `models/delay_model.joblib`, `models/model_info.json` | ~8 min |
| 4 | Weather Delay Insights | none (GTFS appendix is off by default) | `stop_infrastructure_priority.csv` | ~1 min |

All four notebooks were rerun from top to bottom on 6 December 2026. Steps 1 and 2 rebuilt the saved data: every overlapping weather value was identical, the same 2,194 weather delays came back, and 99.97% of the 2014–2024 delays matched. Rerunning steps 1 and 2 later will add any newer data published since then, which changes the model results slightly.

**GTFS tables.** The raw GTFS feed (~340 MB) is too large for GitHub. To rebuild `gtfs_stop_service.csv` and `gtfs_route_service.csv`, unzip the feed, set `BUILD_GTFS = True` and `GTFS_DIR` in the appendix of Weather Delay Insights, and run that cell.

---

## Methodology
![Workflow](deliverables/final-report/workflow.png)

### Data preparation
- **Bus delays:** yearly files use different column names; all are mapped to the TTC's 2025 names. From 2025 only code MFWEA (weather) is kept; before 2025, delays are matched to @TTCnotices posts that mention weather on the same route within a time window. Delays against an entire route are dropped.
- **Geocoding:** free-text locations are matched to GTFS stops (intersections, then cleaned names); the rest were looked up with a large language model and each was checked on a map.
- **Rain:** 5-minute gauge readings summed to hourly totals per gauge; missing readings stay missing so a gauge switched off in winter does not look like a dry day.
- **Joining weather to places:** inverse distance weighting (1/d²) over the gauges reporting that hour. The median delay location is 1.6 km from a gauge; 90% are within 2.5 km.
- **No leakage:** every rain window ends the hour before the hour being predicted, snow on the ground is a morning reading, and only yesterday's daily totals are used.

### When model (hourly risk)
- **Rows:** every hour, June 2015 to September 2026 (98,649 hours, 869 with a delay).
- **Split by date:** train to June 2025 (0.7% delay hours), test July 2025 to September 2026 (2.4%).
- **Model:** random forest (200 trees, at least 20 hours per leaf, balanced class weights), compared with logistic regression and histogram gradient boosting. Preprocessing is inside scikit-learn pipelines.
- **13 features**, chosen by cross-validation on the training years only (the first list had 19):

| Group | Features |
|---|---|
| Rain | City-average rain over the past 6, 24 and 72 hours; largest single-gauge reading in the past 3 hours |
| Weather | Temperature, dew point, freezing × rain |
| Snow | Snow on the ground that morning; yesterday's snowfall |
| Freezing rain | Freezing rain, freezing drizzle or ice pellets reported at Pearson in the past 6 hours (`icing_6H`) |
| Time | Hour of the day (sine and cosine) |
| Labels | Flag for 2025 onward (the TTC started coding weather delays in 2025) |

  Weekday, month, season, yesterday's rain and the 1 and 3 hour rain totals were removed because they did not change the cross-validation score; the freezing rain flag was added because it raised it (0.887 to 0.890).
- **Evaluation:** ROC-AUC, PR-AUC, daily alerts caught and real; baselines (never alert, two weather rules); bootstrap confidence intervals; error analysis of missed days and false alarms.
- **Thresholds:** rider 0.5 and TTC staff 0.7, set in advance. As a check, thresholds were chosen on July–December 2025 and scored on January–September 2026: the rider choice (0.55) performed the same as 0.5.
- **Calibration:** a logistic (Platt) fit on July–December 2025 turns the risk into a daily chance of a weather delay (Brier score 0.094 → 0.074 on 2026). It underestimates winter days, so treat it as approximate.

### Where model (location within a storm)
500 m cells (2,558) on each storm day, ranked within the day by past delays nearby, bus stops, local rain compared with the city and gauge distance. Compared with ranking by past delays and by bus stops.

### Stop infrastructure priority
Storm days (distinct days with a weather delay) at each location divided by the bus routes serving it (from GTFS), adjusted toward the city average (0.70 storm days per route) as if each location had three extra average routes, so one bad winter cannot top the list. A location includes every bus stop within 150 m and every bus bay of the same subway station. Checked against a second ranking by storm days per 100 scheduled weekday trips (11 of the top 20 in common).

---

## Using the saved model
```python
import joblib
import numpy as np

bundle = joblib.load("models/delay_model.joblib")
model, features = bundle["model"], bundle["features"]

# x: a DataFrame with one row per hour and the columns in `features`
risk = model.predict_proba(x[features])[:, 1]          # ranking score, 0 to 1
alert_rider = risk >= bundle["thresholds"]["rider"]     # 0.5
alert_staff = risk >= bundle["thresholds"]["ttc_staff"] # 0.7

# approximate chance of a weather delay today, from the day's highest hourly risk
c = bundle["daily_calibration"]
p = np.clip(risk.max(), 1e-4, 1 - 1e-4)
chance_today = 1 / (1 + np.exp(-(c["intercept"] + c["slope"] * np.log(p / (1 - p)))))
```
**Inputs for live use:** rain windows end the hour before; `snow_on_ground` is the morning reading; `era_2025` is 1; `icing_6H` is 1 if freezing rain, freezing drizzle or ice pellets were reported or forecast in the past 6 hours. For a live feed, Open-Meteo weather codes 56–57 (freezing drizzle), 66–67 (freezing rain) and 77/79 (snow grains / ice pellets) can stand in for the ECCC reports. The file was saved with scikit-learn 1.9.0; load it with the same version.

---

## Limitations
- Before 2025, weather delays are matched from TTC posts, so older counts are incomplete, and the share of delay hours rose from 0.7% (training) to 2.4% (test).
- The raw risk score ranks hours well but is not a probability; the calibrated chance is approximate.
- The model is weakest on short summer downpours that citywide rain totals understate.
- Temperature comes from Toronto City, and snow and freezing rain from Pearson, so differences across the city are not captured.
- Results use the weather that actually happened; on forecasts the model will do somewhat worse.
- Location within a storm is only partly predictable, and delay length could not be predicted.
- The stop ranking compares older delays with today's (Nov–Dec 2026) schedule.

---

## Future work
- Refit the calibration on a full winter as more TTC-coded seasons become available.
- Add local, gauge-level rain intensity for summer storms, and road condition and snow-clearing data.
- Test the model on historical forecasts instead of observed weather.
- Site checks of the top stop locations (grade, drainage, plowing).
- Use all 53 rain gauges now that the City publishes locations for 10 more.
- Extend to streetcars and the subway, and to climate projections.

---

## References
[1] N. Howes, "One year later: How a billion-dollar flood exposed Toronto's climate risk," The Weather Network, Jul. 16, 2025. [Online]. Available: https://www.theweathernetwork.com/en/news/weather/severe/one-year-later-how-a-billion-dollar-flood-exposed-torontos-climate-risk-july-16-2024

[2] I. Callan, "Toronto begins recovery after '100-year storm' leaves behind massive flooding," Global News, Sep. 3, 2026. [Online]. Available: https://globalnews.ca/news/12046334/toronto-storm-recovery/

[3] "What a winter wallop: Storm sets new single-day snowfall record for Toronto," CP24, Jan. 26, 2026. [Online]. Available: https://www.cp24.com/local/toronto/2026/01/26/what-a-winter-wallop-storm-sets-new-single-day-snowfall-record-for-toronto/

[4] Toronto Transit Commission, "Extreme precipitation planning," background report to the TTC Board, 2025. [Online]. Available: https://www.toronto.ca/legdocs/mmis/2025/ttc/bgrd/backgroundfile-254729.pdf

[5] D. Shepard, "A two-dimensional interpolation function for irregularly-spaced data," in Proc. 1968 ACM National Conference, 1968, pp. 517-524.

[6] L. Breiman, "Random forests," Machine Learning, vol. 45, no. 1, pp. 5-32, 2001.

[7] F. Pedregosa et al., "Scikit-learn: Machine learning in Python," Journal of Machine Learning Research, vol. 12, pp. 2825-2830, 2011.

The full reference list is in the final report.
