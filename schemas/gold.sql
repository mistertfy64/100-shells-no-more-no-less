-- Gold layer: tables for the dashboard and analysis, rebuilt from silver by scripts/build-gold.py.
--
-- Cameras see different amounts of road, so their vehicle counts can't be compared directly. Use instead:
--   traffic_index  vehicles compared with the same camera's daytime average. Shows when a camera is busy.
--   vs_usual       vehicles compared with the same camera at the same hour on every day. Compares days.
-- Both are 1 when normal, and 1.25 when 25% above normal. After dark the model misses more vehicles, so
-- traffic_index is too low from 19:00, which is_night marks. Use vs_usual there. schemas/README.md explains why.
--
-- To compare places, use queued: the vehicles in an image that have at least two others close by, measured in
-- vehicle lengths. Under 6 is a clear road, and 15 or more is a crowded one, which can also be a red light.
--
-- rain_mm is measured at the rain station nearest the camera. is_wet marks hours with at least 1 mm, when rain on
-- the lens may hide vehicles from the model, so leave them out when comparing days. Don't use rain_mm to show how
-- rain affects traffic.

CREATE SCHEMA IF NOT EXISTS gold;

-- One row per camera per hour. vehicles, each type and queued are averages per image.
-- Hours with fewer than 4 valid images are left out, so a missing row means no data rather than no traffic.
CREATE OR REPLACE TABLE gold.camera_hourly AS
WITH boxes AS (
    SELECT
        image_file,
        row_number() OVER () AS box,
        (x1 + x2) / 2 AS x,
        (y1 + y2) / 2 AS y,
        sqrt((x2 - x1) * (y2 - y1)) AS size
    FROM silver.detections
),
queued AS (
    SELECT image_file, count(*) AS queued
    FROM (
        SELECT a.image_file, a.box
        FROM boxes AS a
        JOIN boxes AS b ON a.image_file = b.image_file AND a.box != b.box
            AND sqrt((a.x - b.x) ** 2 + (a.y - b.y) ** 2) < 1.6 * (a.size + b.size) / 2
        GROUP BY ALL
        HAVING count(*) >= 2
    )
    GROUP BY image_file
),
hours AS (
    SELECT
        camera_id,
        date_trunc('hour', observed_at) AS hour_start,
        count(total) AS images,
        avg(total) AS vehicles,
        avg(car) AS car,
        avg(motorcycle) AS motorcycle,
        avg(bus) AS bus,
        avg(truck) AS truck,
        avg(coalesce(queued, 0)) FILTER (total IS NOT NULL) AS queued,
        any_value(rain_mm) AS rain_mm
    FROM silver.observations_joined
    LEFT JOIN queued USING (image_file)
    GROUP BY ALL
    HAVING count(total) >= 4
)
SELECT
    camera_id,
    hour_start,
    hour(hour_start) AS hour_of_day,
    isodow(hour_start) >= 6 AS is_weekend,
    hour(hour_start) >= 19 AS is_night,
    coalesce(rain_mm, 0) >= 1 AS is_wet,
    * EXCLUDE (camera_id, hour_start),
    vehicles / avg(vehicles) FILTER (hour(hour_start) < 19) OVER (PARTITION BY camera_id) AS traffic_index,
    vehicles / nullif(avg(vehicles) OVER (PARTITION BY camera_id, hour(hour_start)), 0) AS vs_usual
FROM hours;

-- One row per hour, averaged over all cameras with data
CREATE OR REPLACE TABLE gold.city_hourly AS
SELECT
    hour_start,
    hour_of_day,
    is_weekend,
    is_night,
    count(*) AS cameras,
    avg(traffic_index) AS traffic_index,
    avg(vs_usual) AS vs_usual,
    avg(rain_mm) AS rain_mm
FROM gold.camera_hourly
GROUP BY ALL;

-- One row per accident or breakdown reported in or around Bangkok.
-- Progress updates, and reports within 30 minutes and about 500 m of an earlier one, are left out as repeats.
CREATE OR REPLACE TABLE gold.incidents AS
WITH incidents AS (
    SELECT
        incident_id,
        CASE incident_type WHEN 1 THEN 'breakdown' ELSE 'accident' END AS kind,
        title,
        latitude,
        longitude,
        started_at
    FROM silver.incidents
    WHERE incident_type IN (1, 3) AND regexp_matches(title, '^(อุบัติเหตุ|รถเสีย)')
)
SELECT *, hour(started_at) AS hour_of_day, isodow(started_at) >= 6 AS is_weekend
FROM incidents AS later
WHERE NOT EXISTS (
    FROM incidents AS earlier
    WHERE (earlier.started_at, earlier.incident_id) < (later.started_at, later.incident_id)
        AND later.started_at - earlier.started_at <= INTERVAL 30 MINUTE
        AND abs(earlier.latitude - later.latitude) < 0.0045
        AND abs(earlier.longitude - later.longitude) < 0.0045
);

-- One row per camera. busiest_hour is on weekdays before 19:00. Both it and weekend_change leave out wet hours.
-- weekend_change compares the same hours, so -0.2 means 20% fewer vehicles at weekends.
-- facing is roughly where the camera points, in degrees clockwise from north. It comes from the camera's description,
-- and is missing where that is unclear.
CREATE OR REPLACE TABLE gold.camera_summary AS
WITH directions (camera_id, facing) AS (
    VALUES
        (11, 293), (18, 296), (32, 193), (70, 43), (82, 13), (88, 101), (118, 276), (119, 181),
        (120, 95), (124, 122), (126, 3), (127, 182), (135, 315), (136, 300), (137, 120), (139, 30),
        (150, 202), (169, 225), (170, 200), (176, 30), (177, 210), (178, 28), (179, 209), (186, 220),
        (188, 16), (194, 253), (196, 333), (206, 152), (211, 211), (212, 38), (215, 184), (219, 2),
        (224, 3), (225, 183), (228, 109), (230, 27), (233, 28), (239, 8), (250, 98), (251, 267),
        (256, 279), (301, 26), (332, 301), (370, 139), (371, 139), (1060, 9), (1063, 208), (1070, 209),
        (1071, 20), (1076, 62), (1078, 4), (1103, 349), (1112, 88), (1132, 184), (1361, 223), (1815, 94)
),
by_hour AS (
    SELECT
        camera_id,
        hour_of_day,
        avg(vehicles) FILTER (NOT is_weekend) AS weekday,
        avg(vehicles) FILTER (is_weekend) AS weekend
    FROM gold.camera_hourly
    WHERE NOT is_wet
    GROUP BY ALL
),
patterns AS (
    SELECT
        camera_id,
        arg_max(hour_of_day, weekday) FILTER (hour_of_day < 19) AS busiest_hour,
        sum(weekend) / sum(weekday) - 1 AS weekend_change
    FROM by_hour
    WHERE weekday IS NOT NULL AND weekend IS NOT NULL
    GROUP BY camera_id
),
averages AS (
    SELECT
        camera_id,
        avg(vehicles) FILTER (NOT is_night) AS daytime_vehicles,
        sum(car) / sum(vehicles) AS car_share,
        sum(motorcycle) / sum(vehicles) AS motorcycle_share,
        sum(bus) / sum(vehicles) AS bus_share,
        sum(truck) / sum(vehicles) AS truck_share
    FROM gold.camera_hourly
    GROUP BY camera_id
)
SELECT
    camera_id,
    location,
    c.latitude,
    c.longitude,
    facing,
    road_name,
    road_class,
    averages.* EXCLUDE (camera_id),
    busiest_hour,
    weekend_change
FROM silver.cameras AS c
LEFT JOIN silver.roads USING (road_id)
LEFT JOIN directions USING (camera_id)
LEFT JOIN averages USING (camera_id)
LEFT JOIN patterns USING (camera_id);

-- Metres, so that distances can be measured
CREATE OR REPLACE TEMP MACRO to_metres(geometry) AS
    ST_Transform(geometry, 'EPSG:4326', 'EPSG:32647', always_xy := true);

-- The road within 400 m of each camera, to draw on a map. Where cameras on a road are closer together, each part of
-- the road belongs to its nearest camera. path is a list of [longitude, latitude].
CREATE OR REPLACE TABLE gold.camera_roads AS
WITH cameras AS (
    SELECT camera_id, road_name, to_metres(ST_Point(longitude, latitude)) AS point
    FROM silver.cameras
    JOIN silver.roads USING (road_id)
),
lines AS (
    SELECT road_id, road_name, line, ceil(ST_Length(line) / 20)::INTEGER AS parts
    FROM (
        SELECT road_id, road_name, to_metres(ST_GeomFromText(geometry_wkt)) AS line
        FROM silver.roads
        SEMI JOIN cameras USING (road_name)
        WHERE road_class IN ('motorway', 'trunk', 'primary', 'secondary', 'tertiary')
    )
),
nearest AS (
    SELECT road_id, part, arg_min(camera_id, ST_Distance(point, middle)) AS camera_id
    FROM (
        SELECT road_id, road_name, part, ST_LineInterpolatePoint(line, (part + 0.5) / parts) AS middle
        FROM lines, range(parts) AS numbers (part)
    )
    JOIN cameras USING (road_name)
    WHERE ST_Distance(point, middle) <= 400
    GROUP BY ALL
),
-- Parts next to each other have the same stretch
stretches AS (
    SELECT *, part - row_number() OVER (PARTITION BY road_id, camera_id ORDER BY part) AS stretch
    FROM nearest
)
SELECT
    camera_id,
    json_extract(ST_AsGeoJSON(ST_Transform(
        ST_LineSubstring(any_value(line), min(part) / any_value(parts), (max(part) + 1) / any_value(parts)),
        'EPSG:32647', 'EPSG:4326', always_xy := true
    )), '$.coordinates')::VARCHAR AS path
FROM stretches
JOIN lines USING (road_id)
GROUP BY camera_id, road_id, stretch;
