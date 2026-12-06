# Weather-Related Public Transit Delay Predictor

Predicting weather-related TTC bus delays and the stops that need infrastructure fixes - Team Loon


<div align="center">
<a href="https://connieyqzhang.github.io/CME538-F26-Team05-TeamLoon/">
  <img src="deliverables/deliverable-2/figures/thessian_delay_plot.png" alt="Interactive map preview" width="30%">
</a>
  
  *Click the image to explore an interactive precipitation map for September 25, 2025*
</div>

---

## Overview
Extreme precipitation events have become more common in the City of Toronto over the past several years. In recent times, the city has been hit with several 100-year storms and numerous blizzards leading to multiple floods, and billions of dollars in infrastructure damage [1].

Using historical TTC delay records, GTFS transit data, rain gauge measurements, and weather forecasts, this project aims to identify vulnerable transit infrastructure, quantify the relationship between precipitation and service disruptions, and develop predictive tools that can help TTC users and planners  prepare for future weather related delays.

---
## Research Question
Given the weather of the past hours and days, will a weather-related TTC bus delay start in the coming hour? And which bus stops fail most often in storms, compared with how many routes they serve?

- **Target:** a weather-related bus delay starting anywhere in the city in a given hour (yes / no). The model output is a risk score from 0 to 1.
- **Users:** TTC riders (plan trips), TTC operations staff (stage crews and spare buses), and TTC / City infrastructure planners (which stops to fix first).

---

## Dataset(s)

| Dataset | Source | Use | Time Period | Link |
| --- | --- | --- | --- | --- |
| TTC Bus Delay Data | Open Data Toronto | Weather-related delays (target), 2,106 delays | 2014-2026 | https://open.toronto.ca/dataset/ttc-bus-delay-data/ |
| Toronto Rain Gauge Data | Open Data Toronto | Hourly rain at 43 located gauges | 2015-2026 | https://open.toronto.ca/dataset/rain-gauge-locations-and-precipitation/ |
| ECCC hourly climate (Toronto City) | Environment and Climate Change Canada | Temperature and dew point | 2015-2026 | https://api.weather.gc.ca/collections/climate-hourly |
| ECCC daily climate (Toronto Pearson) | Environment and Climate Change Canada | Snow on ground, daily snow and rain | 2015-2026 | https://api.weather.gc.ca/collections/climate-daily |
| TTC GTFS Routes and Schedules | Open Data Toronto | Bus routes and scheduled trips at each stop | Nov-Dec 2026 | https://open.toronto.ca/dataset/merged-gtfs-ttc-routes-and-schedules/ |
| @TTCnotices posts | X | Labelling weather delays before 2025 | 2015-2024 | https://x.com/TTCnotices |
| Open-Meteo API | Open-Meteo | Live weather and forecasts for the API | Real-time | https://open-meteo.com/ |
| TTC GTFS Realtime | Open Data Toronto | Live service disruptions on the dashboard | Real-time | https://open.toronto.ca/dataset/ttc-gtfs-realtime-gtfs-rt/ |

---

## Results

- **When:** a random forest predicts the hours when weather delays start with a test ROC-AUC of **0.954** on July 2025 - September 2026, data it never saw in training. Without weather inputs it falls to 0.731.
- **Better than simple rules:** as a daily alert it catches **88%** of delay days (rider threshold 0.5), against 60% for "freezing with precipitation". The TTC staff threshold (0.7) halves the false alarms.
- **Snow on the ground** is the strongest driver. Every day with 5+ cm of snow had weather delays; 87% of delays are December to March and 30% start 6-9 am.
- **Where:** location within a storm is only partly predictable (ROC-AUC 0.84, close to ranking by past delays).
- **Stops to fix first** (storm days per GTFS route): Haldon Ave / East York Acres, Southwood Dr at Glen Ames, Runnymede Rd at Morningside Ave, Old Dundas St at Lundy Ave, Dufferin St at Holmesdale Rd. The 64 Main and 29 Dufferin corridors each have 6 of the top 50.

The full write-up is in `deliverables/final-report/`.

---

## Methodology

1. **Data collection:** TTC delays, rain gauges, ECCC weather and snow, GTFS schedule.
2. **Preparation:** standardize column names across years; keep code MFWEA (2025-2026) and tweet-matched weather delays (2015-2024); geocode free-text locations to GTFS stops; sum 5-minute rain to hourly per gauge.
3. **Integration:** inverse distance weighting (1/d²) for rain at each location; every input uses only data from before the hour it predicts.
4. **When model:** every hour is a row; logistic regression, random forest and gradient boosting with balanced class weights; train to June 2025, test July 2025 onward.
5. **Where model and stop priority:** 500 m cells ranked within each storm day; stops ranked by storm days per GTFS bus route.
6. **Evaluation:** ROC-AUC, PR-AUC, daily alerts caught and real, compared with baselines (always "no delay", weather rules).
7. **Deployment:** API that applies the model to live Open-Meteo forecasts, and a dashboard with rider and TTC staff views.

---

## Repository Structure

```
data/                       processed data read by the notebooks
  gtfs_stop_service.csv     bus routes and trips per stop (built from the full GTFS feed)
  gtfs_route_service.csv    weekday trips and bus-km per route
  stop_infrastructure_priority.csv   stop ranking output
deliverables/               proposal, progress report, final report and presentation
notebooks/
  TTC Bus Delay Creation.ipynb   Part 1: clean and geocode all 2014-2024 delays; Part 2: weather delays 2015-2026
  WeatherData.ipynb              hourly rain per gauge, hourly temperature and daily snow
  rain gauges/                   interactive precipitation map
  Delay Modelling v2.ipynb       features, when/where models, baselines
  Weather Delay Insights.ipynb   exploratory analysis and stop infrastructure priority
  Bus Delay/                     early EDA of all pre-2025 delays
index.html                  interactive precipitation map (GitHub Pages)
```

---

## Running the Project

```bash
pip install -r notebooks/requirements.txt
```

Run the notebooks from the repository root (or from `notebooks/`) in this order: TTC Bus Delay Creation, WeatherData, Delay Modelling v2, Weather Delay Insights. The processed files in `data/` let the last two run without repeating the downloads.

---

## Limitations

- Before 2025 weather delays are matched from TTC posts, so older counts are incomplete.
- The risk score ranks hours well but is not a calibrated probability.
- Temperature and snow come from single stations; freezing rain and road conditions are not included.
- Delay length could not be predicted.

---

## Future Work

- Recalibrate the risk score as more TTC-coded seasons become available.
- Add freezing rain, road condition and snow-clearing data.
- Site checks of the top stop locations.
- Extend to streetcars and the subway, and to climate projections.

---

## References

[1] N. Howes, “One year later: How a billion-dollar flood exposed Toronto’s climate risk,” The Weather Network, Jul. 16, 2025. [Online]. Available: [https://www.theweathernetwork.com/en/news/weather/severe/one-year-later-how-a-billion-dollar-flood-exposed-torontos-climate-risk-july-16-2024](https://www.theweathernetwork.com/en/news/weather/severe/one-year-later-how-a-billion-dollar-flood-exposed-torontos-climate-risk-july-16-2024). [Accessed: Oct. 14, 2026].

