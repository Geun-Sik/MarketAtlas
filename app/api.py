from pathlib import Path
from typing import Literal
from app.map_bins import grid_window
from fastapi import FastAPI, Query, HTTPException
from fastapi.staticfiles import StaticFiles
from psycopg2.extras import RealDictCursor
from app.pipeline import connect

app=FastAPI(title="MarketAtlas | 상권 데이터 플랫폼",version="1.0.0")
def rows(sql,args=()):
    with connect() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(sql,args); return [dict(r) for r in cur.fetchall()]
def latest():
    dates=rows("SELECT max(snapshot_date) AS date FROM audit.snapshot")
    if not dates[0]["date"]: raise HTTPException(503,"아직 데이터가 적재되지 않았습니다")
    return dates[0]["date"]
@app.get("/api/health")
def health():
    return {"database":rows("SELECT current_database() AS db, postgis_version() AS postgis")[0],"published":rows("SELECT count(*) AS count FROM audit.snapshot")[0]["count"]}
@app.get("/api/snapshots")
def snapshots():
    return rows("SELECT * FROM audit.snapshot ORDER BY snapshot_date DESC")
@app.get("/api/overview")
def overview(province: str="", category: str=""):
    dt=latest()
    filters=" WHERE snapshot_date=%s AND (%s='' OR province_code=%s) AND (%s='' OR category_code=%s)"
    args=(dt,province,province,category,category)
    totals=rows("SELECT coalesce(sum(stores),0) AS stores,coalesce(sum(geocoded),0) AS geocoded,count(DISTINCT district_code) AS districts FROM mart.district"+filters,args)[0]
    cats=rows("SELECT category_code AS code,max(category) AS name,sum(stores) AS stores FROM mart.district WHERE snapshot_date=%s AND (%s='' OR province_code=%s) GROUP BY category_code ORDER BY stores DESC",(dt,province,province))
    provinces=rows("SELECT province_code AS code,max(province) AS name,sum(stores) AS stores FROM mart.district WHERE snapshot_date=%s GROUP BY province_code ORDER BY stores DESC",(dt,))
    districts=rows("SELECT district_code AS code,max(district) AS name,max(province) AS province,sum(stores) AS stores,sum(geocoded) AS geocoded, sum(lon*geocoded)/nullif(sum(geocoded),0) AS lon,sum(lat*geocoded)/nullif(sum(geocoded),0) AS lat FROM mart.district"+filters+" GROUP BY district_code ORDER BY stores DESC",args)
    return {"snapshot":dt,"totals":totals,"categories":cats,"provinces":provinces,"districts":districts}
@app.get("/api/grid")
def grid(west:float=Query(124,ge=120,le=135),south:float=Query(33,ge=30,le=42),east:float=Query(132,ge=120,le=135),north:float=Query(39,ge=30,le=42),zoom:int=Query(7,ge=5,le=19),province:str="",category:str="",kind:Literal["grid","cluster"]="grid"):
    try:
        step,(left,bottom,right,top)=grid_window(west,south,east,north,zoom,kind)
    except ValueError:
        raise HTTPException(400,"Invalid bounds")
    dt=latest()
    result=rows("""WITH bins AS (
      SELECT floor(lon/%s)::bigint AS gx,floor(lat/%s)::bigint AS gy,
             count(*) AS stores,avg(lon) AS centroid_lon,avg(lat) AS centroid_lat
      FROM silver.store WHERE snapshot_date=%s AND geom && ST_MakeEnvelope(%s,%s,%s,%s,4326)
        AND lon >= %s AND lon < %s AND lat >= %s AND lat < %s
        AND (%s='' OR province_code=%s) AND (%s='' OR category_code=%s)
      GROUP BY 1,2)
    SELECT gx,gy,(gx+0.5)*%s AS lon,(gy+0.5)*%s AS lat,stores,centroid_lon,centroid_lat
    FROM bins ORDER BY stores DESC,gx,gy""",
      (step,step,dt,left,bottom,right,top,left,right,bottom,top,province,province,category,category,step,step))
    return {"snapshot":dt,"kind":kind,"cell_degrees":step,"query_bounds":[left,bottom,right,top],"cells":result}
@app.get("/api/permits")
def permits():
    return {"coverage":rows("SELECT org_code,max(until_date) AS through,sum(received) AS ingested FROM audit.permit_run GROUP BY org_code"),"monthly":rows("""SELECT date_trunc('month',d)::date AS month,sum(opened) AS opened,sum(closed) AS closed FROM (SELECT opened AS d,1 AS opened,0 AS closed FROM silver.permit WHERE opened IS NOT NULL UNION ALL SELECT closed,0,1 FROM silver.permit WHERE closed IS NOT NULL AND status_code='03') t GROUP BY 1 ORDER BY 1 DESC LIMIT 24""")}
@app.get("/api/store-api")
def store_api_status():
    return {"coverage":rows("""WITH current AS (SELECT max(observed_date) AS d FROM audit.store_api_run),
    baseline AS (SELECT district_code,max(district) AS district,sum(stores) AS csv_count FROM mart.district
    WHERE snapshot_date=(SELECT max(snapshot_date) FROM audit.snapshot) GROUP BY district_code)
    SELECT a.observed_date,a.district_code,b.district,a.received,a.pages,a.retrieved_at,b.csv_count
    FROM audit.store_api_run a JOIN current c ON a.observed_date=c.d
    LEFT JOIN baseline b ON a.district_code=b.district_code ORDER BY a.district_code"""),
    "scope":"bucheon-districts","source":"storeListInDong","baseline":latest()}
app.mount("/",StaticFiles(directory=Path(__file__).resolve().parents[1]/"frontend",html=True),name="frontend")
