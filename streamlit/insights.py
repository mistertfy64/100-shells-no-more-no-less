import pydeck as pdk
import streamlit as st
from common import BLUE, ORANGE, RED, WEEKDAY, WEEKEND, background, bangkok_map, camera_name, hour_lines, load, ranking, rgb

# The same lines as scripts/analyze.py
OFTEN = 0.5
CLEARLY_BUSIER = 0.1
GRAY = "#9a9a9a"


def insight(title, text):
    """Adds one finding, and returns the column for its chart."""
    with st.container(border=True):
        words, chart = st.columns([2, 3], gap="large", vertical_alignment="center")
        words.subheader(title)
        words.markdown(text)
        return chart


def place(table):
    """Camera name and road, so that two cameras at one junction can be told apart"""
    return camera_name(table.location) + " (" + table.road_name.str.replace("ถนน", "") + ")"


bottlenecks = load("analysis/bottlenecks").assign(name=place)
often = bottlenecks[bottlenecks.crowded_share >= OFTEN]
never = (bottlenecks.crowded_share == 0).sum()
weekend_places = load("analysis/weekend_places").assign(name=place)
busier = weekend_places[weekend_places.weekend_change >= CLEARLY_BUSIER]
trucks = load("analysis/trucks").set_index("hour_of_day").truck_share
weekend = load("analysis/weekday_weekend")

st.title("กรุงเทพฯ รถเยอะเมื่อไหร่ ที่ไหน")
st.caption("จากภาพกล้อง CCTV 100 ตัว วันที่ 25–31 สิงหาคม 2569 ข้อมูลรถใช้เฉพาะช่วง 06:00–18:59 ที่ฝนตกไม่ถึง 1 มม. "
           "ไม่รวมช่วงค่ำ เพราะตอนมืดโมเดลนับรถได้ไม่ครบ")

chart = insight(
    f"รถติดกระจุกอยู่ {len(often)} จุด และติดทั้งวัน",
    f"ในวันธรรมดา {len(often)} จาก {len(bottlenecks)} จุดมีรถต่อคิวเกินครึ่งของชั่วโมงกลางวัน "
    f"ทุกจุดยังแน่นตอน 11:00–14:59 ด้วย ไม่ใช่แค่ชั่วโมงเร่งด่วน ส่วนอีก {never} จุดไม่เคยแน่นเลย\n\n"
    "**นำไปใช้:** ปัญหาอยู่ที่ไม่กี่จุด การปรับรอบไฟหรือส่งเจ้าหน้าที่ไปที่จุดเหล่านี้คุ้มกว่าแก้ทั้งเมือง\n\n"
    "จุดส่วนใหญ่เป็นทางแยก รถที่ต่อคิวจึงรวมรถรอไฟแดงด้วย",
)
with chart:
    st.markdown("**สัดส่วนชั่วโมงที่แน่น ในวันธรรมดา 06:00–18:59**")
    ranking(often[["name", "crowded_share"]], "crowded_share", RED, ".0%")
    points = bottlenecks.assign(
        color=[rgb(RED if share >= OFTEN else GRAY) for share in bottlenecks.crowded_share],
        radius=[8 if share >= OFTEN else 4 for share in bottlenecks.crowded_share],
        status=bottlenecks.crowded_share.map("แน่น {:.0%} ของชั่วโมง".format),
    )
    st.pydeck_chart(
        bangkok_map(
            [pdk.Layer("ScatterplotLayer", points, pickable=True, stroked=True, get_position=["longitude", "latitude"],
                       get_fill_color="color", get_line_color=rgb(background()), get_radius="radius",
                       radius_units="'pixels'", get_line_width=1.5, line_width_units="'pixels'")],
            zoom=11,
        ),
        height=340,
    )

chart = insight(
    "วันหยุดไม่ได้โล่งทุกที่",
    f"ช่วง 11:00–14:59 มี {(weekend_places.weekend_change > 0).sum()} จาก {len(weekend_places)} จุด "
    f"ที่วันเสาร์-อาทิตย์รถเยอะกว่าวันธรรมดา และ {len(busier)} จุดเยอะกว่าตั้งแต่ {CLEARLY_BUSIER:.0%} ขึ้นไป "
    "เช่น หน้าสวนจตุจักร ซึ่งน่าจะมาจากตลาดนัดวันหยุด และถนนพระอาทิตย์ใกล้ถนนข้าวสาร\n\n"
    "**นำไปใช้:** ถ้าจะปิดถนนซ่อมในวันหยุด ควรเลี่ยงย่านตลาดและย่านท่องเที่ยว\n\n"
    "มีวันหยุดแค่ 2 วัน จุดที่ต่างกันน้อยอาจเป็นความบังเอิญ จึงแสดงเฉพาะจุดที่ต่างกันตั้งแต่ 10%",
)
with chart:
    st.markdown("**รถช่วง 11:00–14:59 วันเสาร์-อาทิตย์ เทียบกับวันธรรมดา**")
    ranking(busier[["name", "weekend_change"]], "weekend_change", ORANGE, "+.0%")

chart = insight(
    "รถบรรทุกเลี่ยงชั่วโมงเร่งด่วน แล้วไปอยู่ช่วงกลางวัน",
    f"ในวันธรรมดา รถบรรทุกเป็น {trucks[7]:.0%} ของรถทั้งหมดตอน 07:00 และ {trucks[17]:.0%} ตอน 17:00 "
    f"แต่ช่วงกลางวันขึ้นไปถึง {trucks[10]:.0%} ประมาณ 2 เท่า\n\n"
    "**นำไปใช้:** ถ้าจะลดผลกระทบจากรถบรรทุก เช่น ถนนชำรุดหรือฝุ่น ต้องดูช่วงกลางวัน ไม่ใช่ชั่วโมงเร่งด่วน\n\n"
    "โมเดลนับรถกระบะหรือรถ SUV เป็นรถบรรทุกบ้าง แต่ไม่น่าจะทำให้สัดส่วนเปลี่ยนตามเวลาได้ขนาดนี้",
)
chart.markdown("**สัดส่วนรถบรรทุกในวันธรรมดา**")
chart.altair_chart(
    hour_lines(trucks.rename("share").reset_index().assign(series=WEEKDAY), "share", {WEEKDAY: BLUE}, number=".0%")
    .properties(height=260)
)

chart = insight(
    "ข้อมูลตรงกับที่ทุกคนรู้",
    f"วันธรรมดารถเยอะตอนเช้าและเย็น และเช้าวันหยุดรถน้อยกว่าวันธรรมดา {-weekend.set_index('hour_of_day').weekend_change[7]:.0%} "
    "ผลที่ตรงกับเรื่องที่รู้กันอยู่แล้ว แสดงว่าการนับรถจากภาพเชื่อถือได้ จึงใช้หาเรื่องที่ไม่มีใครรู้ข้างบนได้\n\n"
    "ไม่มีจุดตอน 15:00 เพราะฝนตกที่กล้องส่วนใหญ่ทั้งสองวันหยุด",
)
table = weekend.rename(columns={"weekday": WEEKDAY, "weekend": WEEKEND}).melt(
    "hour_of_day", [WEEKDAY, WEEKEND], "series", "change")
table["change"] -= 1
chart.markdown("**รถในแต่ละชั่วโมง เทียบกับค่าเฉลี่ยของแต่ละกล้อง**")
chart.altair_chart(hour_lines(table, "change", {WEEKDAY: BLUE, WEEKEND: ORANGE}).properties(height=260))
