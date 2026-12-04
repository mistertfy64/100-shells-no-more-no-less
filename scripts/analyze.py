# /// script
# requires-python = ">=3.12"
# dependencies = ["matplotlib", "pandas", "scikit-learn"]
# ///
"""
Finds traffic patterns in data/gold/, and saves tables and charts in data/analysis/

  camera_groups     cameras grouped by the hours they are busy on weekdays
  weekday_weekend   how busy each hour is on weekdays and at weekends
  incidents         when accidents and breakdowns happen on weekdays, next to traffic
  motorcycles       share of vehicles that are motorcycles in each weekday hour

Run from the repository root. Traffic only includes hours before 18:00 without rain,
because the model misses more vehicles at night and through a wet lens.
"""

from pathlib import Path

import matplotlib
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MultipleLocator

OUTPUT = Path("data/analysis")
GROUPS = 3
GROUP_COLORS = {"Morning peak": "#257de0", "Evening peak": "#f47230", "Morning and afternoon peaks": "#00b894"}
INK, MUTED, GRID = "#191919", "#666666", "#e7e7e7"

plt.rcParams.update({
    "figure.dpi": 200, "figure.constrained_layout.use": True, "font.size": 11,
    "text.color": INK, "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED,
    "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False, "axes.edgecolor": "#c2c2c2",
    "axes.grid": True, "axes.grid.axis": "y", "axes.axisbelow": True, "grid.color": GRID,
    "xtick.major.size": 0, "ytick.major.size": 0, "axes.titlelocation": "left",
})


def save(table, name):
    table.to_csv(OUTPUT / f"{name}.csv", index=False)


def save_chart(figure, name):
    figure.savefig(OUTPUT / f"{name}.png")
    plt.close(figure)


def hour_axis(axes):
    axes.set_xticks([6, 9, 12, 15], ["06:00", "09:00", "12:00", "15:00"])


def daily_shape(hours):
    """One row per camera: vehicles in each hour, divided by the camera's average. Shows when it is busy, not how busy."""
    shape = hours.pivot_table(index="camera_id", columns="hour_of_day", values="vehicles")
    return shape.div(shape.mean(axis=1), axis=0).dropna()


def cluster(shape, groups):
    return KMeans(groups, n_init=50, random_state=0).fit(shape)


def group_cameras(hours, cameras):
    weekdays = hours[~hours.is_weekend]
    shape = daily_shape(weekdays)

    # A good number of groups separates the cameras well, and gives the same answer on other days
    dates = weekdays.hour_start.dt.date
    in_first_half = dates.isin(sorted(dates.unique())[::2])
    first, second = daily_shape(weekdays[in_first_half]), daily_shape(weekdays[~in_first_half])
    both = first.index.intersection(second.index)
    choices = []
    for groups in range(2, 7):
        model = cluster(first.loc[both], groups)
        choices.append({
            "groups": groups,
            "separation": silhouette_score(shape, cluster(shape, groups).labels_),
            "same_group_on_other_days": (model.labels_ == model.predict(second.loc[both])).mean(),
        })
    choices = pd.DataFrame(choices)
    save(choices, "group_count_choices")
    print(choices.round(2).to_string(index=False))

    model = cluster(shape, GROUPS)
    centers = pd.DataFrame(model.cluster_centers_, columns=shape.columns)
    two_peaks = centers[7].idxmax()
    evening = centers[17].drop(two_peaks).idxmax()
    names = {two_peaks: "Morning and afternoon peaks", evening: "Evening peak"}
    group = pd.Series(model.labels_, index=shape.index, name="group").map(names).fillna("Morning peak")

    save(cameras.merge(group, on="camera_id")[["camera_id", "location", "latitude", "longitude", "road_name", "group"]],
         "camera_groups")
    profiles = shape.groupby(group).mean()
    save(profiles.reset_index().melt("group", var_name="hour_of_day", value_name="traffic_index"), "camera_group_hours")

    figure, panels = plt.subplots(1, GROUPS, figsize=(12, 4.2), sharey=True)
    for axes, (name, color) in zip(panels, GROUP_COLORS.items()):
        members = shape[group == name]
        axes.plot(members.T, color="#c2c2c2", linewidth=0.6, alpha=0.6)
        axes.plot(profiles.loc[name], color=color, linewidth=2.5)
        axes.set_title(f"{name} ({len(members)} cameras)", fontsize=12)
        hour_axis(axes)
    panels[0].set_ylabel("Vehicles (1 = camera's daytime average)")
    figure.suptitle("When cameras are busy on weekdays", x=0.01, ha="left", fontsize=15, fontweight="bold")
    save_chart(figure, "camera_groups")
    print(group.value_counts().to_string())


def compare_weekend(hours):
    by_camera = hours.groupby(["camera_id", "hour_of_day", "is_weekend"]).traffic_index.mean().unstack().dropna()
    by_camera.columns = ["weekday", "weekend"]
    table = by_camera.groupby("hour_of_day").mean()
    table["weekend_change"] = table.weekend / table.weekday - 1
    table["cameras"] = by_camera.groupby("hour_of_day").size()
    # It rained at most cameras on both weekend afternoons
    table = table[table.cameras >= 75]
    save(table.reset_index(), "weekday_weekend")

    figure, axes = plt.subplots(figsize=(9, 4.8))
    for name, color in {"weekday": "#257de0", "weekend": "#f47230"}.items():
        axes.plot(table[name], color=color, linewidth=2.5, label=name.capitalize())
    axes.set_ylim(0)
    hours_shown = [hour for hour in (6, 8, 10, 12, 14, 16) if hour in table.index]
    axes.set_xticks(hours_shown, [f"{hour:02}:00" for hour in hours_shown])
    axes.set_xlabel("Later hours are left out, because it rained on both weekend days")
    axes.set_ylabel("Vehicles (1 = camera's daytime average)")
    axes.legend(frameon=False, loc="lower right", ncols=2)
    axes.set_title("Traffic by hour, weekdays and weekends", fontsize=15, fontweight="bold", pad=12)
    save_chart(figure, "weekday_weekend")
    print(table.round(2).to_string())


def compare_incidents(hours, incidents):
    weekdays = incidents[~incidents.is_weekend]
    table = weekdays.groupby("hour_of_day").size().reindex(range(24), fill_value=0).rename("incidents").to_frame()
    by_camera = hours[~hours.is_weekend].groupby(["camera_id", "hour_of_day"]).traffic_index.mean()
    table["traffic_index"] = by_camera.groupby("hour_of_day").mean()
    save(table.reset_index(), "incidents")

    figure, (top, bottom) = plt.subplots(2, 1, figsize=(9, 6), sharex=True)
    top.plot(table.traffic_index, color="#257de0", linewidth=2.5)
    top.set_ylim(0)
    top.set_title("Vehicles (1 = camera's daytime average)", fontsize=11, color=MUTED)
    busiest = table.incidents.idxmax()
    bottom.bar(table.index, table.incidents, width=0.6, color=["#f47230" if hour == busiest else "#f9c3a6" for hour in table.index])
    bottom.annotate(str(table.incidents[busiest]), (busiest, table.incidents[busiest]), xytext=(0, 3),
                    textcoords="offset points", ha="center")
    bottom.set_title("Accidents and breakdowns reported, 5 weekdays", fontsize=11, color=MUTED)
    bottom.set_xticks(range(0, 24, 3), [f"{hour:02}:00" for hour in range(0, 24, 3)])
    figure.suptitle("Weekday incidents and traffic by hour", x=0.01, ha="left", fontsize=15, fontweight="bold")
    save_chart(figure, "incidents")
    print(table.round(2).T.to_string())


def compare_motorcycles(hours):
    weekdays = hours[~hours.is_weekend]
    totals = weekdays.groupby(["camera_id", "hour_of_day"])[["motorcycle", "vehicles"]].sum()
    share = (totals.motorcycle / totals.vehicles).unstack()
    table = share.mean().rename("motorcycle_share").to_frame()
    save(table.reset_index(), "motorcycles")

    figure, axes = plt.subplots(figsize=(9, 4.8))
    axes.plot(table.motorcycle_share * 100, color="#257de0", linewidth=2.5)
    axes.set_ylim(0)
    axes.yaxis.set_major_locator(MultipleLocator(5))
    axes.yaxis.set_major_formatter("{x:.0f}%")
    hour_axis(axes)
    axes.set_title("Share of vehicles that are motorcycles, weekdays", fontsize=15, fontweight="bold", pad=12)
    save_chart(figure, "motorcycles")
    rush, midday = share[[7, 8]].mean(axis=1), share[[11, 12, 13, 14]].mean(axis=1)
    print(table.round(3).T.to_string())
    print(f"Higher at 07:00-08:59 than at 11:00-14:59 in {(rush > midday).sum()} of {len(share)} cameras")


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    hours = pd.read_csv("data/gold/camera_hourly.csv", parse_dates=["hour_start"])
    hours = hours[~hours.is_night & (hours.rain_mm == 0)]
    group_cameras(hours, pd.read_csv("data/gold/camera_summary.csv"))
    compare_weekend(hours)
    compare_incidents(hours, pd.read_csv("data/gold/incidents.csv"))
    compare_motorcycles(hours)
    print(f"Saved in {OUTPUT.as_posix()}")


if __name__ == "__main__":
    main()
