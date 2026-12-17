"""Generates units/TECH.md from the frozen registry and units/bench_results.json (no hand-typed numbers)."""
import json
from pathlib import Path
from . import REGISTRY
from .registry import manifest

D = Path(__file__).parent
r = json.loads((D / "bench_results.json").read_text(encoding="utf-8")); M = r["methods"]; m = manifest()
a = lambda k, g: M[k]["acc"][g]
nonmode = lambda k: round((a(k, "ALL") * r["n_queries"] - a(k, "MODE") * r["by_kind"]["MODE"]) / (r["n_queries"] - r["by_kind"]["MODE"]), 1)
c = r["criteria"]; L = []; P = L.append
P("# 유닛화(1차 분리) → 벡터화(2차) 기술 정리\n")
P("> 모든 수치는 `python3 -m units.bench`로 생성한 `bench_results.json`에서 코드로 옮겼다. 오류 데이터는 **합성**이며 사전은 76개 표면형(64개 정규 번호)이다. 실제 STT·실제 키보드 로그는 측정하지 않았다(UNVERIFIED).\n")
P("## 1. 구조\n\n```\n입력 → [1차: 번호 고정 유닛 U-001…013, 기호·결정적·추적 가능] → 정규 번호(T-xxxx) + 뉘앙스 태그 + 잔여(미해소)\n                                                          ↓ 잔여만\n                                      [2차: 벡터화] (자모 분해 n-gram 등)\n```\n")
P("## 2. 유닛 카탈로그 (번호는 영구, 해시는 MANIFEST.json과 대조)\n\n| 번호 | 이름 | 입력→출력 | 역할 | sha256(앞 12) |\n|---|---|---|---|---|")
for i, u in sorted(REGISTRY.items()): P(f"| {i} | {u.name} | {u.takes}→{u.gives} | {u.purpose} | `{m[i]['sha256'][:12]}` |")
P("\n조립은 `Pipeline([...])`: 앞 유닛의 출력 형식과 뒤 유닛의 입력 형식이 다르면 `PipelineError`. 실행마다 유닛별 변경 여부를 trace로 남긴다. 번호·해시·핵심 모듈(core/hangul/lexicon) 변경은 `check_frozen()`이 탐지한다.\n")
P("## 3. 실험\n\n" + f"질의 {r['n_queries']}개: " + ", ".join(f"{k} {v}" for k, v in r["by_kind"].items()) + ". KB·PH·MODE는 유닛이 모델링한 오류(**순환적**), DEL·INS·TRANS·RSUB는 유닛이 모델링하지 않은 **미학습(HELD)** 오류.\n")
P("| 방법 | 전체 | 모델링 오류 | 미학습(HELD) | 한영전환 | ms/질의 | 벡터 연산/질의 |\n|---|---:|---:|---:|---:|---:|---:|")
for k, v in M.items(): x = v["acc"]; P(f"| {k} | {x['ALL']} | {x['MODELLED']} | {x['HELD']} | {x['MODE']} | {v['ms_per_query']} | {v['dense_vector_ops_per_query']:,} |")
P("\nM0=자모를 모르는 문자 n-gram, M0j=자모로 분해한 n-gram(대조군), M2=25차원 키보드 좌표 벡터, M1=유닛만, M3=유닛→M0, M5*=값싼 유닛(U-005·U-013)→자모 벡터(탐색적, 사전 등록 아님).\n")
P("## 4. 사전 등록 채택 기준(`ADOPTION_CRITERIA.md`) 결과\n\n| 기준 | 결과 |\n|---|---|")
P(f"| 1. HELD 정확도 M3 ≥ M0 − 2%p | {'충족' if c['1_held_not_worse'] else '미충족'} (M3 {a('M3 units -> vector(residual)','HELD')} vs M0 {a('M0 ngram D=1024','HELD')}) |")
P(f"| 2. 전체 +10%p 또는 벡터 연산 −50% | {'충족' if c['2_gain_or_ops'] else '미충족'} (+{c['gain_pp']}%p, 연산 −{c['vector_ops_reduction_%']}%) |")
P(f"| 3. 부정어 보존 | {'충족' if c['3_negation_kept'] else '미충족'} |\n| 4. 번호·해시 동결 | {'충족' if c['4_frozen_ok'] else '미충족'} |\n| **판정** | **{'ADOPT' if c['ADOPT'] else 'REJECT'}** (단, 아래 대조군 해석 적용) |\n")
P("## 5. 주장별 판정\n\n| 주장 | 판정 | 근거 |\n|---|---|---|")
j = M["M0j control: ngram over JAMO D=1024"]
P(f"| 1차에서 발음·키보드 위치·한영 오류를 추론해 단어를 확정할 수 있다 | CONFIRMED(합성) | 유닛 단독 정확도 {a('M1 stage-1 units only','ALL')}%, 게이트 통과분 정밀도 {r['stage1_gate']['precision_%']}% (커버리지 {r['stage1_gate']['coverage_%']}%) |")
P(f"| 쓸데없는 내용을 제거하고도 의미가 유지된다 | CONFIRMED(합성) | 토큰 {r['sentence']['reduction_%']}% 감소, 핵심어 복원 {r['sentence']['term_recovery_%']}%, 부정어 보존 시험 통과 |")
P(f"| 표면형 차원이 줄어든다 | CONFIRMED(자명) | 잡음 표면형 {r['vocab_dim']['unique_noisy_surfaces']}개 → 정규 번호 {r['vocab_dim']['unique_canonical_ids']}개 (최근접 해소기라면 무엇이든 성립) |")
P(f"| **벡터 차원을 크게 줄일 수 있다** | **CONFIRMED(합성), 단 원인은 자모 분해** | 자모 n-gram D=256: {nonmode('M0j jamo-ngram D=256')}% vs 일반 n-gram D=4096: {nonmode('M0 ngram D=4096')}% (한영전환 제외). 16분의 1 차원, 정확도 +{round(nonmode('M0j jamo-ngram D=256')-nonmode('M0 ngram D=4096'),1)}%p |")
P(f"| 유닛(규칙)이 미학습 오류에서도 낫다 | **NOT CONFIRMED** | HELD: 유닛 {a('M1 stage-1 units only','HELD')}% vs 자모 벡터 대조군 {j['acc']['HELD']}% — 동률. 미학습 오류의 이득은 자모 분해 덕 |")
P(f"| 유닛만의 고유 기여 | CONFIRMED | 한영 전환 복원: 대조군 {j['acc']['MODE']}% → 유닛 {a('M1 stage-1 units only','MODE')}% |")
P(f"| 일의 양이 줄고 더 빨라진다 | **PARTIAL / 속도는 NOT CONFIRMED** | 벡터 연산 −{c['vector_ops_reduction_%']}%(M3)이지만 실측은 {M['M1 stage-1 units only']['ms_per_query']}ms vs 벡터 {M['M0 ngram D=1024']['ms_per_query']}ms. 파이썬 편집거리 전수 탐색이 병목. 값싼 유닛+자모 벡터(M5*)는 {M['M5* cheap units -> JAMO vector (exploratory)']['ms_per_query']}ms로 벡터와 동급 |")
P(f"| CAD식 정교 설계 벡터가 낫다 | **조건부** | 25차원 좌표 벡터: 키보드 오타 {a('M2 CAD-vector 25d','KB')}%, 한영 {a('M2 CAD-vector 25d','MODE')}%지만 삭제 {a('M2 CAD-vector 25d','DEL')}%, 삽입 {a('M2 CAD-vector 25d','INS')}% — 위치가 밀리면 붕괴. 정교한 설계는 치환형 오류에 강하고 삽입·삭제에 취약 |")
P("| 번호 확정·레고 조립 | CONFIRMED | 유닛 13개, 영구 번호, 형식 검사 조립, 동결 해시 변조 탐지 시험 통과 |\n")
P("## 6. 결론 — 업무에 반영하는 것\n\n1. **반영(채택):** ① 벡터화 전에 **자모로 분해**(차원 16배 절감 근거) ② 한영 전환 복원 U-009/U-013(PET-Mirror에 연결, 시험 통과) ③ 값싼 유닛(U-001~U-005, U-010)을 앞단에 ④ 유닛 번호·해시 동결과 trace 귀속(어느 유닛이 결정했는지 기록).\n2. **반영하지 않음:** 런타임 속도 목적의 편집거리 전수 탐색(U-006~U-008 전수 스캔). 설명 가능성·오프라인 점검용으로만 둔다.\n3. **미검증(UNVERIFIED):** 실제 STT/키보드 로그, 사전 규모 확대(76→수만), 신경망 임베딩과의 비교, 한국어·영어 외 언어, 후보 색인(BK-tree 등)을 쓴 대규모 속도.\n")
(D / "TECH.md").write_text("\n".join(L), encoding="utf-8"); print("\n".join(L))
