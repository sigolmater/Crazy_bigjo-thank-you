import asyncio, json, os, sys, tempfile, pathlib, shutil
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
SRV = "/home/user/Crazy_bigjo-thank-you/kernel/server.py"
R = []
def rec(name, ok, note=""): R.append((("PASS" if ok else "FAIL"), name, note)); 
async def call(s, tool, **a):
    try:
        r = await s.call_tool(tool, a)
        if r.isError: return {"_error": " ".join(getattr(c,"text","") for c in r.content)[:160]}
        sc = getattr(r, "structuredContent", None)
        if sc: return sc.get("result", sc)
        return json.loads(r.content[0].text)
    except Exception as e: return {"_error": repr(e)[:160]}
async def main():
    ws = pathlib.Path(tempfile.mkdtemp(prefix="kws_")); (ws/"a.txt").write_text("hello"); outside = pathlib.Path(tempfile.mkdtemp(prefix="kout_")); (outside/"secret.txt").write_text("s3cret")
    params = StdioServerParameters(command=sys.executable, args=[SRV])
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            tools = sorted(t.name for t in (await s.list_tools()).tools)
            rec("server starts over stdio; tools listed", tools == ["kernel_execute","kernel_hash_file","kernel_status","kernel_validate_policy"], str(tools))
            st = await call(s, "kernel_status"); rec("kernel_status", st.get("arbitrary_shell") is False and "actions" in st)
            good = json.dumps({"version":1,"workspace":str(ws),"allowed_actions":["runtime_facts"],"fail_closed":True})
            rec("policy valid accepted", (await call(s,"kernel_validate_policy",policy_json=good)).get("valid") is True)
            for name, bad in [("extra key", json.dumps({**json.loads(good),"x":1})), ("action not allowlisted", good.replace("runtime_facts","rm_rf")),
                              ("fail_closed false", good.replace("true","false")), ("garbage", "{nope")]:
                rec(f"policy rejects: {name}", (await call(s,"kernel_validate_policy",policy_json=bad)).get("valid") is False)
            e = await call(s,"kernel_execute",workspace=str(ws),action="runtime_facts"); rec("execute runtime_facts + audit record", "audit" in e, str(e.get("audit",e))[:80])
            e2 = await call(s,"kernel_execute",workspace=str(ws),action="workspace_status"); rec("execute workspace_status", "a.txt" in str(e2))
            rec("action outside allowlist rejected", "_error" in await call(s,"kernel_execute",workspace=str(ws),action="shell"))
            v = await call(s,"kernel_execute",workspace=str(ws),action="verify_audit"); rec("audit chain verifies (3 prior records)", v.get("result",{}).get("valid") is True and v["result"].get("records")==2, str(v.get("result")))
            h = await call(s,"kernel_hash_file",workspace=str(ws),relative_path="a.txt"); import hashlib
            rec("hash_file correct SHA-256", h.get("sha256")==hashlib.sha256(b"hello").hexdigest())
            for name, rel in [("../ traversal","../"+outside.name+"/secret.txt"),("absolute path",str(outside/"secret.txt")),("missing file","nope.txt")]:
                rec(f"hash_file rejects: {name}", "_error" in await call(s,"kernel_hash_file",workspace=str(ws),relative_path=rel))
            os.symlink(outside/"secret.txt", ws/"link.txt")
            rec("hash_file rejects symlink escape", "_error" in await call(s,"kernel_hash_file",workspace=str(ws),relative_path="link.txt"))
            for name, bad in [("home dir", str(pathlib.Path.home())), ("root", "/")]:
                rec(f"workspace rejects: {name}", "_error" in await call(s,"kernel_execute",workspace=bad,action="runtime_facts"))
            # --- tamper tests on the audit log
            log = ws/".sigol"/"audit.jsonl"; lines = log.read_text().splitlines()
            tampered = [json.loads(l) for l in lines]; tampered[1]["status"]="FAIL"; log.write_text("\n".join(json.dumps(x,sort_keys=True) for x in tampered)+"\n")
            t = await call(s,"kernel_execute",workspace=str(ws),action="verify_audit"); rec("tampered record detected", t.get("result",{}).get("valid") is False, str(t.get("result")))
            log.write_text("\n".join(lines)+"\n"); 
            log.write_text("\n".join(lines[:-1])+"\n"); tr = await call(s,"kernel_execute",workspace=str(ws),action="verify_audit")
            rec("tail truncation w/o anchor: NOT detected (known limitation, by design)", tr.get("result",{}).get("valid") is True)
            log.write_text("\n".join(lines)+"\ngarbage{\n"); g = await call(s,"kernel_execute",workspace=str(ws),action="verify_audit")
            rec("corrupt (non-JSON) log line => structured FAIL, log not extended", g.get("result",{}).get("valid") is False and g.get("audit",{}).get("appended") is False, str(g)[:110])
            # --- .sigol symlink: can audit writes be redirected outside the workspace?
            ws2 = pathlib.Path(tempfile.mkdtemp(prefix="kws2_")); os.symlink(outside, ws2/".sigol")
            x = await call(s,"kernel_execute",workspace=str(ws2),action="runtime_facts")
            leaked = (outside/"audit.jsonl").exists(); rec("audit log cannot be redirected outside workspace via .sigol symlink", not leaked, f"audit written outside={leaked}")
            # --- is the policy actually enforced by execute?
            pol_ws = pathlib.Path(tempfile.mkdtemp(prefix="kws3_"))
            await call(s,"kernel_validate_policy",policy_json=json.dumps({"version":1,"workspace":str(pol_ws),"allowed_actions":["runtime_facts"],"fail_closed":True}))
            p = await call(s,"kernel_execute",workspace=str(pol_ws),action="workspace_status",policy_json=json.dumps({"version":1,"workspace":str(pol_ws),"allowed_actions":["runtime_facts"],"fail_closed":True}))
            rec("policy ENFORCED over MCP (workspace_status not in policy)", "_error" in p, "executed despite policy" if "_error" not in p else "")
    for st,n,note in R: print(f"{st:4} {n}" + (f"  [{note}]" if note else ""))
    print("TOTAL", sum(1 for x in R if x[0]=="PASS"), "/", len(R))
asyncio.run(main())
