# visuallsat-monitor-data

www.visuallsat.com 의 "위성망 신청 모니터" 섹션이 읽는 공개 자료입니다.

- `monitor.json` : 수집 루틴(월·수·금 07:23 KST)이 실행될 때마다 자동으로 덮어씁니다. 손으로 고치지 않습니다.
- `scripts/export_monitor.py` : 수집 DB 덤프 → monitor.json 변환 스크립트.

자료 출처: ITU As-Received, Published in BR IFIC, BR IFIC(MDB). As-Received 접수와 IFIC 공표는 따로 집계합니다.
