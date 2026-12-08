"""
TTC Weather Delay Risk dashboard.

Run from the repo root:   python -m streamlit run dashboard/app.py
(or double-click dashboard/run_dashboard.bat)
"""
import calendar
import datetime as dt
import time
from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

import alerts as sms           # text-alert sign-ups (not the live TTC alerts below)
import live
import ttc_realtime as rt

st.set_page_config(page_title="TTC Weather Delay Risk", page_icon="🚌", layout="wide",
                   initial_sidebar_state="collapsed")
st.markdown(f"<style>{(Path(__file__).parent / 'style.css').read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)

LEVEL_COLOURS = {"Low": "#15803d", "Medium": "#b45309", "High": "#b91c1c"}
LEVEL_TINTS = {"Low": "#dcfce7", "Medium": "#fef3c7", "High": "#fee2e2"}
VIEWS = {"Rider": "rider", "Operator": "operator"}
MESSAGES = {
    "rider": {
        "High": "Weather delays are likely. Leave extra time and check TTC service alerts before you go.",
        "Medium": "Weather delays are possible. Leave a little extra time and check TTC service alerts.",
        "Low": "Weather delays are unlikely. Travel as usual.",
    },
    "operator": {
        "High": "High risk of weather delays. Stage crews and spare buses, and plan diversions at hotspot stops.",
        "Medium": "Elevated risk, below the staff alert. Keep crews on standby and watch the hotspot stops.",
        "Low": "Normal operations expected.",
    },
}
FONT = "Inter, Segoe UI, sans-serif"


# ================================================================ data (cached)
# Results are kept in memory (st.cache_data) and on disk (data/cache/), so a restart or a new visitor doesn't
# download them again. Finished months never change and are kept for good; the forecast is kept 30 minutes.
CACHE_DIR = live.ROOT / "data" / "cache"


def _disk(name):
    """Cache file for this model version (a retrained model gets fresh files)."""
    tag = int((live.ROOT / "models" / "delay_model.joblib").stat().st_mtime)
    d = CACHE_DIR / f"model_{tag}"
    d.mkdir(parents=True, exist_ok=True)
    return d / name


def _read(path):
    return pd.read_csv(path, index_col=0, parse_dates=[0])


@st.cache_resource
def get_model():
    return live.load_bundle(), live.load_gauges()


@st.cache_data(ttl=1800, show_spinner="Reading the weather for this month...")
def month_risk(year, month, today_key):
    """Hourly risk for every available day of a month. Months that are over are saved to disk for good."""
    bundle, gauges = get_model()
    today = pd.Timestamp(today_key)
    first = max(pd.Timestamp(year, month, 1), live.FIRST_DAY)
    last = min(pd.Timestamp(year, month, calendar.monthrange(year, month)[1]),
               today + pd.Timedelta(days=live.MAX_AHEAD_DAYS))
    finished = last < today - pd.Timedelta(days=3)          # archived weather for these days won't change
    path = _disk(f"risk_{year}-{month:02d}.csv")
    if finished and path.exists():
        return _read(path)
    out = live.predict_days(bundle, gauges, first, last)
    if finished:
        out.to_csv(path)
    return out


@st.cache_data(ttl=1800, show_spinner="Getting the weather forecast...")
def outlook_risk(today_key, days_ahead=6):
    """Hourly risk for today and the next `days_ahead` days (saved to disk for 30 minutes)."""
    path = _disk(f"outlook_{today_key}.csv")
    if path.exists() and time.time() - path.stat().st_mtime < 1800:
        return _read(path)
    bundle, gauges = get_model()
    t = pd.Timestamp(today_key)
    out = live.predict_days(bundle, gauges, t, t + pd.Timedelta(days=days_ahead))
    out.to_csv(path)
    return out


@st.cache_data(ttl=12 * 3600, show_spinner="Loading recorded TTC weather delays...")
def recorded_delays():
    return rt.recorded_weather_delays(include_open_data=True)


@st.cache_data
def repo_delays():
    """Project weather delays with locations (for the map and stop history)."""
    return rt.repo_weather_delays().dropna(subset=["stop_lat", "stop_lon"])


@st.cache_data(ttl=90, show_spinner=False)
def realtime_now():
    """Live TTC feeds; every call is also written to data/live so today's curve builds up.
    The (large) trip feed is only read when a weather alert is active, and only for the routes it names."""
    alerts = rt.bus_alerts()
    routes = rt.weather_routes(alerts)
    if routes:
        trips, feed_time = rt.trip_delays(routes=routes)
    else:
        trips = pd.DataFrame(columns=["trip_id", "route_id", "vehicle", "stop_id", "stop_sequence", "time", "delay_min"])
        feed_time = pd.Timestamp.now(tz="America/Toronto").tz_localize(None).floor("s")
    snap = rt.weather_snapshot(trips, alerts, feed_time)
    rt.log_snapshot(snap, alerts)
    return trips, alerts, snap


@st.cache_data
def stop_table():
    stops = pd.read_csv(live.ROOT / "data" / "gtfs_stop_service.csv")
    stops = stops[stops["bus_routes"].fillna(0) > 0].copy()
    stops["label"] = stops["stop_name"] + "  ·  #" + stops["stop_code"].astype(str)
    return stops.sort_values("stop_name").reset_index(drop=True)


@st.cache_data
def stop_history():
    """Weather delays recorded within 300 m of every stop (project data, which has locations)."""
    from sklearn.neighbors import BallTree
    rec = repo_delays()
    stops = stop_table()
    tree = BallTree(np.radians(rec[["stop_lat", "stop_lon"]].to_numpy()), metric="haversine")
    idx = tree.query_radius(np.radians(stops[["stop_lat", "stop_lon"]].to_numpy()), r=0.3 / 6371.0)
    days = rec["start"].dt.normalize().to_numpy()
    storm_days = np.array([len(np.unique(days[i])) for i in idx])
    out = stops[["stop_id"]].copy()
    out["storm_days"] = storm_days
    out["delays"] = [len(i) for i in idx]
    out["pct_rank"] = out["storm_days"].rank(pct=True, method="max")
    return out.set_index("stop_id")


@st.cache_data
def hotspots(n=25):
    return pd.read_csv(live.ROOT / "data" / "stop_infrastructure_priority.csv").sort_values("rank").head(n)


# ================================================================ helpers
def pill(text, cls):
    return f"<span class='pill {cls}'>{text}</span>"


def card(title, body):
    return f"<div class='card'><h4>{title}</h4>{body}</div>"


def stat(k, v):
    return f"<div class='stat'><div class='k'>{k}</div><div class='v'>{v}</div></div>"


def fmt(v, unit="", nd=0):
    return "–" if v is None or (isinstance(v, float) and np.isnan(v)) else f"{v:.{nd}f}{unit}"


def chart_config(c):
    return (c.configure(font=FONT, padding={"left": 4, "right": 12, "top": 22, "bottom": 6}, autosize={"type": "fit-x", "contains": "padding"})
            .configure_view(stroke=None)
            .configure_axis(labelColor="#64748b", titleColor="#64748b", gridColor="#eef2f7", domainColor="#e2e8f0",
                            tickColor="#e2e8f0", labelFontSize=11, titleFontSize=11, titleFontWeight=600)
            .configure_legend(labelColor="#334155", titleColor="#64748b", orient="top", labelFontSize=11)
            .configure_axisY(minExtent=46)          # same left margin on every panel, so stacked charts line up
            .configure_title(font=FONT, fontSize=13, fontWeight=700, color="#0f172a", anchor="start", dx=0, offset=12))


_chart_boxes = [0]


def show_charts(where, charts):
    """Each panel as its own full-width chart, inside its own padded card.
    The padding sits on the card (a container around the chart), so Streamlit sizes the chart to the space
    inside the padding and nothing is cut off at the edges."""
    for c in charts:
        if c is None:
            continue
        _chart_boxes[0] += 1
        try:
            box = where.container(key=f"chartbox_{_chart_boxes[0]}")
        except TypeError:                     # Streamlit older than 1.39: no keyed containers
            box = where.container()
        box.altair_chart(chart_config(c), use_container_width=True)


def set_day(d):
    st.session_state["day"] = d


def columns(spec, **kw):
    """st.columns, without newer options on older Streamlit versions."""
    try:
        return st.columns(spec, **kw)
    except TypeError:
        return st.columns(spec)


def keyed(key):
    """Container with a CSS class (st-key-<key>) on Streamlit 1.39+, plain container before that."""
    try:
        return st.container(key=key)
    except TypeError:
        return st.container()




def risk_chart(hours, day, alert_at, view_label, show_now, title):
    """Hourly predicted risk with the Low / Medium / High bands, the alert line and (today) a 'now' marker."""
    x_dom = [day.isoformat(), (day + pd.Timedelta(days=1)).isoformat()]
    x = alt.X("time:T", title=None, scale=alt.Scale(domain=x_dom), axis=alt.Axis(format="%H:%M", tickCount=12, labelFlush=True))   # first/last label kept inside
    plot = hours.reset_index(names="time")
    plot["temp_c"] = plot["TEMP"].round(1)
    plot["rain_mm"] = plot["rain_this_hour"].round(2)
    bands = pd.DataFrame({"from": [0, LOW, HIGH], "to": [LOW, HIGH, 1], "Level": ["Low", "Medium", "High"]})
    colour = alt.Scale(domain=list(LEVEL_COLOURS), range=list(LEVEL_COLOURS.values()))
    band_layer = alt.Chart(bands).mark_rect(opacity=0.07).encode(
        y=alt.Y("from:Q", title="Predicted risk", scale=alt.Scale(domain=[0, 1])), y2="to:Q",
        color=alt.Color("Level:N", scale=colour, legend=alt.Legend(title=None, symbolType="square")))
    area = alt.Chart(plot).mark_area(
        line={"color": "#1e3a8a", "strokeWidth": 2.2}, interpolate="monotone",
        color=alt.Gradient(gradient="linear", x1=1, x2=1, y1=1, y2=0,
                           stops=[alt.GradientStop(color="rgba(30,58,138,0.02)", offset=0),
                                  alt.GradientStop(color="rgba(30,58,138,0.28)", offset=1)])
    ).encode(x=x, y=alt.Y("risk:Q", title="Predicted risk", scale=alt.Scale(domain=[0, 1])))
    hover = alt.selection_point(fields=["time"], nearest=True, on="mouseover", empty=False)
    points = alt.Chart(plot).mark_circle(size=70, color="#1e3a8a").encode(
        x=x, y="risk:Q", opacity=alt.condition(hover, alt.value(1), alt.value(0)),
        tooltip=[alt.Tooltip("time:T", format="%a %d %b %H:%M", title="Hour"),
                 alt.Tooltip("risk:Q", format=".2f", title="Risk"), alt.Tooltip("level:N", title="Level"),
                 alt.Tooltip("temp_c:Q", title="Temp (°C)"), alt.Tooltip("rain_mm:Q", title="Rain (mm)")]).add_params(hover)
    rule = alt.Chart(pd.DataFrame({"y": [alert_at], "t": [f"{view_label} alert ({alert_at:.1f})"]}))
    alert_rule = rule.mark_rule(strokeDash=[5, 4], color="#334155", strokeWidth=1.2).encode(y="y:Q") + \
        rule.mark_text(align="left", dx=4, dy=-6, color="#334155", fontSize=11, fontWeight=600).encode(
            y="y:Q", text="t:N", x=alt.value(4))
    layers = [band_layer, area, points, alert_rule]
    if show_now:
        now = pd.Timestamp.now(tz="America/Toronto").tz_localize(None)
        nr = alt.Chart(pd.DataFrame({"t": [now], "label": ["now"]}))
        layers += [nr.mark_rule(color="#0f172a", strokeWidth=1).encode(x="t:T"),
                   nr.mark_text(dx=14, fontSize=10, color="#0f172a").encode(x="t:T", y=alt.value(8), text="label:N")]
    return alt.layer(*layers).properties(height=230, title=title), x


def weather_chart(hours, x):
    """Forecast weather: temperature, and precipitation per hour with freezing-rain hours marked.
    Axes are fitted to the day's own values so the shape is readable (not squashed against 0)."""
    w = hours.reset_index(names="time")
    w["temp_c"] = w["TEMP"].round(1)
    w["rain_mm"] = w["rain_this_hour"].fillna(0).round(2)
    w["kind"] = np.where(w["icing_now"] > 0, "Freezing rain", "Rain / snow")

    # temperature: zoom to the day's range with a 2 °C margin; draw the 0 °C line only when it's in view
    lo, hi = np.nanmin(w["temp_c"]), np.nanmax(w["temp_c"])
    if np.isnan(lo):
        lo, hi = -5.0, 5.0
    t_dom = [np.floor(lo - 2), np.ceil(hi + 2)]
    temp_layers = [alt.Chart(w).mark_line(color="#0f766e", strokeWidth=2.2, interpolate="monotone").encode(
        x=x, y=alt.Y("temp_c:Q", title="°C", scale=alt.Scale(domain=t_dom, nice=False), axis=alt.Axis(tickCount=5)),
        tooltip=[alt.Tooltip("time:T", format="%H:%M", title="Hour"), alt.Tooltip("temp_c:Q", title="Temp (°C)")])]
    if t_dom[0] <= 0 <= t_dom[1]:
        zero = alt.Chart(pd.DataFrame({"y": [0], "t": ["0 °C"]}))
        temp_layers += [zero.mark_rule(color="#94a3b8", strokeDash=[3, 3]).encode(y="y:Q"),
                        zero.mark_text(align="left", dx=4, dy=-6, fontSize=10, color="#64748b").encode(
                            y="y:Q", text="t:N", x=alt.value(2))]
    temp = alt.layer(*temp_layers).properties(height=170, title="Temperature (forecast)")

    # precipitation: y axis at least 0 – 1 mm so a dry day still shows an axis; small legend in the corner
    p_max = max(1.0, float(w["rain_mm"].max()) * 1.15)
    rain = alt.Chart(w).mark_bar(cornerRadiusTopLeft=2, cornerRadiusTopRight=2, size=9).encode(
        x=x, y=alt.Y("rain_mm:Q", title="mm / hour", scale=alt.Scale(domain=[0, p_max], nice=True),
                     axis=alt.Axis(tickCount=4)),
        color=alt.Color("kind:N", scale=alt.Scale(domain=["Rain / snow", "Freezing rain"], range=["#3b82f6", "#b45309"]),
                        legend=alt.Legend(title=None, orient="top-right", direction="horizontal", labelFontSize=10,
                                          symbolSize=60, padding=2, offset=4)),
        tooltip=[alt.Tooltip("time:T", format="%H:%M", title="Hour"),
                 alt.Tooltip("rain_mm:Q", format=".2f", title="mm (city average, water equivalent)"),
                 alt.Tooltip("kind:N", title="Type")]
    )
    rain_layers = [rain]
    if w["rain_mm"].max() == 0:
        note = pd.DataFrame({"time": [w["time"].min().normalize() + pd.Timedelta(hours=12)], "y": [p_max / 2],
                             "t": ["No precipitation forecast"]})
        rain_layers.append(alt.Chart(note).mark_text(fontSize=12, color="#94a3b8").encode(x=x, y="y:Q", text="t:N"))
    rain = alt.layer(*rain_layers).properties(height=170, title="Precipitation per hour (forecast, city average)")
    return temp, rain


def live_alerts_chart(log, x):
    lg = log.assign(late_pct=log["share_late_5min"] * 100, weather_routes=log["weather_routes"].fillna(""))
    return (alt.Chart(lg).mark_area(color="#b45309", opacity=0.25, interpolate="step-after",
                                    line={"color": "#b45309", "strokeWidth": 2}).encode(
        x=x, y=alt.Y("weather_alerts:Q", title="Alerts", axis=alt.Axis(tickMinStep=1),
                     scale=alt.Scale(domainMin=0, nice=True)))
        + alt.Chart(lg[lg["weather_alerts"] > 0]).mark_circle(color="#b45309", size=26).encode(
        x=x, y="weather_alerts:Q",
        tooltip=[alt.Tooltip("time:T", format="%H:%M", title="Time"),
                 alt.Tooltip("weather_alerts:Q", title="Weather alerts"),
                 alt.Tooltip("weather_routes:N", title="Routes affected"),
                 alt.Tooltip("late_pct:Q", format=".0f", title="% of their buses 5+ min late")])
    ).properties(height=150, title="Actual (live TTC feed): weather-related service alerts active")


def weather_stats(d):
    return f"""
  <div class='stats' style='grid-template-columns: repeat(2, 1fr); margin-top:8px'>
    {stat('Temperature', f"{fmt(d['min_temp'])} to {fmt(d['max_temp'], ' °C')}")}
    {stat('Rain (city avg)', fmt(d['rain_mm'], ' mm', 1))}
    {stat('Snow on ground', fmt(d['snow_on_ground'], ' cm'))}
    {stat('New snow', fmt(d['snow_today'], ' cm', 1))}
    {stat('Freezing rain', fmt(d['icing_hours'], ' h'))}
    {stat('Source', 'Open-Meteo')}
  </div>"""


# ================================================================ state + data
bundle, gauges = get_model()
LOW, HIGH = bundle["thresholds"]["rider"], bundle["thresholds"]["ttc_staff"]   # level cut points 0.5 / 0.7
HISTORY = bundle["level_results_on_test"]
TODAY = live.today()
MIN_DAY = live.FIRST_DAY.date()
MAX_DAY = (TODAY + pd.Timedelta(days=live.MAX_AHEAD_DAYS)).date()
LAST_PAST_DAY = (TODAY - pd.Timedelta(days=1)).date()
if "day" not in st.session_state:
    st.session_state["day"] = (TODAY - pd.Timedelta(days=1)).date()

try:
    trips, alerts, snap = realtime_now()
    live_ok, live_err = True, ""
except Exception as e:                           # feed down, no internet, or gtfs-realtime-bindings missing
    trips, alerts, snap, live_ok, live_err = pd.DataFrame(), pd.DataFrame(), {}, False, str(e)

# ================================================================ hero
status = (f"<span class='status'><span class='dot on'></span>Live TTC feed · {snap['time']:%H:%M}</span>" if live_ok
          else "<span class='status'><span class='dot off'></span>Live TTC feed unavailable</span>")
st.markdown(f"""
<div class='hero'>
  <div>
    <div class='eyebrow'>Toronto · Bus weather-delay outlook · {TODAY:%A %d %B %Y}</div>
    <h1>Will the weather delay your bus today?</h1>
    <p>Live weather-related TTC bus delays, the forecast for the coming days, and the hour-by-hour risk from rain,
       snow, ice and temperature. Past days are in the Historical tab.</p>
  </div>
  <div>{status}</div>
</div>""", unsafe_allow_html=True)

# ================================================================ controls
with keyed("controls"):
    c1, c3, c4 = columns([1.1, 3.0, 0.6], vertical_alignment="bottom")
    with c1:
        if hasattr(st, "segmented_control"):
            view_label = st.segmented_control("View", list(VIEWS), default="Rider", key="view") or "Rider"
        else:
            view_label = st.radio("View", list(VIEWS), horizontal=True, key="view")
    with c3:
        stops = stop_table()
        stop_label = st.selectbox("Your stop (optional)", ["All of Toronto"] + stops["label"].tolist(), index=0,
                                  key="stop", help="Type to search by street or stop number")
    with c4:
        if st.button("Refresh", use_container_width=True, type="primary"):
            outlook_risk.clear()
            month_risk.clear()
            realtime_now.clear()
            st.rerun()

view = VIEWS[view_label]
alert_at = LOW if view == "rider" else HIGH
alert_levels = ["Medium", "High"] if view == "rider" else ["High"]
stop = None if stop_label == "All of Toronto" else stops[stops["label"] == stop_label].iloc[0]

try:
    outlook = outlook_risk(str(TODAY.date()))
except Exception as e:
    st.error(f"Could not read the weather forecast from Open-Meteo ({e}). Check the internet connection and press Refresh.")
    st.stop()
outlook = outlook.assign(level=live.level(outlook["risk"], LOW, HIGH))
out_days = live.daily_summary(outlook, LOW, HIGH, alert_at)
today_hours = outlook[outlook.index.normalize() == TODAY]
td = out_days.loc[TODAY] if TODAY in out_days.index else None
w_routes = rt.weather_routes(alerts) if live_ok else set()

# ================================================================ text alerts (red banner at the top)
def signup_form():
    with st.form("signup", clear_on_submit=True, border=False):
        phone_in = st.text_input("Mobile number", placeholder="416 555 0123", max_chars=20)
        who = st.selectbox("Alert me as a", list(VIEWS), index=list(VIEWS).index(view_label))
        st.caption(f"Riders: a text on Medium and High days (risk {LOW:.1f}+). Operators: on High days "
                   f"(risk {HIGH:.1f}+). At most one text a day"
                   + (f", naming {stop['stop_name']}." if stop is not None else ". Pick a stop above to have it named."))
        agree = st.checkbox("I agree to receive weather-delay text alerts. Message and data rates may apply. "
                            "Reply STOP to any text to unsubscribe.")
        send = st.form_submit_button("Sign me up", type="primary", use_container_width=True)
    if send:
        phone = sms.normalize_phone(phone_in)
        if not phone:
            st.error("Please enter a 10-digit Canadian or US mobile number.")
        elif not agree:
            st.error("Please tick the box to agree to receive text alerts.")
        else:
            sms.subscribe(phone, VIEWS[who], stop["stop_id"] if stop is not None else "",
                          stop["stop_name"] if stop is not None else "")
            st.success(f"Signed up {sms.mask(phone)} for {who.lower()} alerts"
                       + (f" at {stop['stop_name']}" if stop is not None else "") + ".")
    st.markdown("<hr style='margin:10px 0;border:none;border-top:1px solid #e2e8f0'>", unsafe_allow_html=True)
    with st.form("unsubscribe", clear_on_submit=True, border=False):
        out_phone = st.text_input("Stop my alerts: mobile number", placeholder="416 555 0123")
        if st.form_submit_button("Unsubscribe", use_container_width=True):
            p = sms.normalize_phone(out_phone)
            if p and sms.unsubscribe(p):
                st.success(f"{sms.mask(p)} will no longer get alerts.")
            else:
                st.info("That number isn't signed up.")


with keyed("alert_banner"):
    b0, b1, b2 = columns([1, 3, 1], vertical_alignment="center")       # empty left column keeps the text centred
    b1.markdown("<div class='banner-text'><span class='banner-icon'>🔔</span><div><b>Get a text when weather delays "
                "are likely.</b><div class='banner-sub'>Free sign-up · riders or TTC operators · your number stays "
                "private</div></div></div>", unsafe_allow_html=True)
    with b2:
        if hasattr(st, "popover"):
            with st.popover("Sign up for alerts", use_container_width=True):
                signup_form()
        else:
            with st.expander("Sign up for alerts"):
                signup_form()

PAGES = ["☀️  Today & Forecast", "🗓️  Historical"]
with keyed("pages"):                 # only the chosen page is built, so Today doesn't wait for history and back
    if hasattr(st, "segmented_control"):
        page = st.segmented_control("Page", PAGES, default=PAGES[0], key="page", label_visibility="collapsed") or PAGES[0]
    else:
        page = st.radio("Page", PAGES, horizontal=True, key="page", label_visibility="collapsed")

if page == PAGES[0]:
    # ================================================================ TODAY: live weather delays + prediction
    st.markdown(f"<div class='section-title'>Today <span>{TODAY:%A %d %B} · live weather delays and the forecast</span></div>",
                unsafe_allow_html=True)
    t1, t2 = st.columns([1.35, 1])

    if live_ok:
        n_w = snap["weather_alerts"]
        if n_w:
            late = snap.get("share_late_5min")
            w = alerts[alerts["weather"]]
            items = "".join(f"<div class='alert-item'><b>{(('Routes ' if ',' in a.routes else 'Route ') + a.routes) if a.routes else 'Bus network'}</b>"
                            f"<div>{a.header}</div></div>" for a in w.head(5).itertuples())
            live_html = f"""
              <div class='big' style='color:#b45309'>{n_w} weather-related delay alert{'s' if n_w != 1 else ''}</div>
              <div class='sub'>Live TTC feed, {snap['time']:%H:%M} · past 60 minutes</div>
              <div class='stats'>
                {stat('Routes affected', len(w_routes))}
                {stat('Buses on them', snap['buses_on_weather_routes'])}
                {stat('5+ min late', fmt(None if late is None else late * 100, '%'))}
              </div>
              <div style='margin-top:12px'>{items}</div>"""
        else:
            live_html = f"""
              <div class='big' style='color:#15803d'>No weather-related delays over the past 60 minutes</div>
              <div class='sub'>Live TTC feed, {snap['time']:%H:%M}. The feed shows roughly the last hour of service
              alerts and bus delays; none are weather-related right now.</div>"""
    else:
        live_html = (f"<div class='big'>Live feed unavailable</div><div class='sub'>The TTC real-time feed could not be "
                     f"read ({live_err}). Check the internet connection, and that `gtfs-realtime-bindings` is installed.</div>")
    t1.markdown(card("Weather delays right now", live_html), unsafe_allow_html=True)

    if td is not None:
        alerting = td["level"] in alert_levels
        flag = "<span class='alert-flag'>🔔 Alert for " + view_label.lower() + "s</span>" if alerting else ""
        hist = HISTORY[td["level"]]
        t2.markdown(card("Today's predicted risk", f"""
          <div style='margin-top:6px'>{pill(td['level'] + ' risk', td['level'])}{flag}</div>
          <div class='msg'>{MESSAGES[view][td['level']]}</div>
          <div class='stats'>
            {stat('Highest risk', f"{td['risk']:.2f}")}
            {stat('Peak hour', f"{td['peak_hour']:%H:00}")}
            {stat(f'Hours ≥ {alert_at:.1f}', int(td['hours_alert']))}
          </div>
          <div class='sub' style='margin-top:10px'>In testing, {hist['share_with_delay']:.0%} of {td['level']}-risk days
          had a weather delay.</div>"""), unsafe_allow_html=True)

    # ---- today's forecast: risk + weather (+ live alerts so far)
    if len(today_hours):
        pc, x = risk_chart(today_hours, TODAY, alert_at, view_label, True, "Predicted weather-delay risk today, by hour")
        temp, rain = weather_chart(today_hours, x)
        log_today = rt.read_log(TODAY)
        alerts_seen = bool(len(log_today)) and log_today["weather_alerts"].max() > 0
        panels = [pc] + ([live_alerts_chart(log_today, x)] if alerts_seen else []) + [rain, temp]
        g1, g2 = st.columns([1.9, 1])
        show_charts(g1, panels)

        g2.markdown(card("Today's weather forecast", weather_stats(td)), unsafe_allow_html=True)

    # ================================================================ FORECAST (coming days)
    fdays = out_days[out_days.index > TODAY]
    if len(fdays):
        st.markdown(f"<div class='section-title'>Forecast <span>The next {len(fdays)} days · predicted weather-delay risk "
                    f"from the Open-Meteo forecast</span></div>", unsafe_allow_html=True)
        fcols = st.columns(len(fdays))
        for col, (dd, r) in zip(fcols, fdays.iterrows()):
            name = "Tomorrow" if dd == TODAY + pd.Timedelta(days=1) else f"{dd:%A}"
            alert = "<div class='sub' style='margin-top:6px'>🔔 alert</div>" if r["level"] in alert_levels else ""
            col.markdown(f"""<div class='card' style='padding:14px 14px;text-align:center'>
                <h4>{name}</h4><div class='sub'>{dd:%d %b}</div>
                <div style='margin:10px 0 6px'>{pill(r['level'], r['level'])}</div>
                <div class='sub'>peak {r['risk']:.2f} at {r['peak_hour']:%H:00}</div>
                <div class='sub'>{fmt(r['min_temp'])} to {fmt(r['max_temp'], ' °C')}</div>{alert}</div>""",
                         unsafe_allow_html=True)

        labels = {dd: ("Tomorrow" if dd == TODAY + pd.Timedelta(days=1) else f"{dd:%a %d %b}") for dd in fdays.index}
        if hasattr(st, "segmented_control"):
            fpick = st.segmented_control("Show the hourly forecast for", list(fdays.index), format_func=labels.get,
                                         default=fdays.index[0], key="fpick") or fdays.index[0]
        else:
            fpick = st.radio("Show the hourly forecast for", list(fdays.index), format_func=labels.get, horizontal=True)
        fd = fdays.loc[fpick]
        fh = outlook[outlook.index.normalize() == fpick]
        pc, x = risk_chart(fh, fpick, alert_at, view_label, False, f"Predicted weather-delay risk, {fpick:%A %d %B}")
        temp, rain = weather_chart(fh, x)
        f1, f2 = st.columns([1.9, 1])
        show_charts(f1, [pc, rain, temp])
        f2.markdown(card(f"{fpick:%A} · {fpick:%d %B}", f"""
            <div style='margin-top:6px'>{pill(fd['level'] + ' risk', fd['level'])}
            {"<span class='alert-flag'>🔔 Alert for " + view_label.lower() + "s</span>" if fd['level'] in alert_levels else ""}</div>
            <div class='msg'>{MESSAGES[view][fd['level']]}</div>{weather_stats(fd)}"""), unsafe_allow_html=True)

    # ================================================================ TODAY at your stop
    repo = repo_delays()
    repo_until = repo["start"].max()
    if stop is not None:
        hist_tab = stop_history()
        h = hist_tab.loc[stop["stop_id"]]
        st.markdown(f"<div class='section-title'>{stop['stop_name']} <span>stop #{stop['stop_code']}</span></div>",
                    unsafe_allow_html=True)
        s1, s2 = st.columns([1, 1.4])
        hot = h["pct_rank"] >= 0.85 and h["storm_days"] > 0
        exposure = ("Among the most weather-affected stops" if h["pct_rank"] >= 0.97 and h["storm_days"] > 0 else
                    "More weather delays than most stops" if hot else
                    "Few weather delays recorded nearby" if h["storm_days"] > 0 else "No weather delays recorded nearby")
        routes_txt = f"Route{'s' if ',' in str(stop['bus_route_list']) else ''} {stop['bus_route_list']}"
        s1.markdown(card("This stop", f"""
            <div class='big'>{routes_txt}</div><div class='sub'>{int(stop['weekday_bus_trips'])} buses stop here on a weekday</div>
            <div class='stats' style='grid-template-columns:1fr 1fr'>
              {stat('Storm days with delays', int(h['storm_days']))}
              {stat('Weather delays', int(h['delays']))}
            </div>
            <div class='verdict'>{pill(exposure, 'High' if h['pct_rank'] >= 0.97 and h['storm_days'] else 'Medium' if hot else 'grey')}</div>
            <div class='sub' style='margin-top:8px'>Within 300 m of this stop, 2015 – {repo_until:%b %Y}.
            Today's risk here: {td['level'] if td is not None else '–'}{' (expect it to be hit early)' if hot else ''}.</div>"""),
                    unsafe_allow_html=True)
        if live_ok:
            stop_routes = {r.strip() for r in str(stop["bus_route_list"]).split(",")}
            arr = rt.stop_arrivals(trips, stop["stop_id"], w_routes)
            if not (stop_routes & w_routes):
                body = ("<div class='big' style='color:#15803d;font-size:1.2rem'>No weather-related delays over the past "
                        "60 minutes</div><div class='sub'>None of this stop's routes has a weather alert right now.</div>")
            elif len(arr):
                rows = "".join(
                    f"<tr><td><span class='route'>{r.route_id}</span></td><td>{r.time:%H:%M}</td>"
                    f"<td class='{'late' if (r.delay_min or 0) >= 5 else 'ontime'}'>"
                    f"{'–' if pd.isna(r.delay_min) else ('on time' if abs(r.delay_min) < 1 else f'{r.delay_min:+.0f} min')}</td></tr>"
                    for r in arr.itertuples())
                hit = sorted(stop_routes & w_routes)
                body = (f"<div class='sub'>Route{'s' if len(hit) > 1 else ''} {', '.join(hit)} "
                        f"{'have' if len(hit) > 1 else 'has'} a weather alert.</div>"
                        f"<table class='arrivals'><tr><th>Route</th><th>Arrives</th><th>Delay</th></tr>{rows}</table>")
            else:
                body = (f"<div class='sub'>Routes {', '.join(sorted(stop_routes & w_routes))} have a weather alert, but no "
                        f"buses on them are due at this stop right now.</div>")
        else:
            body = "<div class='sub'>The live TTC feed is unavailable.</div>"
        s2.markdown(card("Weather delays at this stop (live)", body), unsafe_allow_html=True)

    # ================================================================ map (pop-up labels)
    st.markdown("<div class='section-title'>Where weather delays happen "
                "<span>Hover or tap a point for details · hotspots ranked by storm days per route, 2015–2026</span></div>",
                unsafe_allow_html=True)
    hs = hotspots()
    m1, m2 = st.columns([1.6, 1])
    with m1:
        try:
            import pydeck as pdk
            pts = repo.rename(columns={"stop_lat": "lat", "stop_lon": "lon"})[["lat", "lon"]]
            hs_map = hs.copy()
            hs_map["tip"] = [
                f"<b>#{int(r['rank'])} {r['location']}</b><br/>Routes {r['routes_serving']}<br/>"
                f"{int(r['storm_days'])} storm days with a weather delay · {int(r['weather_delays'])} weather delays<br/>"
                f"Last one: {r['last_weather_delay']}" for _, r in hs_map.iterrows()]
            layers = [
                pdk.Layer("HexagonLayer", pts, get_position="[lon, lat]", radius=350, elevation_scale=0, extruded=False,
                          opacity=0.35, coverage=0.9, pickable=False,
                          color_range=[[254, 243, 199], [253, 230, 138], [251, 191, 36], [245, 158, 11], [217, 119, 6], [180, 83, 9]]),
                pdk.Layer("ScatterplotLayer", hs_map, get_position="[lon, lat]", get_radius=160, radius_min_pixels=6,
                          get_fill_color=[185, 28, 28, 220], get_line_color=[255, 255, 255], line_width_min_pixels=1.5,
                          stroked=True, pickable=True, auto_highlight=True),
            ]
            center = dict(latitude=43.71, longitude=-79.38, zoom=10.2)
            if stop is not None:
                hst = stop_history().loc[stop["stop_id"]]
                sp = pd.DataFrame({"lat": [stop["stop_lat"]], "lon": [stop["stop_lon"]],
                                   "tip": [f"<b>{stop['stop_name']}</b> (#{stop['stop_code']})<br/>Routes {stop['bus_route_list']}"
                                           f"<br/>{int(hst['storm_days'])} storm days with weather delays within 300 m"]})
                layers.append(pdk.Layer("ScatterplotLayer", sp, get_position="[lon, lat]", get_radius=90, radius_min_pixels=9,
                                        get_fill_color=[29, 78, 216, 255], get_line_color=[255, 255, 255],
                                        line_width_min_pixels=3, stroked=True, pickable=True, auto_highlight=True))
                center = dict(latitude=stop["stop_lat"], longitude=stop["stop_lon"], zoom=13.2)
            deck = pdk.Deck(layers=layers, initial_view_state=pdk.ViewState(**center, pitch=0), map_style=None,
                            tooltip={"html": "{tip}", "style": {"backgroundColor": "#0f172a", "color": "white",
                                                                "fontFamily": "Inter, sans-serif", "fontSize": "12px",
                                                                "borderRadius": "8px", "padding": "8px 10px"}})
            try:
                st.pydeck_chart(deck, height=400)
            except TypeError:                       # older Streamlit: no height option
                st.pydeck_chart(deck)
        except Exception:
            st.map(hs, latitude="lat", longitude="lon", size=120, color="#b91c1c")
    with m2:
        rows = "".join(f"<tr><td style='color:#64748b;width:22px'>{int(r['rank'])}</td><td><b>{r['location']}</b>"
                       f"<div class='sub' style='font-size:.8rem'>Routes {r['routes_serving']}</div></td>"
                       f"<td style='text-align:right'>{int(r['storm_days'])}<div class='sub' style='font-size:.72rem'>storm days</div></td></tr>"
                       for _, r in hs.head(8).iterrows())
        st.markdown(card("Top hotspots", f"<table class='arrivals'>{rows}</table>"), unsafe_allow_html=True)


if page == PAGES[1]:
    # ================================================================ HISTORY (on request, at the bottom)
    st.markdown("<div class='section-title'>Historical "
                "<span>Any past day since 2022: what we predicted against the weather delays the TTC recorded</span></div>",
                unsafe_allow_html=True)
    rec, recorded_until, od_status = recorded_delays()
    rec_geo = repo_delays()
    if True:
        hc1, _ = columns([1, 3], vertical_alignment="bottom")
        with hc1:
            st.date_input("Date", min_value=MIN_DAY, max_value=LAST_PAST_DAY, key="day", format="YYYY-MM-DD")
        day = pd.Timestamp(st.session_state["day"])
        try:
            month = month_risk(day.year, day.month, str(TODAY.date()))
        except Exception as e:
            st.error(f"Could not read the weather from Open-Meteo ({e}). Check the internet connection and press Refresh.")
            st.stop()
        month = month.assign(level=live.level(month["risk"], LOW, HIGH))
        days = live.daily_summary(month, LOW, HIGH, alert_at)
        hours = month[month.index.normalize() == day]
        if hours.empty:
            st.warning("No weather data for this day yet. Pick another day.")
            st.stop()
        d = days.loc[day]

        rec_day = rec[rec["start"].dt.normalize() == day]
        rec_by_day = rec.groupby(rec["start"].dt.normalize()).size()
        is_today, is_future = day == TODAY, day > TODAY
        records_cover = day <= recorded_until.normalize()
        log = rt.read_log(day)

        # ---- cards
        alerting = d["level"] in alert_levels
        day_name = "Today" if is_today else ("Tomorrow" if day == TODAY + pd.Timedelta(days=1) else f"{day:%A}")
        flag = "<span class='alert-flag'>🔔 Alert for " + view_label.lower() + "s</span>" if alerting else ""
        hist = HISTORY[d["level"]]
        pred_html = f"""
          <div class='sub'>{day_name} · {day:%d %B %Y}</div>
          <div style='margin-top:10px'>{pill(d['level'] + ' risk', d['level'])}{flag}</div>
          <div class='msg'>{MESSAGES[view][d['level']]}</div>
          <div class='stats'>
            {stat('Highest risk', f"{d['risk']:.2f}")}
            {stat('Peak hour', f"{d['peak_hour']:%H:00}")}
            {stat(f'Hours ≥ {alert_at:.1f}', int(d['hours_alert']))}
          </div>
          <div class='sub' style='margin-top:10px'>In testing, {hist['share_with_delay']:.0%} of {d['level']}-risk days had a weather delay.</div>"""

        n_rec = len(rec_day)
        if is_future:
            actual_html = ("<div class='big'>Forecast</div><div class='sub'>This day hasn't happened yet.</div>")
            verdict = pill("Not yet known", "grey")
        elif is_today:
            actual_html = ("<div class='big'>Today</div><div class='sub'>See the live weather delays at the top of the page.</div>")
            verdict = pill("Day in progress", "neutral")
        elif records_cover:
            src = ("project data, counted as in the model" if day <= od_status["project_data_until"]
                   else "Toronto Open Data, duplicates and whole-route records removed")
            if n_rec:
                actual_html = (f"<div class='big'>{n_rec} weather delay{'s' if n_rec != 1 else ''}</div>"
                               f"<div class='sub'>recorded by the TTC on this day ({src})</div>")
            else:
                actual_html = (f"<div class='big'>No weather delays reported</div>"
                               f"<div class='sub'>The TTC's bus delay records for this day ({src}, published to "
                               f"{recorded_until:%d %b %Y}) have no weather delays.</div>")
            verdict = (pill("Correct alert", "good") if alerting and n_rec else
                       pill("Correct: no alert, no weather delays", "good") if not alerting and not n_rec else
                       pill("False alarm: no weather delays recorded", "grey") if alerting else
                       pill("Missed: weather delays happened", "bad"))
        else:
            od_until = od_status["open_data_until"]
            od_line = (f"Toronto Open Data has TTC bus delay records up to {od_until:%d %b %Y}" if od_until is not None
                       else f"Toronto Open Data could not be read; project records run to {recorded_until:%d %b %Y}")
            if len(log):
                seen = int(log["weather_alerts"].max()) > 0
                if seen:
                    actual_html = (f"<div class='big'>Weather delays seen live</div><div class='sub'>{od_line}. "
                                   f"The live TTC feed showed weather-related alerts this day (chart below).</div>")
                else:
                    actual_html = (f"<div class='big'>No weather delays reported</div><div class='sub'>{od_line}. "
                                   f"The live TTC feed showed no weather-related delays this day.</div>")
                verdict = (pill("Correct: alert, and weather delays were live", "good") if alerting and seen else
                           pill("Correct: no alert, no weather delays", "good") if not alerting and not seen else
                           pill("False alarm: no weather delays were live", "grey") if alerting else
                           pill("Missed: weather delays were live", "bad"))
            else:
                actual_html = (f"<div class='big'>Data to be published</div><div class='sub'>{od_line}, and no live "
                               f"GTFS data was saved for this day. The comparison will appear once the TTC publishes "
                               f"this month.</div>")
                verdict = pill("Data to be published", "grey")
        actual_html += f"<div class='verdict'><span class='sub'>Prediction vs reality:</span>{verdict}</div>"
        if stop is not None and records_cover and not is_future and not is_today:
            near = rec_geo[rec_geo["start"].dt.normalize() == day]
            if len(near):
                dist = np.hypot((near["stop_lat"] - stop["stop_lat"]) * 111.0, (near["stop_lon"] - stop["stop_lon"]) * 80.2)
                near = near[dist <= 0.3]
            actual_html += (f"<div class='sub' style='margin-top:10px'>Near {stop['stop_name']}: {len(near)} weather "
                            f"delay{'s' if len(near) != 1 else ''} that day.</div>")

        k1, k2, k3 = st.columns([1.25, 1, 1])
        k1.markdown(card("Our prediction", pred_html), unsafe_allow_html=True)
        k2.markdown(card("What actually happened", actual_html), unsafe_allow_html=True)
        k3.markdown(card("Weather that day", weather_stats(d)), unsafe_allow_html=True)

        # ---- calendar + chart
        left, right = st.columns([1, 1.9])
        with left:
            with keyed("calendar"):
                prev_m = (day.replace(day=1) - pd.Timedelta(days=1)).replace(day=1)
                next_m = (day.replace(day=1) + pd.Timedelta(days=32)).replace(day=1)
                n1, n2, n3 = columns([1, 3, 1], vertical_alignment="center")
                n1.button("‹", key="prev_month", use_container_width=True, on_click=set_day,
                          args=(max(prev_m.date(), MIN_DAY),), disabled=prev_m.date() < MIN_DAY.replace(day=1))
                n2.markdown(f"<div class='cal-title'>{day:%B %Y}</div>", unsafe_allow_html=True)
                n3.button("›", key="next_month", use_container_width=True, on_click=set_day,
                          args=(min(next_m.date(), LAST_PAST_DAY),), disabled=next_m.date() > LAST_PAST_DAY)
                st.markdown("<div class='cal-head'>" + "".join(f"<div>{w}</div>" for w in ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])
                            + "</div>", unsafe_allow_html=True)
                css = []
                for week in calendar.Calendar(firstweekday=0).monthdatescalendar(day.year, day.month):
                    cols = st.columns(7)
                    for col, date in zip(cols, week):
                        ts = pd.Timestamp(date)
                        key = f"d{date:%Y%m%d}"
                        if date.month != day.month:
                            col.markdown("&nbsp;", unsafe_allow_html=True)
                            continue
                        available = MIN_DAY <= date <= LAST_PAST_DAY and ts in days.index
                        col.button(f"{date.day}", key=key, use_container_width=True, on_click=set_day, args=(date,),
                                   disabled=not available)
                        sel = "box-shadow: 0 0 0 2px #0b2545 !important;" if ts == day else ""
                        if available:
                            lv = days.loc[ts, "level"]
                            n_d = int(rec_by_day.get(ts, 0))
                            css.append(f".st-key-{key} button {{ background:{LEVEL_TINTS[lv]} !important;"
                                       f" border-color:{LEVEL_COLOURS[lv]}55 !important; {sel} }}"
                                       f".st-key-{key} button::after {{ content:'{lv}{' ●' if n_d else ''}';"
                                       f" color:{LEVEL_COLOURS[lv]}; }}")
                        elif sel:
                            css.append(f".st-key-{key} button {{ {sel} }}")
                st.markdown("<style>" + "".join(css) + "</style>", unsafe_allow_html=True)
                st.markdown("<div class='legend'>" + "".join(
                    f"<span><i style='background:{LEVEL_TINTS[l]};border:1px solid {LEVEL_COLOURS[l]}'></i>{l}</span>"
                    for l in ["Low", "Medium", "High"]) + "<span>● weather delays recorded</span></div>", unsafe_allow_html=True)

        with right:
            pc, x = risk_chart(hours, day, alert_at, view_label, False, f"Predicted weather-delay risk, {day:%a %d %b %Y}")
            if len(rec_day):
                act = (rec_day.assign(time=rec_day["start"].dt.floor("h")).groupby("time").size()
                       .rename("Weather delays").reset_index())
                actual_chart = alt.Chart(act).mark_bar(color="#334155", cornerRadiusTopLeft=3, cornerRadiusTopRight=3,
                                                       size=14).encode(
                    x=x, y=alt.Y("Weather delays:Q", title="Delays started", axis=alt.Axis(tickMinStep=1, format="d"),
                             scale=alt.Scale(domainMin=0, nice=True)),
                    tooltip=[alt.Tooltip("time:T", format="%H:%M", title="Hour"), "Weather delays:Q"]
                ).properties(height=160, title="Actual: weather delays recorded by the TTC")
            elif len(log) and not is_today and log["weather_alerts"].max() > 0:
                actual_chart = live_alerts_chart(log, x)
            else:
                actual_chart = None
            show_charts(st, [pc, actual_chart])
            if actual_chart is None and records_cover and not is_today and not is_future:
                st.caption("Actual: no weather delays reported by the TTC on this day.")
            elif actual_chart is None and len(log) and not is_today:
                st.caption("Actual: no weather-related delays in the live TTC feed this day.")
            elif actual_chart is None and not is_today:
                st.caption("Actual delays: data to be published. The TTC adds new months to Toronto Open Data every so "
                           "often, and live GTFS data is only kept while the dashboard or `dashboard/live_logger.py` is running."
                           if not is_future else "Actual delays will appear here as the day happens.")


# ---- keep the live feed (and its log) fresh while the page is open
def _live_tick():
    try:
        realtime_now()
    except Exception:
        pass


if hasattr(st, "fragment"):
    st.fragment(run_every=90)(_live_tick)()

# ================================================================ how it works
with st.expander("How this works"):
    if page == PAGES[1]:
        od_until = od_status["open_data_until"]
        st.markdown(f"**Data status:** Toronto Open Data, {od_status['open_data']}"
                    + (f", TTC bus delay records published up to {od_until:%d %b %Y}" if od_until is not None else "")
                    + f" · live TTC feed {'connected' if live_ok else 'unavailable'}.")
    else:
        st.markdown(f"**Data status:** live TTC feed {'connected' if live_ok else 'unavailable'}; "
                    f"open the Historical page for the Toronto Open Data status.")
    rows = [{"Level": lvl, "Risk": rng, "Alerts": al, "Test days": HISTORY[lvl]["days"],
             "Days with a weather delay": f"{HISTORY[lvl]['share_with_delay']:.0%}"}
            for lvl, rng, al in [("Low", f"below {LOW}", "none"), ("Medium", f"{LOW} – {HIGH}", "riders"),
                                 ("High", f"{HIGH} or more", "riders and operators")]]
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
    st.markdown(
        "- **Prediction:** a random forest (Delay Modelling v2) gives every hour a risk score from rain over the past "
        "6, 24 and 72 hours, the heaviest rain gauge, temperature, dew point, freezing rain, snow on the ground, "
        "yesterday's snowfall and the time of day. The weather comes from Open-Meteo at the City's rain gauge "
        "locations and at Pearson. A day's level is its highest hourly risk. On July 2025 – September 2026 the score "
        "ranked delay hours above calm hours 96% of the time (ROC-AUC 0.956).\n"
        "- **Live weather delays (today):** the TTC GTFS-Realtime feed, which covers roughly the last hour. Only "
        "weather-related service alerts count (cause WEATHER, or wording about snow, ice, freezing rain, flooding or "
        "storms), and bus delays only on the routes those alerts affect. Readings are saved to `data/live/`.\n"
        "- **Recorded weather delays (history):** counted the way the model was trained: the project data (to "
        "September 2026) with duplicates, whole-route records and records without a location removed; later days "
        "from Toronto Open Data (code MFWEA), read directly, with the same cleaning. A published day with no weather "
        "delay shows \"No weather delays reported\".\n"
        "- **Your stop:** the risk is city-wide; the stop panel adds how often weather delays were recorded within "
        "300 m of the stop and, today, how late buses are on its routes that have a weather alert.")
