---
name: sigol-verified-delivery
description: 시골의 코드·모듈 납품을 '재검증→재조합→등급판정→보고' 한 길로 처리할 때 쓴다. 조선함 6전 절차, 등급 관문, 커널 게이트, 코드 계산 보고서를 묶은 복합 스킬.
---
# SIGOL 검증 납품 (복합 스킬)

구성: `joseon-ham`(절차·기록) + `sigol-grade-gate`(증거·등급) + 범용 커널 게이트(실행 허용·감사) + `report/gen_report.py`(수치는 코드로).

## 절차 (한 항목씩: 찾고 → 확인 → 적용 → 검증)
1. 원문 보존: `joseon-ham`의 `trace.py new`로 교지 원문을 그대로 기록한다. 음성 오탈자는 해석 후보로만 적는다.
2. 재검증: 저장소 테스트(`python3 -m pytest -q cvm_tests tests kernel_tests`)와 브라우저 E2E(`node cvm_tests/e2e_browser.js`)를 실제로 돌린다. 출력 없이 PASS라 쓰지 않는다.
3. 외부 자료(업로드 ZIP 등)는 새 빈 디렉터리에 풀고, 전부 읽은 뒤에만 실행한다. 스크립트는 그 디렉터리 밖에서 실행한다.
4. 실행 허용: 명령은 PET-Mirror 게이트(ACT/PASS_THROUGH)를 통과해야 하고, 커널 허용목록·정책을 다시 통과해야 하며, 감사 머리 해시는 머클 로그에 고정한다.
5. 재조합: 후보를 `report/gen_report.py`에 넣어 가중치를 계산한다. 가치·실현성·차별성은 추정(EST)이며 시장 데이터가 아님을 표에 적는다.
6. 등급: 증거 축은 실제로 돌린 범위까지만(VIRTUAL). REAL 증거(고객·입금·실기기)가 없으면 UNBELIEVABLE을 주지 않는다.
7. 상소: 결과물 → 감사(`audit.py`) → 시골이 할 일. 미실행·미검증 항목은 BLOCKED/UNVERIFIED로 적는다.

## 하지 않는 것
승인 없는 외부 발송·결제·배포, 보안 보증 표현, 예상치를 실측으로 쓰기.
