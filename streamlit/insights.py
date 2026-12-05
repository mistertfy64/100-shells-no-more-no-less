import altair as alt
import pydeck as pdk
import streamlit as st
from common import BLUE, GROUPS, ORANGE, WEEKDAY, WEEKEND, background, bangkok_map, camera_name, hour_axis, hour_lines, load, rgb

GROUP_COLORS = dict(GROUPS.values())


def insight(title, text):
    """Adds one finding, and returns the column for its chart."""
    with st.container(border=True):
        words, chart = st.columns([2, 3], gap="large", vertical_alignment="center")
        words.subheader(title)
        words.markdown(text)
        return chart


incidents = load("analysis/incidents")
by_hour = incidents.set_index("hour_of_day")
change = by_hour.traffic_index - 1
busiest, worst = change.idxmax(), by_hour.incidents.idxmax()
weekend = load("analysis/weekday_weekend")
weekend_at_7 = weekend.set_index("hour_of_day").weekend_change[7]
motorcycles = load("analysis/motorcycles")
share = motorcycles.set_index("hour_of_day").motorcycle_share
cameras = load("analysis/camera_groups")
sizes = cameras.group.value_counts()

st.title("กรุงเทพฯ รถเยอะเมื่อไหร่ ที่ไหน")
st.caption("จากภาพกล้อง CCTV 100 ตัว วันที่ 25–31 สิงหาคม 2569 ข้อมูลรถใช้เฉพาะช่วง 06:00–17:59 ที่ฝนไม่ตก "
           "ไม่รวมช่วงค่ำ เพราะตอนมืดโมเดลนับรถได้ไม่ครบ")

chart = insight(
    f"กลางวันวันธรรมดา รถเยอะสุดตอน {busiest}:00 น.",
    f"มากกว่าค่าเฉลี่ย {change[busiest]:.0%} ส่วนช่วงเช้าที่ 07:00 น. มากกว่าค่าเฉลี่ย {change[7]:.0%}",
)
weekdays = change.dropna().rename("change").reset_index().assign(series=WEEKDAY)
chart.markdown("**รถในวันธรรมดา เทียบกับค่าเฉลี่ย**")
chart.altair_chart(hour_lines(weekdays, "change", {WEEKDAY: BLUE}).properties(height=260))

chart = insight(
    f"เช้าวันเสาร์-อาทิตย์รถน้อยลง {-weekend_at_7:.0%}",
    "ตอน 07:00 น. รถน้อยกว่าวันธรรมดามาก แต่ช่วง 11:00–12:59 น. แทบไม่ต่างกัน  \n"
    "ไม่มีข้อมูลหลัง 15:00 น. เพราะฝนตกทั้งสองวัน",
)
table = weekend.rename(columns={"weekday": WEEKDAY, "weekend": WEEKEND}).melt(
    "hour_of_day", [WEEKDAY, WEEKEND], "series", "change")
table["change"] -= 1
chart.markdown("**รถในแต่ละชั่วโมง เทียบกับค่าเฉลี่ย**")
chart.altair_chart(hour_lines(table, "change", {WEEKDAY: BLUE, WEEKEND: ORANGE}, last=14).properties(height=260))

chart = insight(
    "กล้องแบ่งได้ 3 กลุ่มตามเวลาที่รถเยอะ",
    "\n".join(f"- **{name}** {sizes[group]} กล้อง" for group, (name, _) in GROUPS.items())
    + "\n\nกลุ่มที่รถเยอะช่วงเช้าและบ่ายอยู่แถวโรงเรียนเตรียมอุดมฯ สวนจิตรลดา และแยกสามเสน "
    "อาจเป็นรถรับส่งนักเรียน แต่ยังไม่ได้ยืนยัน",
)
table = load("analysis/camera_group_hours")
table = table.assign(series=table.group.map(lambda group: GROUPS[group][0]), change=table.traffic_index - 1)
chart.markdown("**รถในวันธรรมดา เทียบกับค่าเฉลี่ยของแต่ละกล้อง**")
chart.altair_chart(hour_lines(table, "change", GROUP_COLORS).properties(height=260))
points = cameras[["longitude", "latitude"]].assign(
    color=cameras.group.map(lambda group: rgb(GROUPS[group][1])),
    name=camera_name(cameras.location),
    status=cameras.group.map(lambda group: GROUPS[group][0]),
)
chart.pydeck_chart(
    bangkok_map(
        [pdk.Layer("ScatterplotLayer", points, pickable=True, stroked=True, get_position=["longitude", "latitude"],
                   get_fill_color="color", get_line_color=rgb(background()), get_radius=7, radius_units="'pixels'",
                   get_line_width=1.5, line_width_units="'pixels'")],
        zoom=10.5,
    ),
    height=340,
)

chart = insight(
    f"อุบัติเหตุและรถเสียเยอะสุดตอน {worst}:00 น.",
    f"มี {by_hour.incidents[worst]} ครั้งใน 5 วันธรรมดา เป็นชั่วโมงเดียวกับที่รถเยอะสุดในช่วงกลางวัน "
    "แต่ยังบอกไม่ได้ว่าเป็นเพราะรถเยอะ เพราะชั่วโมงอื่นไม่ได้เพิ่มลดตามกัน",
)
chart.markdown("**จำนวนอุบัติเหตุและรถเสียที่แจ้งในวันธรรมดา**")
table = incidents.assign(hour=incidents.hour_of_day.map("{:02}:00".format))
chart.altair_chart(
    alt.Chart(table).mark_bar(size=14, cornerRadiusEnd=4).encode(
        x=hour_axis(-0.5, 23.5),
        y=alt.Y("incidents:Q", title=None, axis=alt.Axis(tickCount=5)),
        color=alt.condition(alt.datum.hour_of_day == int(worst), alt.value(ORANGE), alt.value("#f9c3a6")),
        tooltip=[alt.Tooltip("hour:N", title="เวลา"), alt.Tooltip("incidents:Q", title="ครั้ง")],
    ).properties(height=260)
)

chart = insight(
    "ช่วงเช้ามีสัดส่วนมอเตอร์ไซค์มากกว่าช่วงบ่าย",
    f"ตอน 08:00 น. มอเตอร์ไซค์เป็น {share[8]:.0%} ของรถทั้งหมด ส่วนตอน 13:00 น. เหลือ {share[13]:.0%}",
)
chart.markdown("**สัดส่วนมอเตอร์ไซค์ในวันธรรมดา**")
chart.altair_chart(
    hour_lines(motorcycles.assign(series=WEEKDAY), "motorcycle_share", {WEEKDAY: BLUE}, number=".0%").properties(height=260)
)
