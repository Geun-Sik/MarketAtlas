from datetime import timedelta
import pendulum
from airflow.decorators import dag,task
from airflow.operators.python import get_current_context
from app.permits import fetch_permits,publish_permits

@dag(dag_id="marketatlas_restaurant_permits",start_date=pendulum.datetime(2026,12,1,tz="Asia/Seoul"),schedule="0 7 * * *",catchup=False,max_active_runs=1,default_args={"retries":1,"retry_delay":timedelta(minutes=5)},tags=["public-data","permits","incremental"])
def restaurant_permits():
    @task
    def extract():
        ctx=get_current_context();cfg=ctx["dag_run"].conf or {}
        end=ctx["data_interval_end"].in_timezone("Asia/Seoul").date()-timedelta(days=1)
        return fetch_permits(cfg.get("from_date",str(end-timedelta(days=1))),cfg.get("until_date",str(end)))
    @task
    def load(path):return publish_permits(path)
    load(extract())
restaurant_permits()
