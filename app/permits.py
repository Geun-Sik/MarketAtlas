"""MOIS API adapter. Daily update windows, per-agency coverage, no inferred closures."""
import json, os, re, uuid, math
from datetime import datetime, date, timedelta
from pathlib import Path
from urllib.parse import unquote
import requests
from app.pipeline import ROOT, connect, digest
URL="https://apis.data.go.kr/1741000/general_restaurants_v2/info_v2"
def iso(value):
    if not value or str(value).strip() in {"0","00000000"}: return None
    try: return datetime.strptime(str(value).strip(),"%Y%m%d").date().isoformat()
    except ValueError: raise ValueError("Unexpected permit date")
def fetch_permits(start,end):
    key=os.getenv("RESTAURANT_API_KEY","").strip()
    codes=sorted(set(x.strip() for x in os.getenv("RESTAURANT_ORG_CODES","").split(",") if x.strip()))
    if not key or not codes: raise RuntimeError("Set official API key and verified agency codes in .env; no results fabricated.")
    if any(not re.fullmatch(r"\d{7}",x) for x in codes): raise ValueError("Invalid agency code")
    start=date.fromisoformat(start); end=date.fromisoformat(end)
    if not 0<(end-start).days<=31: raise ValueError("Window must be 1-31 days")
    folder=ROOT/"raw"/"permits"/f"{start}_{end}_{uuid.uuid4().hex[:10]}";folder.mkdir(parents=True)
    manifest=[]; calls=0
    with requests.Session() as s:
        for org in codes:
            page=1; total=None; count=0; files=[]
            while True:
                if calls>=9000: raise RuntimeError("Stopped at safety limit; narrow agency/date window")
                # Never log serviceKey, URL query or error bodies.
                try:
                    resp=s.get(URL,params={"serviceKey":unquote(key),"pageNo":page,"numOfRows":100,"returnType":"json","cond[OPN_ATMY_GRP_CD::EQ]":org,"cond[DAT_UPDT_PNT::GTE]":start.strftime("%Y%m%d")+"000000","cond[DAT_UPDT_PNT::LT]":end.strftime("%Y%m%d")+"000000"},timeout=(10,60))
                    if resp.status_code!=200: raise ValueError("HTTP failure")
                    payload=resp.json()["response"]
                except Exception: raise RuntimeError(f"Permit API request failed for agency {org}, page {page}") from None
                calls+=1
                if str(payload["header"]["resultCode"]) not in {"00","0","0000"}: raise RuntimeError(f"Publisher error for agency {org}, page {page}")
                body=payload["body"]; expected=int(body["totalCount"])
                if total is None: total=expected
                if expected!=total: raise ValueError("Publisher total changed during pagination; retry")
                items=(body.get("items") or {})
                records=items.get("item",[]) if isinstance(items,dict) else []
                if isinstance(records,dict): records=[records]
                if any(str(r.get("OPN_ATMY_GRP_CD"))!=org for r in records): raise ValueError("Agency mismatch")
                f=folder/f"{org}-{page:05}.json";f.write_text(json.dumps(records,ensure_ascii=False),encoding="utf-8")
                files.append({"path":str(f),"sha":digest(f)});count+=len(records)
                if count==total: break
                if not records or count>total: raise ValueError("Incomplete pagination")
                page+=1
            manifest.append({"org":org,"start":str(start),"end":str(end),"total":total,"files":files})
    path=folder/"manifest.json";path.write_text(json.dumps(manifest,ensure_ascii=False),encoding="utf-8");return str(path)
def coords(x,y):
    try:
        x,y=float(x),float(y)
        if math.isfinite(x) and math.isfinite(y) and -1000000<x<1500000 and -1000000<y<1500000:return x,y
    except (TypeError,ValueError):pass
    return None,None
def publish_permits(manifest_path):
    manifest=json.loads(Path(manifest_path).read_text(encoding="utf-8")); count=0
    with connect() as conn,conn.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(620302)")
        for m in manifest:
            seen=0;keys=set()
            for file in m["files"]:
                p=Path(file["path"])
                if digest(p)!=file["sha"]:raise ValueError("Permit raw checksum mismatch")
                for row in json.loads(p.read_text(encoding="utf-8")):
                    identity=str(row.get("MNG_NO") or "").strip();org=m["org"];updated=str(row.get("DAT_UPDT_PNT") or "").strip()
                    if not identity or not re.fullmatch(r"\d{14}",updated) or identity in keys:raise ValueError("Permit identity/update quality check failed")
                    keys.add(identity);x,y=coords(row.get("CRD_INFO_X"),row.get("CRD_INFO_Y"))
                    cur.execute("""INSERT INTO silver.permit(org_code,permit_id,name,address,status,status_code,food_type,opened,closed,updated,geom)
                      VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,CASE WHEN %s IS NULL OR %s IS NULL THEN NULL ELSE ST_Transform(ST_SetSRID(ST_MakePoint(%s,%s),5174),4326) END)
                      ON CONFLICT(org_code,permit_id) DO UPDATE SET name=excluded.name,address=excluded.address,status=excluded.status,status_code=excluded.status_code,food_type=excluded.food_type,opened=excluded.opened,closed=excluded.closed,updated=excluded.updated,geom=excluded.geom
                      WHERE excluded.updated>=silver.permit.updated""",
                      (org,identity,row.get("BPLC_NM"),row.get("ROAD_NM_ADDR") or row.get("LOTNO_ADDR"),row.get("SALS_STTS_NM"),row.get("SALS_STTS_CD"),row.get("SNTTN_BZSTAT_NM"),iso(row.get("LCPMT_YMD")),iso(row.get("CLSBIZ_YMD")),updated,x,y,x,y))
                    seen+=1
            if seen!=m["total"]:raise ValueError("Permit page total mismatch")
            cur.execute("""INSERT INTO audit.permit_run(org_code,from_date,until_date,received) VALUES(%s,%s,%s,%s)
            ON CONFLICT(org_code,from_date,until_date) DO UPDATE SET received=excluded.received,published_at=now()""",(m["org"],m["start"],m["end"],seen))
            count+=seen
    return {"agencies":len(manifest),"received":count}
