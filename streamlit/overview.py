import altair as alt
import streamlit as st
from common import (
    BLUE, CLEAR, CROWDED, CROWDED_FROM, GREEN, HOURS, MEDIUM, ORANGE, RED, WEEKDAY, WEEKEND, YELLOW,
    background, day_name, find_level, hour_lines, incident_roads, load, load_hours, ranking,
)

cameras, hours = load_hours()
incidents = load("gold/incidents", ["started_at"])

st.title("ภาพรวมจราจรกรุงเทพฯ")
day_filter, road_filter = st.columns([3, 2], gap="large")
days = day_filter.pills("วันที่ในเดือนสิงหาคม 2569 (ไม่เลือกคือทุกวัน)", sorted(hours.hour_start.dt.date.unique()),
                        selection_mode="multi", format_func=day_name)
roads = road_filter.multiselect("ถนน", sorted(cameras.road_name.unique()), placeholder="ทุกถนน")

hours = hours[hours.rain_mm == 0]
if days:
    hours = hours[hours.hour_start.dt.date.isin(days)]
    incidents = incidents[incidents.started_at.dt.date.isin(days)]
if roads:
    hours = hours[hours.road_name.isin(roads)]
    incidents = incidents[incident_roads(incidents).isin(roads)]
if hours.empty:
    st.info("ไม่มีข้อมูล เพราะฝนตกหรือไม่มีภาพ ลองเลือกวันหรือถนนอื่น")
    st.stop()

# Leave out hours when it rained at more than a quarter of the cameras
traffic = hours.groupby(["is_weekend", "hour_of_day"]).agg(index=("traffic_index", "mean"), cameras=("camera_id", "nunique")).reset_index()
traffic = traffic[traffic.cameras >= 0.75 * hours.camera_id.nunique()]
traffic["change"] = traffic["index"] - 1
traffic["series"] = traffic.is_weekend.map({False: WEEKDAY, True: WEEKEND})
hours["crowded"] = hours.queued >= CROWDED_FROM

busiest, crowded, reported = st.columns(3)
if len(traffic):
    peak = traffic.loc[traffic.change.idxmax()]
    busiest.metric(f"ช่วงกลางวันที่รถเยอะสุด ({peak.series})", f"{peak.hour_of_day:02}:00 น.", border=True)
crowded.metric("ถนนแน่น", f"{hours.crowded.mean():.0%} ของเวลา", border=True)
reported.metric("อุบัติเหตุและรถเสีย", f"{len(incidents)} ครั้ง", border=True)

left, right = st.columns([3, 2], gap="large")
with left:
    st.subheader("รถเยอะช่วงไหน")
    colors = {name: color for name, color in {WEEKDAY: BLUE, WEEKEND: ORANGE}.items() if name in set(traffic.series)}
    st.altair_chart(hour_lines(traffic, "change", colors).properties(height=320))
    st.caption("จำนวนรถเทียบกับค่าเฉลี่ยช่วง 06:00–17:59 ของแต่ละกล้อง ไม่รวมชั่วโมงที่ฝนตก "
               "และช่วงค่ำ เพราะตอนมืดโมเดลนับรถได้ไม่ครบ")
with right:
    st.subheader("ถนนไหนแน่นบ่อยที่สุด")
    by_road = hours.groupby("road_name").crowded.mean().nlargest(8)
    ranking(by_road.rename_axis("name").reset_index(name="share"), "share", RED, ".0%")
    st.caption("สัดส่วนของเวลาที่ถนนแน่น บางถนนมีกล้องตัวเดียว")

st.subheader("แต่ละจุดแน่นช่วงกี่โมง")
top = hours.groupby("name").queued.mean().nlargest(12).index
cells = hours[hours.name.isin(top)].groupby(["name", "hour_of_day"]).queued.mean().reset_index()
cells["level"] = cells.queued.map(find_level)
cells["time"] = cells.hour_of_day.map("{:02}:00".format)
st.altair_chart(
    alt.Chart(cells).mark_rect(stroke=background(), strokeWidth=2).encode(
        x=alt.X("time:O", title=None, scale=alt.Scale(domain=[f"{hour:02}:00" for hour in HOURS]), axis=alt.Axis(labelAngle=0)),
        y=alt.Y("name:O", title=None, scale=alt.Scale(domain=list(top)), axis=alt.Axis(labelLimit=260)),
        color=alt.Color("level:N", title=None, legend=alt.Legend(orient="top"),
                        scale=alt.Scale(domain=[CROWDED, MEDIUM, CLEAR], range=[RED, YELLOW, GREEN])),
        tooltip=[alt.Tooltip("name:N", title="จุด"), alt.Tooltip("time:O", title="เวลา"), alt.Tooltip("level:N", title="ถนน")],
    ).properties(height=60 + 30 * len(top))
)
st.caption("12 จุดที่แน่นที่สุด ดูจากจำนวนรถที่อยู่ชิดกันในภาพ จุดที่แน่นอาจเป็นรถติดไฟแดง")
