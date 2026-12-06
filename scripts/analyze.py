# /// script
# requires-python = ">=3.12"
# dependencies = ["matplotlib", "pandas", "scikit-learn"]
# ///
"""
Finds traffic patterns in data/gold/, and saves tables and charts in data/analysis/

  bottlenecks       how often each camera's road is crowded on weekdays, at any hour and at midday
  weekend_places    cameras with more vehicles at weekend middays than on weekdays
  trucks            share of vehicles that are trucks in each weekday hour
  weekday_weekend   how busy each hour is on weekdays and at weekends
  camera_groups     cameras grouped by the hours they are busy on weekdays
  incidents         when accidents and breakdowns happen on weekdays, next to traffic

Run from the repository root. Traffic only includes hours before 19:00 with less than 1 mm of
rain, because after dark and through a wet lens the model can miss vehicles. schemas/README.md explains why.
"""

from pathlib import Path

import matplotlib
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.ticker import MultipleLocator

OUTPUT = Path("data/analysis")
GROUPS = 3
# Vehicles queued close together in an image, the same line as the dashboard's crowded roads
CROWDED_FROM = 15
MIDDAY = (11, 14)
# A smaller change at one camera over two weekend days can be chance
CLEARLY_BUSIER = 0.1
GROUP_COLORS = {"Morning peak": "#257de0", "Evening peak": "#f47230", "Steady all day": "#00b894"}
INK, MUTED, GRID = "#191919", "#666666", "#e7e7e7"
THAI_FONTS = ["Leelawadee UI", "Tahoma", "Thonburi", "Noto Sans Thai", "Loma"]  # Windows, macOS, Linux
INSTALLED_FONTS = {font.name for font in font_manager.fontManager.ttflist}

plt.rcParams.update({
    "figure.dpi": 200, "figure.constrained_layout.use": True, "font.size": 11,
    # Road names are in Thai. Matplotlib uses the next font for letters the first one lacks
    "font.family": ["DejaVu Sans", *[name for name in THAI_FONTS if name in INSTALLED_FONTS]],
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
    axes.set_xticks([6, 9, 12, 15, 18], ["06:00", "09:00", "12:00", "15:00", "18:00"])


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
    # Name each group by its shape: the busiest at 07:00, the busiest at 17:00, and the one left
    morning = centers[7].idxmax()
    evening = centers[17].drop(morning).idxmax()
    names = {morning: "Morning peak", evening: "Evening peak"}
    group = pd.Series(model.labels_, index=shape.index, name="group").map(names).fillna("Steady all day")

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


def ranking_chart(table, value, title, name):
    """Bars for each camera, largest at the top"""
    figure, axes = plt.subplots(figsize=(9, 0.4 * len(table) + 1.2))
    axes.barh(range(len(table)), table[value] * 100, color="#257de0", height=0.6)
    axes.set_yticks(range(len(table)), table.road_name + " (" + table.camera_id.astype(str) + ")")
    axes.invert_yaxis()
    axes.grid(axis="y", visible=False)
    axes.grid(axis="x", visible=True)
    axes.xaxis.set_major_formatter("{x:.0f}%")
    axes.set_title(title, fontsize=15, fontweight="bold", pad=12)
    save_chart(figure, name)


def find_bottlenecks(hours, cameras):
    weekdays = hours[~hours.is_weekend].assign(crowded=lambda table: table.queued >= CROWDED_FROM)
    table = weekdays.groupby("camera_id").crowded.mean().rename("crowded_share").to_frame()
    midday = weekdays[weekdays.hour_of_day.between(*MIDDAY)]
    table["midday_share"] = midday.groupby("camera_id").crowded.mean()
    table = cameras[["camera_id", "location", "latitude", "longitude", "road_name"]].merge(table.reset_index())
    table = table.sort_values("crowded_share", ascending=False)
    save(table, "bottlenecks")

    often = table[table.crowded_share >= 0.5]
    ranking_chart(often, "crowded_share", "Share of weekday daytime hours that are crowded", "bottlenecks")
    print(table.head(15).round(2).to_string(index=False))
    print(f"Crowded in at least half of the hours: {len(often)} cameras, of which {(often.midday_share >= 0.5).sum()} "
          f"also at midday. Never crowded: {(table.crowded_share == 0).sum()} of {len(table)}")


def compare_weekend_places(hours, cameras):
    """Compares each camera with itself at the same hours, because it rained on both weekend afternoons"""
    midday = hours[hours.hour_of_day.between(*MIDDAY)]
    table = midday.groupby(["camera_id", "is_weekend"]).vehicles.mean().unstack().dropna()
    table.columns = ["weekday", "weekend"]
    table["weekend_change"] = table.weekend / table.weekday - 1
    table = cameras[["camera_id", "location", "latitude", "longitude", "road_name"]].merge(table.reset_index())
    table = table.sort_values("weekend_change", ascending=False)
    save(table, "weekend_places")

    ranking_chart(table[table.weekend_change >= CLEARLY_BUSIER], "weekend_change",
                  "More vehicles at weekends than on weekdays, 11:00-14:59", "weekend_places")
    print(table.head(10).round(2).to_string(index=False))
    print(f"Busier at weekends: {(table.weekend_change > 0).sum()} of {len(table)} cameras, "
          f"{(table.weekend_change >= CLEARLY_BUSIER).sum()} by at least {CLEARLY_BUSIER:.0%}")


def compare_trucks(hours):
    totals = hours[~hours.is_weekend].groupby("hour_of_day")[["truck", "vehicles"]].sum()
    table = (totals.truck / totals.vehicles).rename("truck_share").to_frame()
    save(table.reset_index(), "trucks")

    figure, axes = plt.subplots(figsize=(9, 4.8))
    axes.plot(table.truck_share * 100, color="#257de0", linewidth=2.5)
    axes.set_ylim(0)
    axes.yaxis.set_major_locator(MultipleLocator(2))
    axes.yaxis.set_major_formatter("{x:.0f}%")
    hour_axis(axes)
    axes.set_title("Share of vehicles that are trucks, weekdays", fontsize=15, fontweight="bold", pad=12)
    save_chart(figure, "trucks")
    print(table.round(3).T.to_string())


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    hours = pd.read_csv("data/gold/camera_hourly.csv", parse_dates=["hour_start"])
    hours = hours[~hours.is_night & ~hours.is_wet]
    cameras = pd.read_csv("data/gold/camera_summary.csv")
    find_bottlenecks(hours, cameras)
    compare_weekend_places(hours, cameras)
    compare_trucks(hours)
    compare_weekend(hours)
    group_cameras(hours, cameras)
    compare_incidents(hours, pd.read_csv("data/gold/incidents.csv"))
    print(f"Saved in {OUTPUT.as_posix()}")


if __name__ == "__main__":
    main()
