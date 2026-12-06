# Dashboard

A Streamlit app in Thai. Start it from the repository root:

```sh
uvx streamlit run streamlit/main.py
```

It reads only the CSV files in `data/gold/` and `data/analysis/`, so it works as soon as `data.zip` is extracted,
without the lakehouse. [schemas/README.md](../schemas/README.md#gold-ready-to-use) describes the gold tables.

| File | Page | What it shows |
|---|---|---|
| `main.py` | | Page navigation, the page title and the dark mode toggle |
| `overview.py` | ภาพรวม (Overview) | The busiest daytime hour, the share of crowded hours and the number of incidents; traffic by hour on weekdays and weekends; the roads that are crowded most often; and a heatmap of when each of the 12 most crowded places is crowded |
| `traffic_map.py` | แผนที่จราจร (Traffic map) | The road near each camera, coloured by how crowded it is. Three views: a chosen day and hour, with a play button that steps through the day; how often each road is crowded across the week; and the accidents and breakdowns from Longdo |
| `insights.py` | Insights | The insights from `scripts/analyze.py`, with their charts |
| `common.py` | | Data loading, colours, the map and other shared parts |

## Colours and levels

The map and the charts colour a road by `queued`, the vehicles in an image queued close together:

| Level | `queued` | Colour |
|---|---|---|
| โล่ง (clear) | under 6 | green `#1f9d55` |
| ปานกลาง (medium) | 6 to under 15 | yellow `#f5b920` |
| แน่น (crowded) | 15 or more | red `#d7263d` |
| ไม่มีข้อมูล (no data) | | grey |

An hour with at least 1 mm of rain shows a blue drop, because rain on the lens may hide vehicles. Like the analysis,
the dashboard uses 06:00–18:59 and leaves out wet hours when it counts how often a road is crowded.
[schemas/README.md](../schemas/README.md#measuring-traffic) explains `queued` and these lines. Weekdays are blue
and weekends orange in every chart.

## Dark mode

Streamlit can't change its theme from code, so the toggle saves the choice where Streamlit's own menu keeps it
(the browser's `localStorage`) for every page, then reloads. A later Streamlit version may rename those keys.
`.streamlit/config.toml` sets the Thai font and the background of both themes.
