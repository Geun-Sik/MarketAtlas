# 2026-12-23 통합 검증
- 최초 Airflow scheduled run: extract, transform, load, reconcile 모두 success.
- 소상공인시장진흥공단 2026-09-30 ZIP: 349,070,686 bytes, SHA-256 c83b30e7a1d1144864a91d0e1818abf360f565972878d6e3c88d75ceafe2286a.
- 16개 CSV, 2,753,778행 모두 적재. 누락 키 0, 중복 0, 좌표 범위 오류 0. 시군구 코드 256개, 업종 대분류 10개.
- API national overview / district mart / grid sum 동일. 전국 범위 610개 격자, 경기도 666,254건. Chrome에서 경기도 필터 및 음식 179,020건, 부천시 원미구 6,366건, 격자 렌더링, 전국 복귀 확인.
- replay-verification-20261223 4개 task 모두 success; snapshot 1개 및 2,753,778행 유지. 의도적인 checksum mismatch는 ValueError 발생, 이전 데이터 보존.
- 품질 단위 테스트 3개 통과. 인허가 API는 인증키 미설정으로 실호출 미검증; 운영 수집 결과 아님.