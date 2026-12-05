import json

import altair as alt
import pandas as pd
import pydeck as pdk
import streamlit as st
import streamlit.components.v1 as components

BLUE, ORANGE = "#257de0", "#f47230"
DAYS = ["จันทร์", "อังคาร", "พุธ", "พฤหัสฯ", "ศุกร์", "เสาร์", "อาทิตย์"]
HOURS = range(6, 18)
GREEN, YELLOW, RED = "#1f9d55", "#f5b920", "#d7263d"
CLEAR, MEDIUM, CROWDED = "โล่ง", "ปานกลาง", "แน่น"
CROWDED_FROM = 15  # queued vehicles
WEEKDAY, WEEKEND = "วันธรรมดา", "เสาร์-อาทิตย์"
GROUPS = {
    "Morning peak": ("รถเยอะช่วงเช้า", BLUE),
    "Evening peak": ("รถเยอะช่วงเย็น", ORANGE),
    "Morning and afternoon peaks": ("รถเยอะช่วงเช้าและบ่าย", GREEN),
}


def is_dark():
    return st.context.theme.type == "dark"


def theme_toggle(pages):
    """A switch for dark mode. Streamlit has no way to change the theme from code, so this saves the choice where
    its own menu keeps it, for every page, then reloads. Streamlit may rename these keys in a later version."""
    dark = st.toggle("โหมดมืด", value=is_dark(), key=f"dark-{is_dark()}")
    if dark != is_dark():
        name = json.dumps("Dark" if dark else "Light")
        components.html(f"""<script>
            for (const page of {json.dumps(pages)}) parent.localStorage.setItem(`stActiveTheme-/${{page}}-v2`, {json.dumps(name)});
            parent.location.reload();
        </script>""", height=0)


def ink():
    """Color for marks that must stand out from the background, like outlines."""
    return [235, 235, 235] if is_dark() else [25, 25, 25]


def background():
    return "#0e1117" if is_dark() else "#ffffff"


def load(path, dates=None):
    return pd.read_csv(f"data/{path}.csv", parse_dates=dates)


def rgb(color):
    return [int(color[i:i + 2], 16) for i in (1, 3, 5)]


def camera_name(location):
    """Removes camera codes and the street at the end, which the source often cuts off mid-word."""
    extra = r"^[A-Z0-9-]+-|[-(](ถ|ด้าน|ใกล้|ตรงข้|ฝั่ง|ซ|จำกั|$).*"
    return location.str.replace(extra, "", regex=True).str.replace("-", " ")


def day_name(day):
    return f"{DAYS[day.weekday()]} {day.day}"


def find_level(queued):
    return CLEAR if queued < 6 else MEDIUM if queued < CROWDED_FROM else CROWDED


def load_hours():
    """Loads the cameras, and their hours before 18:00. Cameras with the same name and road are one place."""
    cameras = load("gold/camera_summary")
    cameras["name"] = camera_name(cameras.location)
    position = cameras[["latitude", "longitude"]]
    # More than about 500 m apart
    is_far = ((position - position.groupby(cameras.name).transform("first")).abs() > 0.005).any(axis=1)
    cameras.loc[is_far, "name"] += " (2)"
    cameras["road_name"] = cameras.road_name.str.replace("พระรามที่", "พระราม")
    has_more_roads = cameras.groupby("name").road_name.transform("nunique") > 1
    cameras.loc[has_more_roads, "name"] += " (" + cameras.road_name + ")"
    hours = load("gold/camera_hourly", ["hour_start"])
    return cameras, hours[~hours.is_night].merge(cameras[["camera_id", "name", "road_name"]], on="camera_id")


def incident_roads(incidents):
    return incidents.title.str.extract(r"((?:ถนน|ทางพิเศษ).+?)(?: ขาเข้า| ขาออก| \(|$)")[0]


def bangkok_map(layers, zoom):
    """The tooltip shows the columns name and status."""
    view = pdk.ViewState(latitude=13.762, longitude=100.525, zoom=zoom)
    return pdk.Deck(layers, initial_view_state=view, map_style="dark" if is_dark() else "light", tooltip={"html": "<b>{name}</b><br>{status}"})


def hour_axis(first, last):
    label = "(datum.value < 10 ? '0' : '') + datum.value + ':00'"
    return alt.X("hour_of_day:Q", title=None, scale=alt.Scale(domain=[first, last], nice=False),
                 axis=alt.Axis(values=list(range(0, 24, 3)), labelExpr=label, grid=False))


def hour_lines(table, value, colors, last=17, number="+.0%"):
    """Draws one line per series. table has the columns hour_of_day, series and value."""
    table = table.assign(hour=table.hour_of_day.map("{:02}:00".format))
    return alt.Chart(table).mark_line(strokeWidth=2.5, point=alt.OverlayMarkDef(size=50)).encode(
        x=hour_axis(6, last),
        y=alt.Y(f"{value}:Q", title=None, axis=alt.Axis(format=number, tickCount=5)),
        color=alt.Color("series:N", title=None, scale=alt.Scale(domain=list(colors), range=list(colors.values())),
                        legend=alt.Legend(orient="top", labelLimit=300) if len(colors) > 1 else None),
        tooltip=[alt.Tooltip("series:N", title="กลุ่ม"), alt.Tooltip("hour:N", title="เวลา"),
                 alt.Tooltip(f"{value}:Q", title="ค่า", format=number)],
    )


def ranking(table, value, color, number):
    """Draws a bar for each name, longest first."""
    bars = alt.Chart(table).encode(
        x=alt.X(f"{value}:Q", axis=None, scale=alt.Scale(domain=[0, table[value].max() * 1.2 or 1])),  # Room for the labels
        y=alt.Y("name:N", sort=None, title=None, axis=alt.Axis(labelLimit=230, ticks=False, domain=False)),
    )
    labels = bars.mark_text(align="left", dx=5, fontSize=13).encode(text=alt.Text(f"{value}:Q", format=number))
    st.altair_chart((bars.mark_bar(color=color, size=16, cornerRadiusEnd=4) + labels).properties(height=32 * len(table)))
