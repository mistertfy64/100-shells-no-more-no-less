import json
import math
import time
from urllib.parse import quote

import altair as alt
import pandas as pd
import pydeck as pdk
import streamlit as st
from common import (
    BLUE, CLEAR, CROWDED, CROWDED_FROM, GREEN, HOURS, MEDIUM, ORANGE, RED, WEEKDAY, WEEKEND, YELLOW,
    background, bangkok_map, day_name, find_level, hour_lines, incident_roads, ink, is_dark, load, load_hours, ranking, rgb,
)

RAIN, NO_DATA = "ฝนตก", "ไม่มีภาพ"
RARELY, SOMETIMES, OFTEN = "แทบไม่แน่น", "แน่นบางช่วง", "แน่นเกินครึ่งของเวลา"
# Color and line width in pixels. The last ones are drawn on top, so crowded places stand out.
LEVELS = {
    NO_DATA: ("#b4b4b4", 2), RAIN: ("#4aa3ec", 3), CLEAR: (GREEN, 3), MEDIUM: (YELLOW, 4), CROWDED: (RED, 5),
    RARELY: (GREEN, 3), SOMETIMES: (YELLOW, 4), OFTEN: (RED, 5),
}
HEAT = [[255, 237, 160], [254, 204, 92], [253, 141, 60], [240, 59, 32], [189, 0, 38]]
WARNING = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="48" height="48" viewBox="0 0 24 24">'
    '<path d="M12 2 23 21H1z" fill="#191919" stroke="#fff" stroke-width="1.5"/>'
    '<path d="M11 9h2v6h-2zM11 16.5h2v2h-2z" fill="#fff"/></svg>'
)
DROP = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="48" height="48" viewBox="0 0 24 24">'
    '<path d="M12 2C9 7 5 10.5 5 14.5a7 7 0 0 0 14 0C19 10.5 15 7 12 2z" fill="#4aa3ec" stroke="#fff" stroke-width="1.5"/>'
    '<path d="M9 15a3 3 0 0 0 3 3" fill="none" stroke="#fff" stroke-width="1.5" stroke-linecap="round"/></svg>'
)


def road_layers(places, selected):
    """Draws the road at each place, colored by level. The tooltip shows status."""
    roads = load("gold/camera_roads").merge(cameras[["camera_id", "name"]]).merge(places)
    roads = roads.sort_values("level", key=lambda levels: levels.map(list(LEVELS).index))
    roads["path"] = roads.path.map(json.loads)
    # Streamlit fades every line after a click, but not outlines, so each road is the outline of a flat shape: there and back
    roads["outline"] = [path + path[::-1] for path in roads.path]
    roads["color"] = [[*rgb(LEVELS[level][0]), 110] for level in roads.level]
    roads["width"] = [LEVELS[level][1] for level in roads.level]

    def draw(table, name, color, width):
        return pdk.Layer("PolygonLayer", table[["outline", "color", "width"]], id=name, get_polygon="outline", filled=False,
                         stroked=True, get_line_color=color, get_line_width=width, line_width_units="'pixels'", line_joint_rounded=True)

    # Invisible and wide, so the roads are easy to click
    click = pdk.Layer("PathLayer", roads[["name", "status", "path"]], id="places", pickable=True, opacity=0, get_path="path",
                      get_width=20, width_units="'pixels'")
    return [draw(roads[roads.name == selected], "selected", ink(), "width + 5"), draw(roads, "roads", "color", "width"), click]


def camera_layers():
    """Draws each camera, and a cone where it points if that is known."""
    cones = cameras.dropna(subset="facing")
    # 350 m long and 50 degrees wide
    cones = pd.DataFrame({"cone": [
        [[x, y]] + [[x + 350 * math.sin(math.radians(facing + turn)) / 107_800, y + 350 * math.cos(math.radians(facing + turn)) / 111_000]
                    for turn in range(-25, 26, 10)]
        for x, y, facing in zip(cones.longitude, cones.latitude, cones.facing)
    ]})
    return [
        pdk.Layer("PolygonLayer", cones, id="cones", get_polygon="cone", get_fill_color=[*ink(), 90], stroked=False),
        pdk.Layer("ScatterplotLayer", cameras[["longitude", "latitude"]], id="cameras", get_position=["longitude", "latitude"],
                  get_fill_color=ink(), get_radius=3, radius_units="'pixels'"),
    ]


def incident_layer(incidents):
    table = incidents[["longitude", "latitude"]].copy()
    icon = {"url": f"data:image/svg+xml;charset=utf-8,{quote(WARNING)}", "width": 48, "height": 48}
    table["icon"] = [icon] * len(table)
    table["name"] = incidents.title
    table["status"] = incidents.started_at.dt.strftime("แจ้งเวลา %H:%M น.")
    return pdk.Layer("IconLayer", table, id="incidents", pickable=True, get_position=["longitude", "latitude"],
                     get_icon="icon", get_size=20)


def rain_layer(rainy):
    """Draws a small drop above each place where it rained in the hour, so the road's color still shows."""
    table = rainy.merge(cameras[["camera_id", "longitude", "latitude"]]).groupby("name").agg(
        longitude=("longitude", "mean"), latitude=("latitude", "mean"), rain_mm=("rain_mm", "max")).reset_index()
    # The bottom of the drop sits on the place
    icon = {"url": f"data:image/svg+xml;charset=utf-8,{quote(DROP)}", "width": 48, "height": 48, "anchorY": 52}
    table["icon"] = [icon] * len(table)
    table["status"] = table.rain_mm.map("ฝนตก {:.1f} มม. กล้องอาจนับรถได้น้อยกว่าจริง".format)
    return pdk.Layer("IconLayer", table[["name", "status", "icon", "longitude", "latitude"]], id="rain", pickable=True,
                     get_position=["longitude", "latitude"], get_icon="icon", get_size=15)


def legend(levels, extra=""):
    lines = "".join(
        f'<span><span style="display:inline-block;width:24px;height:{LEVELS[level][1]}px;'
        f'border-radius:4px;vertical-align:middle;background:{LEVELS[level][0]}"></span> {level}</span>'
        for level in levels
    )
    st.html(f'<div style="display:flex;flex-wrap:wrap;gap:4px 24px;font-size:15px">{lines}<span>{extra}</span></div>')


def show_place(name, cameras, hours):
    here = cameras[cameras.name == name]
    st.subheader(name)
    st.markdown(f"{' / '.join(here.road_name.unique())}, กล้อง {len(here)} ตัว")
    own = hours[(hours.name == name) & (hours.rain_mm == 0)]
    table = own.groupby(["is_weekend", "hour_of_day"]).queued.mean().reset_index()
    table["series"] = table.is_weekend.map({False: WEEKDAY, True: WEEKEND})
    st.markdown("**จำนวนรถที่อยู่ชิดกันในภาพ**")
    lines = hour_lines(table, "queued", {WEEKDAY: BLUE, WEEKEND: ORANGE}, number=".0f")
    st.altair_chart(lines.properties(height=260))
    st.caption(f"ต่ำกว่า 6 คันคือโล่ง {CROWDED_FROM} คันขึ้นไปคือแน่น ไม่รวมชั่วโมงที่ฝนตก กดที่ว่างบนแผนที่เพื่อยกเลิกการเลือก")


def choose_time(chart):
    """Changes the day and hour to the clicked cell."""
    cell = st.session_state[chart].selection.cell
    if cell:
        st.session_state.day = pd.Timestamp(cell[0]["date"]).date()
        st.session_state.hour = int(cell[0]["hour_of_day"])
        # A new key clears the click, so the same cell can be clicked again later
        st.session_state.clicks = st.session_state.get("clicks", 0) + 1


def show_city(places, hours, day, hour):
    crowded = places[places.level == CROWDED].sort_values("queued", ascending=False)
    st.subheader(f"ถนนแน่น {len(crowded)} จุด จาก {places.queued.count()} จุด")

    crowded_cameras = (hours.queued >= CROWDED_FROM).where(hours.rain_mm == 0).astype(float)
    table = crowded_cameras.groupby([hours.hour_start.dt.date.rename("day"), hours.hour_of_day]).agg(["mean", "count"])
    days = table.index.unique("day")
    table = table.reindex(pd.MultiIndex.from_product([days, HOURS], names=["day", "hour_of_day"])).reset_index()
    # An hour is shown as rain when fewer than 50 cameras, about half, were dry
    table["rain"] = table["count"] < 50
    table["missing"] = table["count"].isna()
    table["label"] = table["mean"].map("{:.0%}".format).mask(table.rain, RAIN).mask(table.missing, NO_DATA)
    table["mean"] = table["mean"].fillna(0)
    table["time"] = table.hour_of_day.map("{:02}:00".format)
    table["chosen"] = (table.day == day) & (table.hour_of_day == hour)
    table["date"] = table.day.astype(str)
    table["day"] = table.day.map(day_name)
    table = table.sort_values("chosen")  # The chosen cell is drawn last, so its outline is on top

    colors = alt.Scale(domain=[0, 0.15, 0.3], range=[LEVELS[name][0] for name in (CLEAR, MEDIUM, CROWDED)], clamp=True)
    cells = alt.Chart(table).mark_rect(strokeWidth=2, cursor="pointer").encode(
        x=alt.X("time:O", title=None, scale=alt.Scale(domain=[f"{hour:02}:00" for hour in HOURS]),
                axis=alt.Axis(values=["06:00", "09:00", "12:00", "15:00"], labelAngle=0)),
        y=alt.Y("day:O", title=None, scale=alt.Scale(domain=[day_name(day) for day in days])),
        color=alt.condition("datum.rain", alt.value(LEVELS[RAIN][0]), alt.Color("mean:Q", scale=colors, legend=None)),
        fillOpacity=alt.condition("datum.missing", alt.value(0), alt.value(1)),
        stroke=alt.condition("datum.chosen", alt.value("rgb({}, {}, {})".format(*ink())), alt.value(background())),
        tooltip=[alt.Tooltip("day:O", title="วัน"), alt.Tooltip("time:O", title="เวลา"),
                 alt.Tooltip("label:N", title="กล้องที่ถนนแน่น")],
    ).add_params(alt.selection_point("cell", fields=["date", "hour_of_day"]))
    st.markdown("**ช่วงไหนถนนแน่นหลายจุด**")
    # The key stays the same while playing, so the chart only moves the outline
    chart = f"times-{st.session_state.get('clicks', 0)}"
    st.altair_chart(cells.properties(height=260), key=chart, on_select=lambda: choose_time(chart))
    st.caption("กดที่ช่องเพื่อดูช่วงเวลานั้นบนแผนที่ ยิ่งแดงยิ่งแน่นหลายจุด สีฟ้าคือฝนตก ช่องว่างคือไม่มีภาพ")
    st.markdown("แน่นที่สุด: " + (", ".join(f"**{name}**" for name in crowded.name[:3]) or "ไม่มี"))
    st.info("กดที่เส้นบนแผนที่เพื่อดูรายละเอียด", icon=":material/touch_app:")


def play_or_pause():
    """Starts or stops moving the map one hour at a time. It starts again from the morning at the end of the day."""
    st.session_state.playing = not st.session_state.get("playing", False)
    if st.session_state.playing and st.session_state.hour == HOURS[-1]:
        st.session_state.hour = HOURS[0]


def remember_choices(days):
    """The map's mode, day and hour are kept in the address, so they stay after the page reloads, like on a theme change."""
    saved = st.query_params
    if "mode" not in st.session_state and saved.get("mode") in ADDRESS.values():
        st.session_state.mode = {code: mode for mode, code in ADDRESS.items()}[saved["mode"]]
    if "day" not in st.session_state and saved.get("day") in map(str, days):
        st.session_state.day = pd.Timestamp(saved["day"]).date()
    if "hour" not in st.session_state and saved.get("hour", "").isdigit() and int(saved["hour"]) in HOURS:
        st.session_state.hour = int(saved["hour"])
    st.session_state.setdefault("mode", NOW)


@st.fragment
def show_map(mode, show_cameras):
    """Everything under the mode. Only this part runs again when the time changes, so the rest of the page stays still."""
    places = pd.DataFrame(index=sorted(cameras.name.unique())).rename_axis("name")
    if mode == NOW:
        day_column, hour_column = st.columns([3, 2], gap="large", vertical_alignment="bottom")
        # Streamlit forgets a widget's value while it is not shown, so the last day and hour are kept apart too
        st.session_state.setdefault("day", st.session_state.get("last_day", days[0]))
        st.session_state.setdefault("hour", st.session_state.get("last_hour", HOURS[-1]))
        if st.session_state.pop("next_hour", False) and st.session_state.get("playing"):
            st.session_state.hour += 1
            st.session_state.playing = st.session_state.hour < HOURS[-1]
        day = day_column.segmented_control("วันที่ (สิงหาคม 2569)", days, required=True, format_func=day_name, key="day")
        with hour_column.container(horizontal=True, vertical_alignment="center"):
            playing = st.session_state.get("playing", False)
            st.button("หยุด" if playing else "เล่น", icon=":material/pause:" if playing else ":material/play_arrow:",
                      on_click=play_or_pause, help="เลื่อนเวลาไปทีละชั่วโมงจนจบวัน")
            hour = st.select_slider("เวลา", HOURS, label_visibility="collapsed", format_func=lambda hour: f"{hour:02}:00", key="hour")
        st.session_state.last_day, st.session_state.last_hour = day, hour
        st.query_params.update(mode=ADDRESS[mode], day=str(day), hour=str(hour))
        moment = pd.Timestamp(day) + pd.Timedelta(hours=hour)
        now = hours[hours.hour_start == moment]
        # Rain on the lens can hide vehicles, so rainy places are marked with a drop
        places["queued"] = now.groupby("name").queued.mean()
        rainy = now[now.rain_mm > 0]
        places["level"] = [find_level(queued) if pd.notna(queued) else NO_DATA for queued in places.queued]
        places["status"] = places.level.mask(places.index.isin(rainy.name), places.level + " (ฝนตก)")
    else:
        st.query_params.clear()
        st.query_params.mode = ADDRESS[mode]
    if mode == WEEK:
        weekdays = hours[~hours.is_weekend & (hours.rain_mm == 0)]
        by_hour = weekdays.groupby(["name", "hour_start"]).queued.mean()
        places["share"] = (by_hour >= CROWDED_FROM).groupby("name").mean()
        places["level"] = [RARELY if share < 0.1 else SOMETIMES if share < 0.5 else OFTEN for share in places.share]
        places["status"] = places.share.map("แน่น {:.0%} ของเวลา".format)
    places = places.reset_index()

    selection = st.session_state.get("map", {}).get("selection", {}).get("objects", {}).get("places")
    selected = selection[0]["name"] if selection and mode != INCIDENTS else None

    left, right = st.columns([3, 2], gap="large")
    with left:
        if mode == INCIDENTS:
            points = incidents[["title", "longitude", "latitude"]].rename(columns={"title": "name"})
            points["status"] = incidents.started_at.dt.strftime("%d/%m เวลา %H:%M น.")
            heat = pdk.Layer("HeatmapLayer", points, get_position=["longitude", "latitude"], radius_pixels=80, color_range=HEAT,
                             threshold=0.15, opacity=0.7)
            dots = pdk.Layer("ScatterplotLayer", points, pickable=True, get_position=["longitude", "latitude"],
                             get_fill_color=[255, 225, 210, 170] if is_dark() else [60, 30, 30, 150], get_radius=2.5,
                             radius_units="'pixels'")
            st.pydeck_chart(bangkok_map([heat, dots], zoom=10.3), height=520)
            st.caption("ยิ่งแดงยิ่งเกิดใกล้กันหลายครั้ง แต่ละจุดคือหนึ่งเหตุการณ์ที่แจ้งใน Longdo วันที่ 25–31 สิงหาคม 2569")
        else:
            layers = road_layers(places, selected)
            if show_cameras:
                layers += camera_layers()
            if mode == NOW:
                layers += [rain_layer(rainy), incident_layer(incidents[incidents.started_at.dt.floor("h") == moment])]
            st.pydeck_chart(bangkok_map(layers, zoom=11), height=520, on_select="rerun", key="map")
            if mode == NOW:
                legend([CROWDED, MEDIUM, CLEAR, NO_DATA], "💧 ฝนตก &nbsp; ▲ อุบัติเหตุหรือรถเสีย")
            else:
                legend([OFTEN, SOMETIMES, RARELY])
            st.caption("เส้นคือถนนที่กล้องอยู่ ไม่เกิน 400 เมตรจากกล้อง ดูจากจำนวนรถที่อยู่ชิดกันในภาพ ซึ่งอาจเป็นรถติดไฟแดง"
                       + (" ช่วงที่ฝนตก กล้องอาจนับรถได้น้อยกว่าจริง" if mode == NOW else ""))

    with right:
        if selected:
            show_place(selected, cameras, hours)
        elif mode == NOW:
            show_city(places, hours, day, hour)
        elif mode == WEEK:
            st.subheader(f"{(places.level == OFTEN).sum()} จุดแน่นเกินครึ่งของเวลา")
            st.markdown("**10 จุดที่ถนนแน่นบ่อยที่สุดในวันธรรมดา**")
            ranking(places.nlargest(10, "share"), "share", RED, ".0%")
            st.caption("สัดส่วนของชั่วโมงที่ถนนแน่น ช่วง 06:00–17:59 น. ที่ฝนไม่ตก")
        else:
            roads = incident_roads(incidents)
            st.subheader(f"เกิดเหตุ {len(incidents)} ครั้งใน 7 วัน")
            st.markdown("**ถนนที่เกิดเหตุบ่อยที่สุด (ครั้ง)**")
            ranking(roads.value_counts().head(10).rename_axis("name").reset_index(name="times"), "times", "#f03b20", "d")
            st.caption("เฉพาะเหตุที่ระบุชื่อถนน ถนนที่ยาวกว่ามักเกิดเหตุบ่อยกว่า")

    if mode == NOW and st.session_state.get("playing"):
        time.sleep(1)
        st.session_state.next_hour = True
        st.rerun(scope="fragment")


cameras, hours = load_hours()
incidents = load("gold/incidents", ["started_at"])
days = sorted(hours.hour_start.dt.date.unique())
NOW, WEEK, INCIDENTS = MODES = "แน่นตอนไหน", "แน่นบ่อย", "อุบัติเหตุและรถเสีย"
ADDRESS = dict(zip(MODES, ["now", "week", "incidents"]))
remember_choices(days)

# Streamlit fades what is being updated. The map updates every second while playing, so the fade would flicker.
st.html('<style>[data-stale="true"] {opacity: 1 !important; transition: none !important}</style>')
st.title("แผนที่จราจรกรุงเทพฯ")
with st.container(horizontal=True, vertical_alignment="center", gap="large"):
    mode = st.segmented_control("แผนที่", MODES, required=True, label_visibility="collapsed", key="mode")
    show_cameras = mode != INCIDENTS and st.toggle("แสดงกล้อง", help="กรวยคือทิศที่กล้องหันโดยประมาณ กล้องที่ไม่มีกรวยคือไม่ทราบทิศ")
if mode != NOW:
    st.session_state.playing = False
show_map(mode, show_cameras)
