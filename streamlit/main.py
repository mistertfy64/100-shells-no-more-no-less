import streamlit as st

st.set_page_config(page_title="จราจรกรุงเทพฯ จากกล้อง CCTV", layout="wide")
st.navigation(
    [
        st.Page("overview.py", title="ภาพรวม", icon=":material/bar_chart:", default=True),
        st.Page("traffic_map.py", title="แผนที่จราจร", icon=":material/map:"),
        st.Page("insights.py", title="Insights", icon=":material/insights:"),
    ],
    position="top",
).run()
