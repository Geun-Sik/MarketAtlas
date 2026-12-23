"""Immutable raw archive -> validated staging -> one transaction for silver/mart."""
import csv, hashlib, io, json, os, re, zipfile, math
from datetime import date, datetime
from pathlib import Path
import psycopg2
import requests

ROOT = Path(os.getenv("MARKET_DATA", "data"))
BASE = "https://www.data.go.kr"
PAGE = BASE + "/data/15083033/fileData.do"
FIELDS = ["상가업소번호","상호명","상권업종대분류코드","상권업종대분류명","상권업종소분류명",
          "시도코드","시도명","시군구코드","시군구명","도로명주소","경도","위도"]
def connect():
    return psycopg2.connect(os.environ["MARKET_DSN"])
def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()
def fetch_stores():
    """Resolve the publisher's current file through its public download flow. No CAPTCHA bypass."""
    raw = ROOT / "raw"; raw.mkdir(parents=True, exist_ok=True)
    with requests.Session() as s:
        html = s.get(PAGE, timeout=45); html.raise_for_status()
        m = re.search(r"fn_fileDataDown\('15083033',\s*'([^']+)',\s*'([^']*)',\s*'(\d+)',\s*'(\d+)'\)",html.text)
        if not m: raise ValueError("Publisher download metadata changed")
        detail, attach, sn, hist = m.groups()
        headers = {"Referer":PAGE,"X-Requested-With":"XMLHttpRequest"}
        r = s.post(BASE+"/tcs/dss/selectFileDataDownload.do",data={"publicDataPk":"15083033","publicDataDetailPk":detail,"atchFileId":attach,"fileDetailSn":sn,"publicDataTyCode":"PR0051"},headers=headers,timeout=30)
        r.raise_for_status(); meta=r.json()
        if not meta.get("status"): raise RuntimeError("Publisher did not authorize download")
        info=meta["fileDataRegistVO"]; token=meta["atchFileId"]; sn=meta["fileDetailSn"]
        d=re.search(r"(20\d{6})",info["orginlFileNm"])
        if not d: raise ValueError("Missing snapshot date in source filename")
        dt=datetime.strptime(d.group(1),"%Y%m%d").date().isoformat()
        target=raw/f"stores-{dt}.zip"; manifest=target.with_suffix(".json")
        if not target.exists():
            c=s.post(BASE+"/cmm/cmm/check-limit.json", data={"atchFileId":token,"fileDetailSn":sn},headers=headers,timeout=30)
            c.raise_for_status()
            if c.json().get("needCaptcha") is not False: raise RuntimeError("Publisher requires manual download approval")
            part=target.with_suffix(".part")
            with s.get(BASE+"/cmm/cmm/fileDownload.do",params={"atchFileId":token,"fileDetailSn":sn,"dataNm":info["dataNm"]},stream=True,timeout=(30,120)) as resp:
                resp.raise_for_status()
                with part.open("wb") as f:
                    for chunk in resp.iter_content(1024*1024): f.write(chunk)
            if not zipfile.is_zipfile(part): raise ValueError("Publisher response not ZIP")
            part.replace(target)
        if not zipfile.is_zipfile(target): raise ValueError("Invalid raw ZIP")
        sha=digest(target)
        if manifest.exists():
            old=json.loads(manifest.read_text(encoding="utf-8"))
            if old.get("sha256") != sha or old.get("attachment") != token: raise ValueError("Snapshot changed: quarantine rather than overwrite")
        else:
            manifest.write_text(json.dumps({"snapshot_date":dt,"source":PAGE,"attachment":token,"sha256":sha,"original_filename":info["orginlFileNm"]},ensure_ascii=False),encoding="utf-8")
        return {"date":dt,"path":str(target),"sha":sha}
def coordinate(lon,lat):
    try:
        x,y=float(lon),float(lat)
        if math.isfinite(x) and math.isfinite(y) and 124<=x<=132 and 33<=y<=39: return x,y
    except (ValueError,TypeError): pass
    return None,None
def stage_stores(meta):
    path=Path(meta["path"]); dt=meta["date"]
    if digest(path)!=meta["sha"]: raise ValueError("Raw checksum mismatch")
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT sha256 FROM audit.snapshot WHERE snapshot_date=%s",(dt,))
        previous=cur.fetchone()
        if previous:
            if previous[0]!=meta["sha"]: raise ValueError("Published snapshot checksum mismatch")
            return {**meta,"already_published":True}
    stage=ROOT/"stage"; stage.mkdir(exist_ok=True)
    dest=stage/f"stores-{dt}.csv"; tmp=dest.with_suffix(".tmp")
    seen=bad=invalid=0; regions=set()
    with zipfile.ZipFile(path) as z, tmp.open("w",encoding="utf-8",newline="") as out:
        writer=csv.writer(out)
        members=[m for m in z.infolist() if m.filename.lower().endswith(".csv")]
        if len(members)<16: raise ValueError(f"Expected national coverage, got {len(members)} files")
        for m in members:
            with io.TextIOWrapper(z.open(m),encoding="utf-8-sig",newline="") as f:
                reader=csv.DictReader(f)
                if not set(FIELDS).issubset(reader.fieldnames or []): raise ValueError(f"Schema drift: {m.filename}")
                for row in reader:
                    seen+=1
                    fields=[(row.get(k) or "").strip() for k in FIELDS]
                    sid,name,cc,cat,sub,pc,pn,dc,dn,addr,lon,lat=fields
                    if not sid or not re.fullmatch(r"\d{2}",pc) or not re.fullmatch(r"\d{5}",dc):
                        bad+=1; continue
                    regions.add(pc)
                    x,y=coordinate(lon,lat); invalid+=int(x is None)
                    writer.writerow([dt,sid,name,cc or "UNKNOWN",cat or "미분류",sub,pc,pn,dc,dn,addr,x,y])
    if seen<1_000_000 or len(regions)<16 or bad>seen*.01: raise ValueError(f"Quality gate failed: rows={seen}, regions={len(regions)}, missing={bad}")
    tmp.replace(dest)
    return {**meta,"stage":str(dest),"source_rows":seen,"missing_key":bad,"invalid_coords_staged":invalid,"regions":len(regions)}
def publish_stores(meta):
    dt=meta["date"]
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(620301)")
        cur.execute("SELECT sha256,loaded_rows FROM audit.snapshot WHERE snapshot_date=%s",(dt,))
        old=cur.fetchone()
        if old:
            if old[0]!=meta["sha"]: raise ValueError("Published date has different checksum")
            return {"date":dt,"loaded":old[1],"unchanged":True}
        cur.execute("""CREATE TEMP TABLE stage (snapshot_date date,store_id text,name text,category_code text,category text,subcategory text,province_code text,province text,district_code text,district text,address text,lon float8,lat float8) ON COMMIT DROP""")
        with open(meta["stage"],encoding="utf-8",newline="") as f:
            cur.copy_expert("COPY stage FROM STDIN WITH (FORMAT csv)",f)
        cur.execute("SELECT count(*) FROM stage"); staged=cur.fetchone()[0]
        if staged != meta["source_rows"]-meta["missing_key"]: raise ValueError("Stage reconciliation failed")
        cur.execute("""INSERT INTO silver.store SELECT DISTINCT ON(store_id) *, CASE WHEN lon IS NOT NULL AND lat IS NOT NULL THEN ST_SetSRID(ST_MakePoint(lon,lat),4326) END FROM stage ORDER BY store_id,province_code,district_code,category_code,name,address,lon,lat""")
        loaded=cur.rowcount; dup=staged-loaded
        if dup>staged*.01: raise ValueError("Duplicate threshold exceeded")
        cur.execute("""INSERT INTO mart.district SELECT snapshot_date,province_code,max(province),district_code,max(district),category_code,max(category),count(*),count(geom),avg(lon),avg(lat) FROM silver.store WHERE snapshot_date=%s GROUP BY snapshot_date,province_code,district_code,category_code""",(dt,))
        cur.execute("SELECT sum(stores),sum(geocoded) FROM mart.district WHERE snapshot_date=%s",(dt,)); n,g=cur.fetchone()
        if n!=loaded: raise ValueError("Mart total mismatch")
        cur.execute("INSERT INTO audit.snapshot(snapshot_date,source_file,sha256,source_rows,loaded_rows,missing_key,duplicate_rows,invalid_coords) VALUES(%s,%s,%s,%s,%s,%s,%s,%s)",(dt,Path(meta["path"]).name,meta["sha"],meta["source_rows"],loaded,meta["missing_key"],dup,loaded-g))
        return {"date":dt,"loaded":loaded,"duplicates":dup,"invalid_coords":loaded-int(g),"unchanged":False}
def validate(dt):
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT a.loaded_rows,(SELECT sum(stores) FROM mart.district WHERE snapshot_date=a.snapshot_date),(SELECT count(*) FROM silver.store WHERE snapshot_date=a.snapshot_date) FROM audit.snapshot a WHERE snapshot_date=%s",(dt,))
        row=cur.fetchone()
        if not row or len(set(row))!=1: raise ValueError("Published reconciliation failed")
        return {"snapshot_date":dt,"verified_rows":row[0]}
