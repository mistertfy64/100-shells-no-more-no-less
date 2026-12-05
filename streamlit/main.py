import streamlit as st
from common import theme_toggle

st.set_page_config(page_title="จราจรกรุงเทพฯ จากกล้อง CCTV", layout="wide")
pages = [
    st.Page("overview.py", title="ภาพรวม", icon=":material/bar_chart:", default=True),
    st.Page("traffic_map.py", title="แผนที่จราจร", icon=":material/map:"),
    st.Page("insights.py", title="Insights", icon=":material/insights:"),
]
page = st.navigation(pages, position="top")
with st.container(horizontal=True, horizontal_alignment="right"):
    theme_toggle([page.url_path for page in pages])
page.run()
