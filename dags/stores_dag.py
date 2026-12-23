from datetime import timedelta
import pendulum
from airflow.decorators import dag, task
from app.pipeline import fetch_stores, stage_stores, publish_stores, validate

@dag(dag_id="marketatlas_store_snapshot",start_date=pendulum.datetime(2026,12,1,tz="Asia/Seoul"),schedule="0 5 * * *",catchup=False,max_active_runs=1,default_args={"retries":2,"retry_delay":timedelta(minutes=5)},tags=["public-data","etl","postgis"])
def store_snapshot():
    @task
    def extract(): return fetch_stores()
    @task
    def transform(meta): return stage_stores(meta)
    @task
    def load(meta): return publish_stores(meta)
    @task
    def reconcile(meta): return validate(meta["date"])
    reconcile(load(transform(extract())))
store_snapshot()
