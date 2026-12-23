from datetime import timedelta
import pendulum
from airflow.decorators import dag,task
from airflow.operators.python import get_current_context
from app.store_api import extract,publish

@dag(dag_id="marketatlas_store_api_bucheon", start_date=pendulum.datetime(2026,12,23,tz="Asia/Seoul"),
     schedule="15 6 * * 1",catchup=False,max_active_runs=1,
     default_args={"retries":1,"retry_delay":timedelta(minutes=5)},tags=["public-data","api","district","pilot"])
def store_api():
    @task
    def collect():
        ctx=get_current_context()
        return extract(str(pendulum.now("Asia/Seoul").date()))
    @task
    def load(path):
        return publish(path)
    load(collect())
store_api()
