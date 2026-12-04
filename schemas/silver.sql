-- Silver layer: typed and cleaned tables, rebuilt from bronze by scripts/build-silver.py.
--
-- Every timestamp is in Bangkok time. Only the latest version of each source file is used.

CREATE SCHEMA IF NOT EXISTS silver;

-- Metres, so that distances can be measured
CREATE OR REPLACE TEMP MACRO to_metres(geometry) AS
    ST_Transform(geometry, 'EPSG:4326', 'EPSG:32647', always_xy := true);

-- Area shared by two boxes, divided by the area they cover together
CREATE OR REPLACE TEMP MACRO shared_area(a, b) AS
    greatest(least(a.x2, b.x2) - greatest(a.x1, b.x1), 0) * greatest(least(a.y2, b.y2) - greatest(a.y1, b.y1), 0);
CREATE OR REPLACE TEMP MACRO overlap(a, b) AS
    shared_area(a, b) / (shared_area(a, a) + shared_area(b, b) - shared_area(a, b));

-- One row per road that cars use
CREATE OR REPLACE TABLE silver.roads AS
SELECT
    osm_way_id::BIGINT AS road_id,
    road_class,
    road_name,
    road_name_en,
    ref,
    TRY_CAST(lanes AS INTEGER) AS lanes,
    TRY_CAST(lanes_forward AS INTEGER) AS lanes_forward,
    TRY_CAST(lanes_backward AS INTEGER) AS lanes_backward,
    oneway,
    TRY_CAST(maxspeed AS INTEGER) AS maxspeed_kmh,
    surface,
    bridge,
    tunnel,
    TRY_CAST(layer AS INTEGER) AS layer,
    geometry_wkt
FROM (FROM bronze.osm_roads_raw QUALIFY ingested_at = max(ingested_at) OVER (PARTITION BY source_file))
WHERE regexp_full_match(road_class, '(motorway|trunk|primary|secondary|tertiary)(_link)?|unclassified|residential');

-- One row per rain station per hour. rain_mm is the rain that fell in the hour from hour_start.
CREATE OR REPLACE TABLE silver.rain AS
SELECT
    station_code,
    station_name,
    latitude::DOUBLE AS latitude,
    longitude::DOUBLE AS longitude,
    hour_start::TIMESTAMP AS hour_start,
    rain_mm::DOUBLE AS rain_mm
FROM bronze.bma_rain_raw
QUALIFY row_number() OVER (PARTITION BY station_code, hour_start ORDER BY ingested_at DESC) = 1;

-- One row per weather location per hour. Its rainfall is left out, because it is estimated by a weather model
-- and often disagrees with the camera images. silver.rain is measured.
CREATE OR REPLACE TABLE silver.weather AS
SELECT
    location_id::INTEGER AS weather_location_id,
    left(time_bangkok, 16)::TIMESTAMP AS measured_at,
    grid_latitude::DOUBLE AS latitude,
    grid_longitude::DOUBLE AS longitude,
    temperature_c::DOUBLE AS temperature_c,
    relative_humidity_pct::DOUBLE AS relative_humidity_pct,
    cloud_cover_pct::DOUBLE AS cloud_cover_pct
FROM bronze.open_meteo_hourly_raw
QUALIFY row_number() OVER (PARTITION BY location_id, time_bangkok ORDER BY ingested_at DESC) = 1;

-- One row per traffic incident in or around Bangkok. incident_type is Longdo's own code.
CREATE OR REPLACE TABLE silver.incidents AS
SELECT
    eid::BIGINT AS incident_id,
    type::INTEGER AS incident_type,
    title,
    title_en,
    description,
    description_en,
    latitude::DOUBLE AS latitude,
    longitude::DOUBLE AS longitude,
    start::TIMESTAMP AS started_at,
    stop::TIMESTAMP AS stopped_at,
    contributor
FROM (FROM bronze.longdo_events_raw QUALIFY ingested_at = max(ingested_at) OVER (PARTITION BY source_file))
WHERE latitude::DOUBLE BETWEEN 13.49 AND 13.96 AND longitude::DOUBLE BETWEEN 100.32 AND 100.94;

-- One row per camera, with its main road, and its nearest rain station and weather location.
-- The road is the nearest one, except at intersections where the camera's description names another.
CREATE OR REPLACE TABLE silver.cameras AS
WITH named_roads (camera_id, named_road) AS (
    VALUES
        ('18', 'ถนนทหาร'),
        ('26', 'ถนนเจริญนคร'),
        ('32', 'ถนนเทอดไท'),
        ('75', 'ถนนนราธิวาสราชนครินทร์'),
        ('112', 'ถนนเทียมร่วมมิตร'),
        ('123', 'ถนนรัชดาภิเษก'),
        ('177', 'ถนนพหลโยธิน'),
        ('277', 'ถนนพญาไท'),
        ('529', 'ถนนพุทธมณฑลสาย 2'),
        ('630', 'ถนนอำนวยสงคราม'),
        ('1070', 'ถนนพหลโยธิน'),
        ('1103', 'ถนนรัชดาภิเษก'),
        ('1112', 'ถนนสุทธิสารวินิจฉัย'),
        ('1195', 'ถนนมไหสวรรย์'),
        ('1368', 'ถนนพระรามที่ 5')
),
cameras AS (
    SELECT *, to_metres(ST_Point(longitude::DOUBLE, latitude::DOUBLE)) AS point
    FROM bronze.camera_info_raw
    QUALIFY ingested_at = max(ingested_at) OVER (PARTITION BY source_file)
),
main_roads AS (
    SELECT road_id, road_name, to_metres(ST_GeomFromText(geometry_wkt)) AS line
    FROM silver.roads
    WHERE road_class IN ('motorway', 'trunk', 'primary', 'secondary', 'tertiary')
),
nearest_road AS (
    SELECT camera_id, arg_min(road_id, ST_Distance(point, line)) AS road_id, min(ST_Distance(point, line)) AS distance
    FROM cameras
    LEFT JOIN named_roads USING (camera_id)
    JOIN main_roads ON ST_DWithin(point, line, 100) AND (named_road IS NULL OR road_name = named_road)
    GROUP BY camera_id
),
nearest_weather AS (
    SELECT camera_id, arg_min(weather_location_id, ST_Distance(point, to_metres(ST_Point(w.longitude, w.latitude)))) AS weather_location_id
    FROM cameras, (SELECT DISTINCT weather_location_id, latitude, longitude FROM silver.weather) AS w
    GROUP BY camera_id
),
nearest_rain AS (
    SELECT camera_id, arg_min(station_code, ST_Distance(point, to_metres(ST_Point(r.longitude, r.latitude)))) AS rain_station
    FROM cameras, (SELECT DISTINCT station_code, latitude, longitude FROM silver.rain) AS r
    GROUP BY camera_id
)
SELECT
    camera_id::INTEGER AS camera_id,
    location,
    location_detail,
    latitude::DOUBLE AS latitude,
    longitude::DOUBLE AS longitude,
    road_id,
    round(distance, 1) AS road_distance_m,
    rain_station,
    weather_location_id
FROM cameras
LEFT JOIN nearest_road USING (camera_id)
LEFT JOIN nearest_rain USING (camera_id)
LEFT JOIN nearest_weather USING (camera_id);

-- One row per incident within 500 m of a camera
CREATE OR REPLACE TABLE silver.camera_incidents AS
SELECT camera_id, incident_id, round(distance) AS distance_m
FROM (
    SELECT camera_id, incident_id, ST_Distance(
        to_metres(ST_Point(c.longitude, c.latitude)), to_metres(ST_Point(i.longitude, i.latitude))
    ) AS distance
    FROM silver.cameras AS c, silver.incidents AS i
)
WHERE distance <= 500;

-- Whether each image can be used. A camera that stops updating keeps sending the same picture, often
-- for hours. All copies are left out, because even the first one can be older than its file name says.
CREATE OR REPLACE TEMP TABLE image_checks AS
WITH quality AS (
    SELECT filename, valid::BOOLEAN AND NOT suspicious::BOOLEAN AS is_readable
    FROM bronze.image_quality_raw
    QUALIFY ingested_at = max(ingested_at) OVER (PARTITION BY source_file)
),
hashes AS (
    SELECT filename, count(*) OVER (PARTITION BY camera_id, pixels_md5) > 1 AS is_repeated
    FROM (FROM bronze.image_hashes_raw QUALIFY ingested_at = max(ingested_at) OVER (PARTITION BY source_file))
)
SELECT
    filename AS image_file,
    is_readable AND NOT is_repeated AS is_valid,
    CASE WHEN NOT is_readable THEN 'corrupt' WHEN is_repeated THEN 'repeated' END AS problem
FROM quality
LEFT JOIN hashes USING (filename);

-- One row per vehicle detected in a valid image. Box corners are in pixels.
-- The model can report one vehicle as two types, so only the more confident of two matching boxes is kept.
CREATE OR REPLACE TABLE silver.detections AS
WITH boxes AS (
    SELECT
        file AS image_file,
        camera::INTEGER AS camera_id,
        class_name,
        confidence::DOUBLE AS confidence,
        x1::DOUBLE AS x1,
        y1::DOUBLE AS y1,
        x2::DOUBLE AS x2,
        y2::DOUBLE AS y2,
        source_row_number
    FROM (FROM bronze.camera_detections_raw QUALIFY ingested_at = max(ingested_at) OVER (PARTITION BY source_file))
    JOIN image_checks ON image_file = file AND is_valid
),
duplicates AS (
    SELECT DISTINCT a.source_row_number
    FROM boxes AS a
    JOIN boxes AS b USING (image_file)
    WHERE overlap(a, b) > 0.7 AND (
        b.confidence > a.confidence OR b.confidence = a.confidence AND b.source_row_number < a.source_row_number
    )
)
SELECT boxes.* EXCLUDE (source_row_number)
FROM boxes
ANTI JOIN duplicates USING (source_row_number);

-- One row per camera image. Counts are NULL when the image has a problem, because 0 means no vehicles.
CREATE OR REPLACE TABLE silver.observations AS
WITH images AS (
    FROM bronze.camera_counts_raw QUALIFY ingested_at = max(ingested_at) OVER (PARTITION BY source_file)
),
vehicles AS (
    SELECT
        image_file,
        count(*) FILTER (class_name = 'car') AS car,
        count(*) FILTER (class_name = 'motorcycle') AS motorcycle,
        count(*) FILTER (class_name = 'bus') AS bus,
        count(*) FILTER (class_name = 'truck') AS truck,
        count(*) AS total
    FROM silver.detections
    GROUP BY image_file
)
SELECT
    file AS image_file,
    camera::INTEGER AS camera_id,
    (date || ' ' || time)::TIMESTAMP AS observed_at,
    is_valid,
    problem,
    CASE WHEN is_valid THEN coalesce(v.car, 0) END AS car,
    CASE WHEN is_valid THEN coalesce(v.motorcycle, 0) END AS motorcycle,
    CASE WHEN is_valid THEN coalesce(v.bus, 0) END AS bus,
    CASE WHEN is_valid THEN coalesce(v.truck, 0) END AS truck,
    CASE WHEN is_valid THEN coalesce(v.total, 0) END AS total
FROM images
LEFT JOIN image_checks ON image_checks.image_file = file
LEFT JOIN vehicles AS v ON v.image_file = file;

-- One row per camera image, joined with its camera, road, weather and nearby incidents.
-- active_incidents counts breakdowns (1), accidents (3), floods (6), fires (15) and closed roads (19) of up to a day.
-- The rest are mostly roadworks lasting months, which are part of a camera's normal traffic.
CREATE OR REPLACE TABLE silver.observations_joined AS
WITH incidents AS (
    SELECT image_file, count(*) AS active_incidents
    FROM silver.observations
    JOIN silver.camera_incidents USING (camera_id)
    JOIN silver.incidents ON incidents.incident_id = camera_incidents.incident_id
        AND observed_at BETWEEN started_at AND stopped_at
        AND incident_type IN (1, 3, 6, 15, 19)
        AND stopped_at - started_at <= INTERVAL 1 DAY
    GROUP BY image_file
)
SELECT
    o.*,
    c.location,
    c.latitude,
    c.longitude,
    r.road_name,
    r.road_class,
    r.lanes,
    rain.rain_mm,
    air.temperature_c,
    air.relative_humidity_pct,
    air.cloud_cover_pct,
    coalesce(active_incidents, 0) AS active_incidents,
    r.road_id IS NOT NULL AS has_road,
    rain.hour_start IS NOT NULL AND air.measured_at IS NOT NULL AS has_weather
FROM silver.observations AS o
LEFT JOIN silver.cameras AS c USING (camera_id)
LEFT JOIN silver.roads AS r USING (road_id)
LEFT JOIN silver.rain ON rain.station_code = c.rain_station AND rain.hour_start = date_trunc('hour', observed_at)
-- Temperature and the rest are measured on the hour, so use the nearest one
LEFT JOIN silver.weather AS air ON air.weather_location_id = c.weather_location_id
    AND air.measured_at = date_trunc('hour', observed_at + INTERVAL 30 MINUTE)
LEFT JOIN incidents USING (image_file);
