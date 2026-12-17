"""Canonical terms with permanent numbers (T-0001...). Surface forms/aliases map to one ID.
This is the 'vocabulary dimension' that stage 1 collapses surface variants into."""
TERMS = [
 ("조선함",), ("시골길",), ("레이어","layer"), ("검증",), ("증거",), ("감사",), ("머클","merkle"), ("커널","kernel"), ("정책",),
 ("허용목록",), ("무결성",), ("해시","hash"), ("체인",), ("인증서",), ("증명",), ("조립기",), ("생성기",), ("수리루프",),
 ("브라우저","browser"), ("음성",), ("명령",), ("게이트",), ("확신도",), ("학습",), ("해석",), ("원문",), ("보고",), ("승인",),
 ("배포",), ("가격",), ("라이선스","license"), ("대체비용",), ("감가",), ("가설",), ("테스트","test"), ("실행",), ("기록",),
 ("이력",), ("잠금",), ("합성",), ("업무",), ("묶음",), ("층분리",), ("비파괴",), ("최약고리",), ("앵커","anchor"), ("로그","log"),
 ("서버","server"), ("클라이언트","client"), ("키릴리스",), ("상태기계",), ("전이",), ("폐기",), ("만료",), ("발급자",), ("신뢰",), ("경계",),
 ("TRACE",), ("ledger","레저"), ("SIGOL",), ("FastAPI",), ("pytest",), ("WebCrypto",), ("MCP",),
]
LEXICON = [{"id": f"T-{i + 1:04d}", "forms": list(forms)} for i, forms in enumerate(TERMS)]
FORM2ID = {f: t["id"] for t in LEXICON for f in t["forms"]}
FORM2ID_CF = {f.casefold(): t["id"] for t in LEXICON for f in t["forms"]}   # case-insensitive lookup (layout flips lose case)
