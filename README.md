# Weather-Related Public Transit Delay Predictor

Predicting when weather will delay TTC buses, and which stops need infrastructure fixes first.
**Team Loon**, CME538 (University of Toronto): Dana Bou Saab, Connie Zhang, Michelle DeLoyde, Nikita Chiduku.

The final report and presentation are in [`deliverables/final-report/`](deliverables/final-report/).

---

## Contents
1. [Motivation and engineering problem](#1-motivation-and-engineering-problem)
2. [Objectives](#2-objectives)
3. [Key results](#3-key-results)
4. [Data sources](#4-data-sources)
5. [Requirements](#5-requirements)
6. [Installation and setup](#6-installation-and-setup)
7. [How to run the project](#7-how-to-run-the-project)
8. [How to reproduce the results](#8-how-to-reproduce-the-results)
9. [Expected outputs](#9-expected-outputs)
10. [Dashboard (interactive tool)](#10-dashboard-interactive-tool)
11. [Project structure](#11-project-structure)
12. [Methodology](#12-methodology)
13. [Using the saved model](#13-using-the-saved-model)
14. [Limitations](#14-limitations)
15. [Team member contributions](#15-team-member-contributions)
16. [References](#16-references)

---

## 1. Motivation and engineering problem
Extreme precipitation is becoming more common in Toronto. The city has been hit by several 100-year storms and blizzards, causing floods and billions of dollars of infrastructure damage [1]. On 2 September 2026 a 100-year storm brought 100 to 150 mm of rain [2], and on 25 January 2026 Toronto had its snowiest day on record [3].

More than 1.7 million people ride the TTC every day, and many have no other way to travel. Snow, ice and flooding slow buses, force diversions and close roads, but today **nobody can tell riders or the TTC in advance whether the weather will actually disrupt bus service**. The TTC's own extreme precipitation planning [4] reacts to storms rather than forecasting their effect on service, and it does not say which stops keep failing.

**Engineering problem:** use past delays, rain gauge and weather records to (a) forecast the risk of weather-related bus delays early enough to act on, and (b) find the locations whose road grade, drainage or snow clearing should be checked first.

**Research question:** *Given the weather of the past hours and days, will a weather-related TTC bus delay start in the coming hour? And which stops fail most often in storms?*

---

## 2. Objectives
1. **Build a labelled dataset** of weather-related TTC bus delays from 2015 to 2026, each placed on the map.
2. **Predict, hour by hour,** the risk that a weather-related bus delay will start anywhere in Toronto (the **"when" model**), and test it honestly on months it never saw.
3. **Test whether the location** of delays within a storm can be predicted (the **"where" model**).
4. **Rank the stops** that fail most often in storms compared with how much service they carry, for infrastructure planning.
5. **Deliver it to users** through a dashboard with live forecasts and text alerts:
   - **Riders** see a Low / Medium / High risk level and are alerted on Medium and High days (threshold 0.5).
   - **TTC operations staff** are alerted on High days only (threshold 0.7, fewer false alarms) to stage crews and spare buses.
   - **TTC and City planners** use the stop ranking to decide where to check road grade, drainage and snow clearing first.

---

## 3. Key results
All results are on **July 2025 to September 2026**, a period the model never saw in training. 95% confidence intervals come from resampling the test days 1,000 times.

| Result | Value | 95% CI |
|---|---|---|
| Hourly ROC-AUC (random forest, 13 features) | **0.956** | 0.941 to 0.967 |
| Daily ROC-AUC | **0.965** | 0.949 to 0.980 |
| Hourly PR-AUC (no-skill value 0.024) | 0.417 | 0.293 to 0.537 |
| Same model with no weather inputs (season and time only) | 0.731 | |

**Daily alerts** (431 test days, 58 with a weather delay):

| Alert | Delay days caught (recall) | Alerts that were real (precision) | False alarm days |
|---|---|---|---|
| Always "no delay" (86.5% "accurate") | 0% | – | 0 |
| Rule: freezing with any precipitation | 60% | 55% | 29 |
| Rule: 1+ cm snow or 10+ mm rain | 53% | 46% | 36 |
| **Model, rider threshold (0.5)** | **91%** | **60%** | 36 |
| **Model, TTC staff threshold (0.7)** | **72%** | **70%** | 18 |

**Risk levels** (a day's level comes from its highest hourly risk):

| Level | Risk score | Test days | Share of those days with a weather delay | Share of all delay days |
|---|---|---|---|---|
| Low | below 0.5 | 342 | 1% | 9% |
| Medium | 0.5 to 0.7 | 29 | 38% | 19% |
| High | 0.7 or more | 60 | 70% | 72% |

**What we learned**
- **Snow on the ground is the main trigger.** It is the model's strongest input. Every day with 5+ cm of snow had weather delays, and dry days with old snow cover still had delays about a quarter of the time.
- **Delays cluster before the morning rush.** 87% of weather delays (2025 onward) were December to March, and 30% started between 6 and 10 am. On 15 January 2026 the risk was about 0.8 from midnight, five hours before the first wave of delays.
- **The model misses short summer downpours.** All five missed delay days were warm, rainy days. Most false alarms were cold days with old snow on the ground.
- **Location is only partly predictable.** Ranking 500 m cells within a storm day scores ROC-AUC 0.84, only slightly better than ranking by past delays (0.79), so the "where" model was dropped in favour of the stop ranking.
- **A few places fail again and again.** Ranked by storm days per bus route, the top five locations for infrastructure fixes are:
  1. Haldon Ave, East York Acres (routes 64, 87)
  2. Southwood Dr at Glen Ames (64)
  3. Runnymede Rd at Morningside Ave (71, 77)
  4. Old Dundas St at Lundy Ave (55, 79)
  5. Dufferin St at Holmesdale Rd (29, 929)

  All 20 of the worst locations in 2015–2024 had weather delays again in 2025–2026. The 64 Main and 29/929 Dufferin corridors each have six locations in the top 50.

---

## 4. Data sources
All sources are free and public. The notebooks download them automatically; the processed results are already saved in `data/`.

| Dataset | Source | Use | Period |
|---|---|---|---|
| TTC Bus Delay Data | [Toronto Open Data](https://open.toronto.ca/dataset/ttc-bus-delay-data/) | Weather-related delays (code MFWEA from 2025); all delays for route shares | 2014–2026 |
| Rain Gauge Locations and Precipitation | [Toronto Open Data](https://open.toronto.ca/dataset/rain-gauge-locations-and-precipitation/) | Hourly rain at the 43 located gauges (5-minute readings) | 2015–2026 |
| ECCC hourly climate, Toronto City (6158355) | [ECCC climate-hourly API](https://api.weather.gc.ca/collections/climate-hourly) | Temperature, dew point | 2015–2026 |
| ECCC daily climate, Toronto Pearson (6158731) | [ECCC climate-daily API](https://api.weather.gc.ca/collections/climate-daily) | Snow on ground, snowfall, rain | 2015–2026 |
| ECCC hourly present weather, Toronto Pearson (6158731) | [ECCC climate-hourly API](https://api.weather.gc.ca/collections/climate-hourly) | Freezing rain, freezing drizzle, ice pellets | 2015–2026 |
| TTC GTFS routes and schedules | [Toronto Open Data](https://open.toronto.ca/dataset/merged-gtfs-ttc-routes-and-schedules/) | Stop locations, bus routes and trips at each stop (Nov–Dec 2026 schedule) | 2026 |
| @TTCnotices service alerts | [X](https://x.com/TTCnotices) | Labelling weather delays before 2025 | 2015–2024 |
| Open-Meteo forecast and historical forecast APIs | [Open-Meteo](https://open-meteo.com/) | Live and past forecast weather for the dashboard | Real time |
| TTC GTFS Realtime | [Toronto Open Data](https://open.toronto.ca/dataset/ttc-gtfs-realtime-gtfs-rt/) | Live service alerts and bus delays for the dashboard | Real time |

---

## 5. Requirements
- **Python 3.11 or newer** (Anaconda works).
- **Notebooks:** the packages in [`notebooks/requirements.txt`](notebooks/requirements.txt): pandas, geopandas, numpy, scikit-learn, scipy, matplotlib, seaborn, requests, shapely, folium, branca, ipywidgets, nltk, openpyxl, gtfs-realtime-bindings, protobuf.
- **Dashboard:** the packages in [`dashboard/requirements.txt`](dashboard/requirements.txt): streamlit (1.40+), altair, pydeck, pandas, numpy, requests, joblib, openpyxl, protobuf, gtfs-realtime-bindings, and **scikit-learn 1.9.0**.
- **scikit-learn version:** the saved model was made with scikit-learn **1.9.0** and must be loaded with the same version (see `models/model_info.json`).
- **Internet access** to download the raw data (notebooks 1 and 2) and for the dashboard's live feeds. Notebooks 3 and 4 run offline from the saved files.
- **Optional:** a [Twilio](https://www.twilio.com) account, only if you want the dashboard to send real text alerts (see [section 10](#10-dashboard-interactive-tool)).

---

## 6. Installation and setup
```bash
# 1. Get the code
git clone https://github.com/connieyqzhang/CME538-F26-Team05-TeamLoon.git
cd CME538-F26-Team05-TeamLoon

# 2. Create an environment (either option)
conda create -n teamloon python=3.11 -y && conda activate teamloon
#   or:  python -m venv .venv  then  .venv\Scripts\activate (Windows)  or  source .venv/bin/activate (macOS/Linux)

# 3. Install the packages
pip install -r notebooks/requirements.txt
pip install -r dashboard/requirements.txt      # also pins scikit-learn 1.9.0 for the saved model
```
No API keys are needed. Open the notebooks from the repository root or from `notebooks/`; each one finds the `data/` folder either way.

---

## 7. How to run the project
Run the four notebooks in this order. Each one saves files to `data/` (or `models/`) that the next one reads. **The processed files are already in the repository, so you can start at step 3** without repeating any downloads.

| Step | Notebook | What it does | Downloads | Writes | Time |
|---|---|---|---|---|---|
| 1 | `TTC Bus Delay Creation` | Cleans every bus delay file, places each delay on the map, labels weather delays | Bus delay files, GTFS (Toronto Open Data) | `weather_bus_delays_gdf.geojson`, `eda_delays_geo.csv.gz` | ~5 min |
| 2 | `WeatherData` | Hourly rain per gauge, temperature, snow, freezing rain | Rain gauges, ECCC hourly, daily and present weather | `hourly_rainfall_by_gauge.csv`, `gauges.geojson`, `hourly_weather.csv`, `daily_weather.csv`, `hourly_weather_pearson.csv` | ~3 min |
| 3 | `Delay Modelling` | Features, "when" and "where" models, baselines, confidence intervals, thresholds, risk levels; saves the model | none | `models/delay_model.joblib`, `models/model_info.json`, report figures | ~8 min |
| 4 | `Weather Delay Insights` | When and what kind of delays happen; ranks stops for infrastructure fixes | none (GTFS appendix is off by default) | `stop_infrastructure_priority.csv`, report figures | ~1 min |

Then start the dashboard (details in [section 10](#10-dashboard-interactive-tool)):
```bash
python -m streamlit run dashboard/app.py
```

---

## 8. How to reproduce the results
1. Follow [section 6](#6-installation-and-setup).
2. Open `notebooks/Delay Modelling.ipynb` and choose **Run All**. It reads only the saved files in `data/`, so the results are fixed.
3. Check the printed results against [section 3](#3-key-results): test ROC-AUC **0.956** by hour and **0.965** by day, PR-AUC **0.417**, and 53 of 58 delay days caught at the rider threshold. Random seeds are fixed (`random_state` for the models, seeded generators for the bootstrap), so the numbers repeat exactly.
4. Run `notebooks/Weather Delay Insights.ipynb` to reproduce the stop ranking (677 locations, Haldon Ave first) and the exploratory figures.
5. To rebuild the data from scratch, run notebooks 1 and 2 first. All four notebooks were rerun from top to bottom on 6 December 2026: every overlapping weather value was identical, the same 2,194 weather delays came back, and 99.97% of the 2014–2024 delays matched. **Rerunning steps 1 and 2 later adds any newer data the City or ECCC has published since then, which changes the model results slightly.**

**GTFS tables.** The raw GTFS feed (~340 MB) is too large for GitHub. To rebuild `gtfs_stop_service.csv` and `gtfs_route_service.csv`, download and unzip the feed, set `BUILD_GTFS = True` and `GTFS_DIR` in the appendix of Weather Delay Insights, and run that cell.

---

## 9. Expected outputs
| Output | Where | What it is |
|---|---|---|
| Labelled weather delays | `data/weather_bus_delays_gdf.geojson` | 2,194 weather-related bus delays with coordinates, 2015–2026 (2,106 with an exact location are used by the model) |
| Weather inputs | `data/hourly_rainfall_by_gauge.csv` and the other weather files | Hourly rain at 43 gauges, temperature, snow and freezing rain, 2015–2026 |
| Trained model | `models/delay_model.joblib`, `models/model_info.json` | Random forest, its 13 inputs in order, the rider and staff thresholds, risk levels and test results |
| Printed results | Delay Modelling notebook | Model comparison, test scores, baselines, confidence intervals, missed days and false alarms (as in section 3) |
| Stop ranking | `data/stop_infrastructure_priority.csv` | 677 weather-delay locations ranked by adjusted storm days per bus route |
| Figures | `deliverables/final-report/figures/` | Feature importance, threshold trade-off, 15 January 2026 example, "where" map, stop ranking, delays by month and weather type |
| Dashboard | `dashboard/` | Live risk forecast, past-day check, hotspot map and text alerts (section 10) |
| Report and slides | `deliverables/final-report/` | `final-report.pdf`, `presentation.pdf` |

---

## 10. Dashboard (interactive tool)
The dashboard is the deployed version of the project: it runs the saved model on live weather forecasts so riders and TTC staff can see the risk before they travel.

### How to open it
The dashboard runs locally (it is not hosted online). From the repository root:
```bash
python -m streamlit run dashboard/app.py
```
Your browser opens **http://localhost:8501**. On Windows you can instead double-click **`dashboard/run_dashboard.bat`**, which finds Python, installs the dashboard packages the first time and starts the app. An internet connection is needed for the live feeds.

### What it shows
- **View switch: Rider or Operator.** Riders are alerted at a risk of 0.5 (Medium and High days); operators at 0.7 (High days only).
- **Today & Forecast tab**
  - Today's risk level (Low, Medium or High) and the live weather-related TTC alerts from the past hour.
  - Hourly charts of rain, temperature and delay risk for today, and the next six days' risk levels; click a day to see its hours.
  - **Where weather delays happen:** a map of the ranked hotspot locations and the top hotspots list. Pick your stop to see its routes, its history of storm days and where it ranks.
- **Historical tab:** pick any past day on the calendar to compare the model's predicted risk with the weather delays that actually happened. Days the City has not published delay data for yet say "Data to be published".
- **Text alerts:** riders and operators can sign up for a text on alert days.

### How it connects to the project workflow
| Dashboard part | Comes from |
|---|---|
| Risk forecast | `models/delay_model.joblib` from **Delay Modelling**. `dashboard/live.py` builds the same 13 inputs from the Open-Meteo forecast (and Open-Meteo's historical forecasts for past days), using the gauge locations in `data/gauges.geojson`, then applies the same thresholds and risk levels. |
| Actual delays (Historical tab) | `data/weather_bus_delays_gdf.geojson` from **TTC Bus Delay Creation**, plus newer months downloaded from Toronto Open Data and cleaned the same way (`dashboard/ttc_realtime.py`). |
| Hotspot map and stop search | `data/stop_infrastructure_priority.csv` and `data/gtfs_stop_service.csv` from **Weather Delay Insights**. |
| Live alerts | TTC GTFS Realtime, keeping only alerts with a weather cause or weather words. |

The model is **not retrained** in the dashboard, so its predictions match the report. Downloaded results are cached in `data/cache/` and `data/live/` so the app reloads quickly and still works if a site is down.

### Optional extras
- **Record the live TTC feed** for comparing past days: `python dashboard/live_logger.py` (or `run_logger.bat`). It saves a reading every 5 minutes to `data/live/`.
- **Send text alerts:** `python dashboard/notify.py` (today) or `python dashboard/notify.py tomorrow` (or `run_notify.bat`; add it to Windows Task Scheduler to run each morning). Real texts need three environment variables from Twilio: `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` and `TWILIO_FROM`. Without them, it only prints the texts it would send.
- **Privacy:** phone numbers are saved only on the computer running the dashboard, in `data/alerts/`, which has its own `.gitignore`, so they are never committed to GitHub.

---

## 11. Project structure
```
README.md
notebooks/
  requirements.txt                 Python packages for the notebooks
  TTC Bus Delay Creation.ipynb     1. Part 1: clean and geocode all 2014-2024 bus delays
                                      Part 2: label and place the weather delays, 2015-2026
  WeatherData.ipynb                2. rain gauges (hourly), ECCC temperature, daily snow, present weather
  Delay Modelling.ipynb            3. features, when and where models, baselines, confidence intervals,
                                      error analysis, thresholds, risk levels; saves the model
  Weather Delay Insights.ipynb     4. exploratory analysis and stop infrastructure priority
data/                              processed data read by the notebooks and the dashboard (table below)
models/
  delay_model.joblib               trained hourly model, its 13 inputs, thresholds and risk levels
  model_info.json                  the same information in readable form
dashboard/
  app.py                           Streamlit dashboard
  live.py                          weather forecast and model risk (Open-Meteo)
  ttc_realtime.py                  live TTC alerts and newer published delay data
  alerts.py, notify.py             text-alert sign-ups and sending
  live_logger.py                   records the live TTC feed every 5 minutes
  style.css                        dashboard styling
  requirements.txt                 Python packages for the dashboard
  run_dashboard.bat, run_logger.bat, run_notify.bat   double-click launchers (Windows)
deliverables/
  deliverable-1/                   proposal and architecture diagram
  deliverable-2/                   progress report, figures, individual contributions
  final-report/                    final-report.pdf, presentation.pdf
    figures/                       workflow diagram, report and slide charts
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
| `hourly_rainfall_by_gauge.csv` | WeatherData | Hourly rain at the 43 gauges the model uses, 2015–2026 (missing kept as missing) |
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

## 12. Methodology
![Workflow](deliverables/final-report/figures/workflow.png)

### Data preparation
- **Bus delays:** yearly files use different column names; all are mapped to the TTC's 2025 names. From 2025 only code MFWEA (weather) is kept; before 2025, delays are matched to @TTCnotices posts that mention weather on the same route within a time window. Delays against an entire route are dropped.
- **Geocoding:** free-text locations are matched to GTFS stops (intersections, then cleaned names); the rest were looked up with a large language model and each was checked on a map.
- **Rain:** 5-minute gauge readings are summed to hourly totals per gauge. Missing readings stay missing, so a gauge switched off in winter does not look like a dry day.
- **Joining weather to places:** inverse distance weighting (1/d²) over the gauges reporting that hour. The median delay location is 1.6 km from a gauge; 90% are within 2.5 km.
- **No leakage:** every rain window ends the hour before the hour being predicted, snow on the ground is a morning reading, and only yesterday's daily totals are used.

### "When" model (hourly risk)
- **Rows:** every hour, June 2015 to September 2026 (98,649 hours, 869 with a delay).
- **Split by date:** train to June 2025 (0.7% delay hours), test July 2025 to September 2026 (2.4%). Hours in the same storm are nearly identical, so a random split would let the model recognize storms it had already seen.
- **Model:** random forest (200 trees, at least 20 hours per leaf, balanced class weights), chosen over logistic regression and histogram gradient boosting by five-fold time-series cross-validation on the training years (0.890 against 0.847 and 0.850). A small grid search confirmed these settings. Preprocessing is inside scikit-learn pipelines.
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
- **Evaluation:** ROC-AUC and PR-AUC (accuracy is not used, because always predicting "no delay" is 97.6% accurate by the hour); daily recall and precision of alerts; baselines (never alert, two weather rules); bootstrap confidence intervals; error analysis of missed days and false alarms.
- **Thresholds:** rider 0.5 and TTC staff 0.7, set in advance. As a check, thresholds were chosen on July–December 2025 and scored on January–September 2026: the rider choice (0.55) performed the same as 0.5.
- **Risk levels instead of a percentage:** the risk score ranks hours and days well, but class weights and the 2025 label change mean it is not a percentage chance of a delay. Results are therefore shown as Low (below 0.5), Medium (0.5 to 0.7) and High (0.7 or more).

### "Where" model (location within a storm)
500 m cells (2,558) on each storm day, ranked within the day by past delays nearby, bus stops, local rain compared with the city and gauge distance. Compared with simply ranking by past delays and by bus stops; the small gain (0.84 against 0.79) did not justify the model, so the stop ranking below is used instead.

### Stop infrastructure priority
Storm days (distinct days with a weather delay) at each location divided by the bus routes serving it (from GTFS), adjusted toward the city average (0.70 storm days per route) as if each location had three extra average routes, so one bad winter cannot top the list. A location includes every bus stop within 150 m and every bus bay of the same subway station. Checked against a second ranking by storm days per 100 scheduled weekday trips (11 of the top 20 in common).

---

## 13. Using the saved model
```python
import joblib

bundle = joblib.load("models/delay_model.joblib")
model, features = bundle["model"], bundle["features"]

# x: a DataFrame with one row per hour and the columns in `features`
risk = model.predict_proba(x[features])[:, 1]          # ranking score, 0 to 1
alert_rider = risk >= bundle["thresholds"]["rider"]     # 0.5
alert_staff = risk >= bundle["thresholds"]["ttc_staff"] # 0.7

# risk level for the day, from the day's highest hourly risk
day_risk = risk.max()
level = "High" if day_risk >= 0.7 else "Medium" if day_risk >= 0.5 else "Low"
```
**Inputs for live use:** rain windows end the hour before; `snow_on_ground` is the morning reading; `era_2025` is 1; `icing_6H` is 1 if freezing rain, freezing drizzle or ice pellets were reported or forecast in the past 6 hours. For a live feed, Open-Meteo weather codes 56–57 (freezing drizzle), 66–67 (freezing rain) and 77/79 (snow grains / ice pellets) can stand in for the ECCC reports. `dashboard/live.py` is a working example. Load the file with scikit-learn 1.9.0.

---

## 14. Limitations
- Before 2025, weather delays are matched from TTC posts, so older counts are incomplete, and the share of delay hours rose from 0.7% (training) to 2.4% (test).
- The risk score ranks hours well but is not a probability, which is why it is shown as a risk level.
- The model is weakest on short summer downpours that citywide rain totals understate.
- Temperature comes from Toronto City, and snow and freezing rain from Pearson, so differences across the city are not captured.
- Results use the weather that actually happened; on forecasts, as in the dashboard, the model will do somewhat worse.
- Location within a storm is only partly predictable, and delay length could not be predicted.
- The stop ranking compares older delays with today's (Nov–Dec 2026) schedule.

---

## 15. Team member contributions
The team coordinated through Discord and iMessage, and all members reviewed the final report, presentation and code. Contributions to Deliverable 2 are listed in [`deliverables/deliverable-2/individual-contributions.md`](deliverables/deliverable-2/individual-contributions.md).

| Member | Main contributions |
|---|---|
| **Dana Bou Saab** | Project coordination and documentation. Rain gauge data for 2015–2020 and the 3-season / 4-season gauge classification. Thiessen polygon and IDW rainfall maps. Exploratory analysis of precipitation. Writing of the progress and final reports. |
| **Connie Zhang** | GitHub management and integration of the team's work. Rain gauge data for 2021–2026 and the precipitation dataframes. Thiessen polygon maps. Modelling experiments and the Streamlit dashboard (live forecasts, historical comparison, hotspot map, text alerts). |
| **Michelle DeLoyde** | TTC delay data before 2025: cleaning, reconciling column names across years, and geocoding. Final notebooks for weather data, modelling and insights; the saved model, report figures and data updates. |
| **Nikita Chiduku** | TTC delay data from 2025–2026: cleaning, the MFWEA weather code and geocoding of delay locations. Delay frequency analysis and heatmaps. Joining the delay data with precipitation data for modelling. |

---

## 16. References
[1] N. Howes, "One year later: How a billion-dollar flood exposed Toronto's climate risk," The Weather Network, Jul. 16, 2025. [Online]. Available: https://www.theweathernetwork.com/en/news/weather/severe/one-year-later-how-a-billion-dollar-flood-exposed-torontos-climate-risk-july-16-2024

[2] I. Callan, "Toronto begins recovery after '100-year storm' leaves behind massive flooding," Global News, Sep. 3, 2026. [Online]. Available: https://globalnews.ca/news/12046334/toronto-storm-recovery/

[3] "What a winter wallop: Storm sets new single-day snowfall record for Toronto," CP24, Jan. 26, 2026. [Online]. Available: https://www.cp24.com/local/toronto/2026/01/26/what-a-winter-wallop-storm-sets-new-single-day-snowfall-record-for-toronto/

[4] Toronto Transit Commission, "Extreme precipitation planning," background report to the TTC Board, 2025. [Online]. Available: https://www.toronto.ca/legdocs/mmis/2025/ttc/bgrd/backgroundfile-254729.pdf

The full reference list is in the final report.
