-- Bronze layer: a raw copy of every source file, for DuckDB or DuckLake.
--
-- Source columns are text, in the same order as the CSV. Types, validation and
-- deduplication belong in silver. The last four columns record where a row came from:
--   source_file        file name only
--   source_row_number  1 = first data row of the file
--   file_sha256        hash of the whole file, used to skip a file that is already loaded
--   ingested_at        when the row was loaded

CREATE SCHEMA IF NOT EXISTS bronze;

-- data/yolo_new/counts.csv: one row per camera image
CREATE TABLE IF NOT EXISTS bronze.camera_counts_raw (
    camera            VARCHAR,
    file              VARCHAR,
    date              VARCHAR,
    time              VARCHAR,
    car               VARCHAR,
    motorcycle        VARCHAR,
    bus               VARCHAR,
    truck             VARCHAR,
    total             VARCHAR,
    source_file       VARCHAR NOT NULL,
    source_row_number INTEGER NOT NULL,
    file_sha256       VARCHAR NOT NULL,
    ingested_at       TIMESTAMPTZ NOT NULL
);

-- data/yolo_new/detections.csv: one row per vehicle detected in an image
CREATE TABLE IF NOT EXISTS bronze.camera_detections_raw (
    camera            VARCHAR,
    file              VARCHAR,
    date              VARCHAR,
    time              VARCHAR,
    class_name        VARCHAR,
    confidence        VARCHAR,
    x1                VARCHAR,
    y1                VARCHAR,
    x2                VARCHAR,
    y2                VARCHAR,
    source_file       VARCHAR NOT NULL,
    source_row_number INTEGER NOT NULL,
    file_sha256       VARCHAR NOT NULL,
    ingested_at       TIMESTAMPTZ NOT NULL
);

-- data/raw/cctv_info.csv: one row per camera
CREATE TABLE IF NOT EXISTS bronze.camera_info_raw (
    camera_id          VARCHAR,
    location           VARCHAR,
    location_detail    VARCHAR,
    location_en        VARCHAR,
    location_detail_en VARCHAR,
    latitude           VARCHAR,
    longitude          VARCHAR,
    ip_address         VARCHAR,
    image_count        VARCHAR,
    source_file        VARCHAR NOT NULL,
    source_row_number  INTEGER NOT NULL,
    file_sha256        VARCHAR NOT NULL,
    ingested_at        TIMESTAMPTZ NOT NULL
);

-- data/raw/image_quality_cleaned.csv: one row per camera image
CREATE TABLE IF NOT EXISTS bronze.image_quality_raw (
    camera_id         VARCHAR,
    filename          VARCHAR,
    valid             VARCHAR,
    width             VARCHAR,
    height            VARCHAR,
    pixels            VARCHAR,
    sharpness         VARCHAR,
    brightness        VARCHAR,
    dark_pixels_pct   VARCHAR,
    bright_pixels_pct VARCHAR,
    contrast          VARCHAR,
    entropy           VARCHAR,
    noise_estimate    VARCHAR,
    suspicious        VARCHAR,
    source_file       VARCHAR NOT NULL,
    source_row_number INTEGER NOT NULL,
    file_sha256       VARCHAR NOT NULL,
    ingested_at       TIMESTAMPTZ NOT NULL
);

-- data/raw/image_hashes.csv: one row per camera image
CREATE TABLE IF NOT EXISTS bronze.image_hashes_raw (
    camera_id         VARCHAR,
    filename          VARCHAR,
    pixels_md5        VARCHAR,
    source_file       VARCHAR NOT NULL,
    source_row_number INTEGER NOT NULL,
    file_sha256       VARCHAR NOT NULL,
    ingested_at       TIMESTAMPTZ NOT NULL
);

-- data/raw/longdo/events-*.full.csv: one row per traffic incident
CREATE TABLE IF NOT EXISTS bronze.longdo_events_raw (
    eid               VARCHAR,
    title             VARCHAR,
    title_en          VARCHAR,
    description       VARCHAR,
    description_en    VARCHAR,
    latitude          VARCHAR,
    longitude         VARCHAR,
    type              VARCHAR,
    start             VARCHAR,
    stop              VARCHAR,
    contributor       VARCHAR,
    source_file       VARCHAR NOT NULL,
    source_row_number INTEGER NOT NULL,
    file_sha256       VARCHAR NOT NULL,
    ingested_at       TIMESTAMPTZ NOT NULL
);

-- data/raw/osm/roads.csv: one row per OpenStreetMap way
CREATE TABLE IF NOT EXISTS bronze.osm_roads_raw (
    osm_way_id        VARCHAR,
    road_class        VARCHAR,
    road_name         VARCHAR,
    road_name_en      VARCHAR,
    ref               VARCHAR,
    lanes             VARCHAR,
    lanes_forward     VARCHAR,
    lanes_backward    VARCHAR,
    oneway            VARCHAR,
    maxspeed          VARCHAR,
    surface           VARCHAR,
    bridge            VARCHAR,
    tunnel            VARCHAR,
    layer             VARCHAR,
    geometry_wkt      VARCHAR,
    source_file       VARCHAR NOT NULL,
    source_row_number INTEGER NOT NULL,
    file_sha256       VARCHAR NOT NULL,
    ingested_at       TIMESTAMPTZ NOT NULL
);

-- data/raw/bma_rain/bma-rain-*.csv: one row per rain station per hour
CREATE TABLE IF NOT EXISTS bronze.bma_rain_raw (
    station_code      VARCHAR,
    station_name      VARCHAR,
    latitude          VARCHAR,
    longitude         VARCHAR,
    hour_start        VARCHAR,
    rain_mm           VARCHAR,
    source_file       VARCHAR NOT NULL,
    source_row_number INTEGER NOT NULL,
    file_sha256       VARCHAR NOT NULL,
    ingested_at       TIMESTAMPTZ NOT NULL
);

-- data/raw/weather/open-meteo-*.csv: one row per location per hour
CREATE TABLE IF NOT EXISTS bronze.open_meteo_hourly_raw (
    location_id           VARCHAR,
    requested_latitude    VARCHAR,
    requested_longitude   VARCHAR,
    grid_latitude         VARCHAR,
    grid_longitude        VARCHAR,
    time_bangkok          VARCHAR,
    rain_mm               VARCHAR,
    precipitation_mm      VARCHAR,
    temperature_c         VARCHAR,
    relative_humidity_pct VARCHAR,
    cloud_cover_pct       VARCHAR,
    source_file           VARCHAR NOT NULL,
    source_row_number     INTEGER NOT NULL,
    file_sha256           VARCHAR NOT NULL,
    ingested_at           TIMESTAMPTZ NOT NULL
);
