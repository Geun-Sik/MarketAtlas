"""Approved public Store API: complete district fetch -> immutable raw -> atomic SQL publish."""
import json, os, re, uuid, math
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import unquote
import requests
from psycopg2.extras import execute_values
from app.pipeline import ROOT, connect, digest

URL = "https://apis.data.go.kr/B553077/api/open/sdsc2/storeListInDong"
DISTRICTS = ("41192", "41194", "41196")
PAGE_SIZE = 1000

def fetch_page(session, key, district, page):
    try:
        response = session.get(URL, params={"ServiceKey":unquote(key),"pageNo":page,
            "numOfRows":PAGE_SIZE,"divId":"signguCd","key":district,"type":"json"}, timeout=(10,45))
        if response.status_code != 200:
            raise ValueError("HTTP status")
        payload = response.json()
        if str(payload["header"]["resultCode"]) != "00":
            raise ValueError("publisher result")
        body = payload["body"]
        if int(body["pageNo"]) != page or int(body["numOfRows"]) != PAGE_SIZE:
            raise ValueError("page metadata mismatch")
        records = body["items"]
        if not isinstance(records,list):
            raise ValueError("invalid records")
        return int(body["totalCount"]), records
    except Exception:
        # Do not leak the request URL, key or response body into logs.
        raise RuntimeError(f"Store API request failed for district {district}, page {page}") from None

def clean(row,district):
    store_id=str(row.get("bizesId") or "").strip()
    if not store_id or str(row.get("signguCd"))!=district:
        raise ValueError("Missing store ID or district mismatch")
    lon,lat=float(row["lon"]),float(row["lat"])
    if not (math.isfinite(lon) and math.isfinite(lat) and 120<=lon<=135 and 30<=lat<=42):
        raise ValueError("Invalid store coordinate")
    category=str(row.get("indsLclsCd") or "").strip()
    if not category:
        raise ValueError("Missing category")
    return (store_id,district,row.get("signguNm"),row.get("bizesNm"),category,row.get("indsLclsNm"),lon,lat)

def extract(observed):
    observed=date.fromisoformat(observed).isoformat()
    key=os.getenv("STORE_API_KEY","").strip()
    if not key: raise RuntimeError("Configure local STORE_API_KEY")
    folder=ROOT/"raw"/"store_api"/f"{observed}_{uuid.uuid4().hex[:10]}"
    folder.mkdir(parents=True,exist_ok=False)
    manifest={"observed":observed,"retrieved_at":datetime.now(timezone.utc).isoformat(),"districts":[]}
    all_ids=set()
    with requests.Session() as session:
        for district in DISTRICTS:
            count=0; total=None; files=[]
            for page in range(1,1001):
                expected,records=fetch_page(session,key,district,page)
                if total is None: total=expected
                if total!=expected: raise ValueError("Publisher total changed during pagination")
                for record in records:
                    row=clean(record,district)
                    if row[0] in all_ids: raise ValueError("Duplicate store ID across pages")
                    all_ids.add(row[0])
                path=folder/f"{district}-{page:04}.json"
                path.write_text(json.dumps(records,ensure_ascii=False),encoding="utf-8")
                files.append({"path":str(path),"sha256":digest(path)})
                count+=len(records)
                if count==total: break
                if not records or count>total: raise ValueError("Incomplete pagination")
            if count!=total: raise ValueError("Insufficient page budget")
            manifest["districts"].append({"code":district,"total":total,"files":files})
    path=folder/"manifest.json"
    path.write_text(json.dumps(manifest,ensure_ascii=False),encoding="utf-8")
    return str(path)

def publish(path):
    manifest=json.loads(Path(path).read_text(encoding="utf-8"))
    observed=date.fromisoformat(manifest["observed"])
    if tuple(m["code"] for m in manifest["districts"])!=DISTRICTS:
        raise ValueError("District coverage mismatch")
    batch=[]; ids=set(); audit=[]
    for m in manifest["districts"]:
        seen=0; district=m["code"]
        for f in m["files"]:
            p=Path(f["path"])
            if digest(p)!=f["sha256"]: raise ValueError("Raw checksum mismatch")
            for record in json.loads(p.read_text(encoding="utf-8")):
                row=clean(record,district)
                if row[0] in ids: raise ValueError("Duplicate store ID")
                ids.add(row[0]);batch.append((observed,*row));seen+=1
        if seen!=m["total"]: raise ValueError("Raw total mismatch")
        audit.append((observed,district,seen,len(m["files"]),manifest["retrieved_at"]))
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(620303)")
        # Complete replacement only after raw validation, in one transaction.
        cur.execute("DELETE FROM silver.store_api WHERE observed_date=%s",(observed,))
        execute_values(cur,"INSERT INTO silver.store_api(observed_date,store_id,district_code,district,name,category_code,category,lon,lat) VALUES %s",batch,page_size=2000)
        cur.execute("DELETE FROM audit.store_api_run WHERE observed_date=%s",(observed,))
        execute_values(cur,"INSERT INTO audit.store_api_run(observed_date,district_code,received,pages,retrieved_at) VALUES %s",audit)
        cur.execute("SELECT count(*) FROM silver.store_api WHERE observed_date=%s",(observed,))
        if cur.fetchone()[0]!=len(batch): raise ValueError("DB reconciliation failed")
    return {"observed_date":str(observed),"districts":len(audit),"received":len(batch),"pages":sum(x[3] for x in audit)}
