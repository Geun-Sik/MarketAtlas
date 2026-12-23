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
