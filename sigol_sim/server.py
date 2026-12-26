"""Real HTTP webhook endpoint (localhost only) for integration tests."""
import json, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from . import signing, processor

def make_server(db_path, secrets, faults=None, port=0):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0)); body = self.rfile.read(n)   # RAW bytes, before any parsing
            prov = self.path.rstrip("/").split("/")[-1]
            def reply(code, msg):
                b = json.dumps({"result": msg}).encode()
                self.send_response(code); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
            if prov not in secrets: return reply(404, "unknown_provider")
            if not signing.verify(prov, secrets[prov], body, dict(self.headers)): return reply(401, "bad_signature")
            c = processor.connect(db_path)
            try:
                code, msg = processor.process(c, signing.delivery_id(prov, dict(self.headers)), body, faults)
            except processor.Crash as e:
                code, msg = 500, "crash:" + str(e)
            finally: c.close()
            reply(code, msg)
    s = ThreadingHTTPServer(("127.0.0.1", port), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s
