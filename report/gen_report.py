"""Computes feature weights, price model and skill-combination weights. Every number's assumption is printed.
Judgement inputs (V/F/D, rates) are the author's estimates: marked EST, not market data."""
import subprocess, json, sys, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[1]
def loc(globs):
    n = 0
    for g in globs:
        for p in ROOT.glob(g):
            if p.is_file() and "__pycache__" not in str(p): n += sum(1 for l in p.read_text(encoding="utf-8").splitlines() if l.strip())
    return n
tests = subprocess.run([sys.executable, "-m", "pytest", "-q", "cvm_tests", "tests", "kernel_tests"], cwd=ROOT, capture_output=True, text=True).stdout.strip().splitlines()[-1]

# ---------- 1. assets & size -------------------------------------------------
assets = {
 "PET-Mirror 엔진(게이트·TRACE·학습·사고비교)": loc(["petmirror/*.py"]),
 "CVM 검증 키트(인증서·증명·상태기계·키릴리스)": loc(["cvm_backend/states.py","cvm_backend/certs.py","cvm_backend/attestation.py","cvm_backend/keyrelease.py"]),
 "투명성 로그(RFC 9162)+브라우저 검증": loc(["cvm_backend/merkle.py","cvm_backend/web/verify.js"]),
 "조립기+정적검사+수리루프": loc(["cvm_backend/assembler.py","cvm_backend/generator.py"]),
 "웹/PWA UI + API": loc(["cvm_backend/api.py","cvm_backend/web/*.html","cvm_backend/web/*.js"]),
 "범용 커널(패치판)+브리지": loc(["kernel/*.py","petmirror/kernel_bridge.py"]),
 "테스트·E2E": loc(["tests/*.py","cvm_tests/*","kernel_tests/*"]),
}
total_loc = sum(assets.values())

# ---------- 2. recombination candidates (EST scores 0-10) ----------------------
# evidence E: BUILT+TESTED(VIRTUAL)=6, DESIGNED=2.   score = .35V + .25F + .25D + .15E
C = [
 ("A. 감사되는 음성명령 게이트: PET-Mirror→커널(허용목록·정책)→해시체인→머클 로그 고정→브라우저 검증", 8, 9, 9, 6, "BUILT+TESTED(VIRTUAL)"),
 ("B. 검증 가능한 해석 기록: PET-Mirror 판정을 로그에 커밋, 브라우저가 위·변조 검증",               6, 10, 8, 6, "BUILT+TESTED(VIRTUAL)"),
 ("C. 검증된 빌드: 조립 zip의 해시를 로그에 고정, 브라우저가 다운로드본과 대조",                      7, 9, 7, 2, "DESIGNED"),
 ("D. 커널 감사로그 브라우저 뷰어(WebCrypto로 체인 검증)",                                          6, 9, 7, 2, "DESIGNED"),
 ("E. 음성 승인 키릴리스: ACT + LEDGER_VERIFIED 둘 다 만족해야 키 방출",                            6, 8, 8, 2, "DESIGNED"),
 ("F. 사고비교 엔진이 생성기 전략(A/B)을 선택",                                                    4, 8, 5, 2, "DESIGNED"),
 ("G. 생성 수리루프가 커널 정책(JSON)을 작성·자체검증",                                              5, 6, 6, 2, "DESIGNED"),
]
cand = sorted(((round(.35*v+.25*f+.25*d+.15*e,2), n, st, v, f, d) for n,v,f,d,e,st in [(c[0],c[1],c[2],c[3],c[4],c[5]) for c in C]), reverse=True)

# ---------- 3. price model (EST) ----------------------------------------------
LOC_PER_DAY, RATE = 60, 500_000           # EST: delivered LOC/day incl. tests+review for security-sensitive code; KRW/day
days = total_loc / LOC_PER_DAY; replacement = days * RATE
haircut = {"REAL 증거(실사용·고객) 없음": .5, "독립 보안감사 없음": .5, "실제 HSM/CVM·벤더 루트 미연동": .7}
adj = replacement
for v in haircut.values(): adj *= v
tiers = [("Starter Kit (소스+문서, 지원 없음, 학습·PoC용)", 149_000), ("Developer License (소스, 1프로젝트, 보증 없음)", 690_000),
         ("Team License (감사 완료 + 실 KMS 어댑터 후에만 판매 가능)", 2_900_000)]

# ---------- 4. skills ---------------------------------------------------------
# fit(F)=이 작업과의 적합, ev(E)=이번 세션에서 실제 사용·검증됨, ease(C)=사용 비용 낮음 (EST 0-10)
S = {"joseon-ham": (9,10,7), "sigol-grade-gate": (9,10,9), "sigolmyeong-check": (7,3,9), "security-review": (8,4,6),
     "design:accessibility-review": (6,2,8), "code-review": (7,3,6), "skill-creator": (8,3,6), "dataviz": (4,2,8),
     "anthropic-skills:xlsx/pdf (납품물)": (5,2,7), "superme:*": (6,0,0)}   # superme: MCP 서버 연결 실패 => 사용 불가
sw = {k: round(.5*f+.3*e+.2*c,2) for k,(f,e,c) in S.items()}
combos = [("조선함 오케스트레이션 + 등급관문 + 커널게이트 (검증 납품 파이프라인)", ["joseon-ham","sigol-grade-gate"], 1.30),
          ("+ 시골명 거울(대외 글) → 판매용 안내·상품 설명", ["joseon-ham","sigol-grade-gate","sigolmyeong-check"], 1.20),
          ("+ 보안리뷰·코드리뷰 → 출시 전 감사 파이프라인", ["sigol-grade-gate","security-review","code-review"], 1.25),
          ("+ 접근성 점검 → 웹/PWA 출시 품질", ["design:accessibility-review","code-review"], 1.10),
          ("스킬 제작기 → 위 조합을 새 스킬로 재등록(스킬의 스킬)", ["skill-creator","joseon-ham","sigol-grade-gate"], 1.30)]
cw = sorted(((round(sum(sw[s] for s in m)/len(m)*syn,2), n, m, syn) for n,m,syn in combos), reverse=True)

out = []
P = out.append
P("# SIGOL 재조합·가중치·판매가치 보고 (코드로 계산)\n")
P(f"테스트: `{tests}`\n")
P("## 1. 보유 자산과 규모\n\n| 자산 | 비공백 줄 수 |\n|---|---:|")
for k,v in assets.items(): P(f"| {k} | {v} |")
P(f"| **합계** | **{total_loc}** |\n")
P("## 2. 재조합 후보 가중치 (EST)\n\n점수 = 0.35·가치 + 0.25·실현성 + 0.25·차별성 + 0.15·증거(BUILT+TESTED=6, DESIGNED=2). 입력값(가치·실현성·차별성)은 작성자 추정이며 시장 데이터가 아님.\n")
P("| 순위 | 점수 | 후보 | 상태 | 가치 | 실현성 | 차별성 |\n|---:|---:|---|---|---:|---:|---:|")
for i,(s,n,st,v,f,d) in enumerate(cand,1): P(f"| {i} | {s} | {n} | {st} | {v} | {f} | {d} |")
P("\n> 등급 관문 판정: 증거 축은 전부 **VIRTUAL**(이 샌드박스에서 실행). REAL 증거 0건이므로 가치 축은 최대 EXCELLENT. 후보 A는 'UNBELIEVABLE 후보'로만 기재.\n")
P("## 3. 판매 가치와 가격 (EST — 시장 검증 없음)\n")
P(f"- 대체비용(재개발) 추정: {total_loc}줄 ÷ {LOC_PER_DAY}줄/일 = **{days:.0f}인일** × ₩{RATE:,}/일 = **₩{replacement:,.0f}**")
P("- 감가(곱셈): " + ", ".join(f"{k} ×{v}" for k,v in haircut.items()) + f" → **₩{adj:,.0f}** (현 상태 자산가치 추정)")
P("\n| 라이선스 | 제안가(1건) |\n|---|---:|")
for n,p in tiers: P(f"| {n} | ₩{p:,} |")
P(f"\n- 위 가격은 **대체비용의 ~{149_000/replacement*100:.1f}% / {690_000/replacement*100:.1f}% / {2_900_000/replacement*100:.0f}%** 수준으로 잡은 보수적 가격이며, 실제 판매 0건이므로 가격 검증은 **UNVERIFIED**. 검증 방법: 위 가격표로 공개 후 전환 수 측정(REAL 증거).")
P("- 판매 전 필수: (1) 보안 제품으로 표기 금지 — 독립 감사 전까지 '개발 키트/참조 구현'으로만 판매, (2) 업로드 커널 ZIP의 저작권·라이선스 확인(제공자 권리 확인 필요), (3) HSM/KMS·실제 CVM은 미연동(BLOCKED)임을 명시.\n")
P("## 4. 스킬 가중치와 조합 (EST)\n\n스킬 점수 = 0.5·적합 + 0.3·이번 세션 실사용 검증 + 0.2·사용 용이. 조합 가중치 = 구성 스킬 평균 × 시너지(추정 1.1~1.3). 시너지 때문에 10을 넘을 수 있으며 **순위 비교용 상대값**이다(절대 점수 아님).\n")
P("| 스킬 | 점수 |\n|---|---:|")
for k,v in sorted(sw.items(), key=lambda x:-x[1]): P(f"| {k} | {v}" + (" (MCP 서버 연결 실패: 사용 불가)" if k=="superme:*" else "") + " |")
P("\n| 순위 | 조합 가중치 | 조합 | 구성 |\n|---:|---:|---|---|")
for i,(w,n,m,syn) in enumerate(cw,1): P(f"| {i} | {w} | {n} | {', '.join(m)} |")
P("")
(ROOT/"report"/"REPORT.md").write_text("\n".join(out), encoding="utf-8")
print("\n".join(out))
