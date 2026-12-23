# MarketAtlas | 상권 데이터 플랫폼

전국 영업 상가 데이터를 **Airflow → 원본 ZIP → Python 표준화 → PostgreSQL/PostGIS → FastAPI → Leaflet 지도**로 연결하는 데이터 엔지니어링 포트폴리오.

## 실행 (Windows PowerShell, Docker Desktop Linux engine)
```powershell
docker compose up -d --build
docker compose exec -T airflow airflow dags unpause marketatlas_store_snapshot
docker compose exec -T airflow airflow dags list-runs -d marketatlas_store_snapshot
# 즉시 실행이 필요한 경우: docker compose exec -T airflow airflow dags trigger marketatlas_store_snapshot
```
- 지도: http://localhost:8095
- API 명세: http://localhost:8095/docs
- Airflow: http://localhost:8085 (standalone 생성 관리자 비밀번호는 컨테이너의 /opt/airflow/standalone_admin_password.txt에서 본인만 확인)
- 로컬 루프백에만 포트 노출. DB는 compose 내부 네트워크 전용. 공개 서비스용 보안 구성 아님.
- 프로젝트만 정지: `docker compose stop` (데이터 보존); 기존 GamePulse, 인구지도는 변경하지 않음.

## 실제 데이터
- [소상공인시장진흥공단 상가(상권)정보](https://www.data.go.kr/data/15083033/fileData.do) : 분기 기준, 현재 영업 중 데이터. 2026-09-30 원본 ZIP 약 349 MB (압축 해제 약 1.4 GB). API key 없이 공식 다운로드 흐름 사용. 다운로드 제한/CAPTCHA 발생시 중단; 사용자 수동 다운로드 필요.
- [행정안전부 일반음식점 조회서비스](https://www.data.go.kr/data/15154916/openapi.do) : 일간(2일 이전 기준), 지자체 코드 필수, 100행/페이지, API 인증 필요. 두 기관 식별자는 다르므로 임의로 매칭하지 않는다. 상가 스냅샷의 소실은 폐업 아님.
- 업소 데이터의 시군구 코드/명은 원본 스냅샷 기준; 행정구역 경계 변경과 인구 분모를 섞지 않는다.
- 지도 원은 업소의 평균 좌표 및 업소 수(영업 상가 기준), 실제 경계/면적/매출 아님. 그리드는 경위도 도 단위로 집계하며 동일 면적 아님.
- Leaflet 1.9.4 (BSD-2-Clause, vendor/LICENSE), OSM basemap © contributors.

## DAG
`marketatlas_store_snapshot`: 매일 05:00 KST 최신 분기 자료 확인. extract(공식 metadata→ZIP+SHA), transform(16개 이상 파일·필수 키·경위도 범위 검증, CSV 스트리밍), load(Postgres COPY 임시 테이블; 키 중복 제거; silver 및 district mart 및 audit 동시 commit), reconcile(원본 수량 = 적재 + 누락키 + 중복, DB와 mart 대사). 동일 snapshot+checksum 재실행 시 중복 삽입하지 않는다. 변경된 동일 날짜 원본은 오류 처리. 좌표 불량은 별도 집계, 업소 수에는 포함하되 지도에서 제외한다. 새 분기만 저장, 이전 성공 snapshot 유지.
`marketatlas_restaurant_permits`: 일간 증분 수집용 별도 DAG (기본 paused). `.env.example`을 `.env`로 복사하여 공식 승인된 RESTAURANT_API_KEY와 검증한 RESTAURANT_ORG_CODES를 넣고 airflow 서비스를 재생성한 후 실행. 조회일 필터 2일 지연 반영. 페이지 전체 수 검증, raw JSON 보관, 지자체+관리번호 upsert, 명시적 폐업일/상태만 사용. EPSG:5174→4326 변환. 과거 전체 baseline 및 전국 코드 목록 확보 전에는 **수집 범위 내 증분 데이터만 표시**, 전국 개폐업 통계라고 해석하지 않는다. DAG conf from_date/until_date로 최대 31일 backfill. 인증 실호출은 키 미설정 상태에서는 검증 불가.
## API
- GET /api/health
- GET /api/snapshots 원본 sha/품질 지표
- GET /api/overview?province=&category= 지역/업종별 마트 집계
- GET /api/grid?west=124&south=33&east=132&north=39&zoom=7 지도 범위 내 공간 집계
- GET /api/permits 인허가 수집 기관 및 월별 명시 이벤트
## 테스트
```powershell
docker compose run --rm --no-deps -v "${PWD}/tests:/srv/tests:ro" api python -m unittest discover -s tests
docker compose exec -T db psql -U market -d market -c "SELECT * FROM audit.snapshot"
```

## Approved Store API pilot

On 2026-12-23 the official sdsc2 API activation was confirmed. `storeListInDong` supports district codes and pages of 1,000. `marketatlas_store_api_bucheon` retrieves all available rows from Bucheon Wonmi, Sosa and Ojeong every Monday at 06:15 KST; SQL stores retrieval-day snapshots separately from nationwide CSV. Each retrieval validates pagination totals, store IDs, coordinates, district codes and immutable page hashes before atomic publication. The dashboard shows verified API coverage and counts against the existing CSV as a reconciliation aid, not as an opening/closure estimate. Configure STORE_API_KEY in the ignored .env file; never commit it. Official reference: https://www.data.go.kr/data/15012005/openapi.do . To initialize an existing database apply sql/store_api.sql. The restaurant permit API is separate and still requires its own approved access.

## Complete viewport bins and zoom-dependent clusters

The map uses fixed binary grid steps and half-open full-cell bounds: a viewport which intersects a cell queries all stores in that cell. The count and color reference remain stable when panning at the same cell size. District mode shows administrative aggregates below zoom 9 and smaller fixed-grid circular clusters (centroids and counts) at zoom 9+. Each finer level halves cell width; child counts sum to the parent count within aligned bounds. Grid and cluster layers both apply the active province/category filters. See evidence/map-bins-2026-12-23.json.


## Public portfolio
- Live demo: https://market.gsleelab.com/
- Reviewed source snapshot; deployment credentials and machine-specific infrastructure settings are excluded. Raw bulk source datasets are not included. See the documented official data sources.

Local Compose credentials are demonstration-only. Use unique credentials and private database networks for any real deployment.
