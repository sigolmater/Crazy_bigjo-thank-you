"""M01: asset inventory from the real repo (read-only). Status values come from recorded test results, not guesses."""
import json, os, re
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = [  # id, name, dir, test dir, status, known defects, revalidation
 ("A-01","PET-Mirror engine","petmirror","tests","CONFIRMED","synthetic lexicon only; real STT untested","real STT samples"),
 ("A-02","CVM backend + web","cvm_backend","cvm_tests","PARTIAL","KMS dev-only; ledger in memory; /generate 503","real HSM/KMS, persistence"),
 ("A-03","Universal Kernel (patched)","kernel","kernel_tests","PARTIAL","upload ZIP rights/licence unconfirmed; truncation needs ledger anchor","licence check"),
 ("A-04","Layered workspace","layers","layers_tests","PARTIAL","in-memory state","persistence"),
 ("A-05","Numbered units","units","units_tests","PARTIAL","synthetic benchmark; units not faster than vector","real data"),
 ("A-06","Android app (design)","android-app",None,"PLANNED","no SDK; never built","build + device test"),
 ("A-07","Business/webhook simulator","sigol_sim","sigol_sim_tests","PARTIAL","vendor docs not fetched (proxy); E1 only","fetch official docs; independent review"),
]
def loc(d):
    n = 0
    for r, _, fs in os.walk(os.path.join(ROOT, d)):
        if "node_modules" in r or "__pycache__" in r: continue
        n += sum(len(open(os.path.join(r, f), errors="ignore").read().splitlines()) for f in fs if f.endswith((".py", ".js", ".html", ".kt")))
    return n
def tests(d):
    if not d: return 0
    return sum(len(re.findall(r"^\s*def test_", open(os.path.join(r, f)).read(), re.M)) for r, _, fs in os.walk(os.path.join(ROOT, d)) for f in fs if f.startswith("test_") and f.endswith(".py"))
def build():
    out = []
    for i, n, d, t, st, kd, rv in ASSETS:
        out.append({"ASSET_ID": i, "NAME": n, "LOCATION": d, "LOC": loc(d) if os.path.isdir(os.path.join(ROOT, d)) else 0,
                    "EXISTING_TESTS": tests(t), "CURRENT_STATUS": st, "KNOWN_DEFECTS": kd, "REVALIDATION_REQUIRED": rv, "EXTERNAL_EVIDENCE": "none (E1 at best)"})
    out.append({"ASSET_ID": "A-99", "NAME": "Notion docs, MCP servers, other plugins, past logs", "CURRENT_STATUS": "UNKNOWN",
                "KNOWN_DEFECTS": "not enumerated in this run; MCP servers listed as failed to connect: asana, atlassian, intercom, slack, hubspot, superme, zindex"})
    return out
if __name__ == "__main__":
    inv = build(); os.makedirs(os.path.join(ROOT, "sigol_sim", "out"), exist_ok=True)
    json.dump(inv, open(os.path.join(ROOT, "sigol_sim", "out", "inventory.json"), "w"), ensure_ascii=False, indent=1)
    for a in inv: print(a["ASSET_ID"], a["NAME"], a.get("LOC"), a.get("EXISTING_TESTS"), a["CURRENT_STATUS"])
