CREATE DATABASE airflow;
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE SCHEMA IF NOT EXISTS audit;
CREATE SCHEMA IF NOT EXISTS silver;
CREATE SCHEMA IF NOT EXISTS mart;
CREATE TABLE audit.snapshot (
 snapshot_date date PRIMARY KEY, source_file text NOT NULL, sha256 text NOT NULL,
 source_rows bigint NOT NULL, loaded_rows bigint NOT NULL, missing_key bigint NOT NULL,
 duplicate_rows bigint NOT NULL, invalid_coords bigint NOT NULL,
 published_at timestamptz DEFAULT now(), CHECK(source_rows=loaded_rows+missing_key+duplicate_rows)
);
CREATE TABLE silver.store (
 snapshot_date date NOT NULL, store_id text NOT NULL, name text, category_code text NOT NULL,
 category text NOT NULL, subcategory text, province_code text NOT NULL, province text NOT NULL,
 district_code text NOT NULL, district text NOT NULL, address text, lon double precision, lat double precision,
 geom geometry(Point,4326), PRIMARY KEY(snapshot_date,store_id)
);
CREATE INDEX store_geo ON silver.store USING gist(geom);
CREATE INDEX store_filter ON silver.store(snapshot_date,province_code,category_code);
CREATE TABLE mart.district (
 snapshot_date date NOT NULL, province_code text NOT NULL, province text NOT NULL,
 district_code text NOT NULL, district text NOT NULL, category_code text NOT NULL,
 category text NOT NULL, stores bigint NOT NULL, geocoded bigint NOT NULL,
 lon double precision, lat double precision,
 PRIMARY KEY(snapshot_date,district_code,category_code)
);
CREATE TABLE silver.permit (
 org_code text NOT NULL, permit_id text NOT NULL, name text, address text, status text,
 status_code text, food_type text, opened date, closed date, updated text NOT NULL,
 geom geometry(Point,4326), PRIMARY KEY(org_code,permit_id)
);
CREATE TABLE audit.permit_run (
 org_code text NOT NULL, from_date date NOT NULL, until_date date NOT NULL,
 received bigint NOT NULL, published_at timestamptz DEFAULT now(),
 PRIMARY KEY(org_code,from_date,until_date)
);

CREATE TABLE IF NOT EXISTS silver.store_api (
 observed_date date NOT NULL,store_id text NOT NULL,district_code text NOT NULL,district text,
 name text,category_code text NOT NULL,category text,lon double precision NOT NULL,lat double precision NOT NULL,
 PRIMARY KEY(observed_date,store_id)
);
CREATE INDEX IF NOT EXISTS store_api_district ON silver.store_api(observed_date,district_code,category_code);
CREATE TABLE IF NOT EXISTS audit.store_api_run (
 observed_date date NOT NULL,district_code text NOT NULL,received bigint NOT NULL CHECK(received>=0),
 pages int NOT NULL CHECK(pages>0),retrieved_at timestamptz NOT NULL,
 PRIMARY KEY(observed_date,district_code)
);
