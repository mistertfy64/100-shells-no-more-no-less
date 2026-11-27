import streamlit as st
from datetime import date, timedelta
import numpy as np
import pandas as pd


def get_car_amounts(path: str):
    data = pd.read_csv(path)
    return data


@st.fragment(run_every=2)
def render_charts(path: str):
    car_amounts = get_car_amounts(path)
    st.line_chart(car_amounts, x="time")


st.title("Test App")


selected_day = st.slider(
    "Date",
    min_value=date(2026, 8, 25),
    max_value=date(2026, 8, 31),
    value=date(2026, 8, 25),
    step=timedelta(days=1),
    format="YYYY-MM-DD",
)

render_charts(f"output/cars-{selected_day.strftime('%Y%m%d')}.csv")
