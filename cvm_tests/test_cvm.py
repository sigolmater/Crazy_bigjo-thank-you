import base64, io, os, sys, zipfile, itertools, unittest
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cvm_backend import merkle
from cvm_backend.states import Session, S, TransitionError
from cvm_backend.certs import validate_chain, CertError
from cvm_backend.attestation import Policy, verify_evidence, canonical, AttestationError
from cvm_backend.keyrelease import release_key, LocalDevKMS, KeyReleaseDenied
from cvm_backend.assembler import assemble, resolve, static_check, AssemblyError

NOW = datetime.now(timezone.utc)


def mk(cn, issuer_cert=None, issuer_key=None, ca=False, days=(-1, 30), h=hashes.SHA384()):
    key = ec.generate_private_key(ec.SECP384R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])
    b = (x509.CertificateBuilder().subject_name(name)
         .issuer_name(issuer_cert.subject if issuer_cert else name).public_key(key.public_key())
         .serial_number(x509.random_serial_number())
         .not_valid_before(NOW + timedelta(days=days[0])).not_valid_after(NOW + timedelta(days=days[1]))
         .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True))
    return b.sign(issuer_key or key, h), key


def pem(c): return c.public_bytes(serialization.Encoding.PEM).decode()


def pki():
    root, rk = mk("root", ca=True)
    inter, ik = mk("inter", root, rk, ca=True)
    leaf, lk = mk("leaf", inter, ik)
    return root, inter, leaf, lk


def evidence(leaf, lk, inter, **over):
    rep = dict(kind="cpu", nonce="n1", measurement="m-good", tcb=7, advisories=[])
    rep.update(over)
    sig = lk.sign(canonical(rep), ec.ECDSA(hashes.SHA384()))
    return {"report": rep, "signature": sig.hex(), "chain": [pem(leaf), pem(inter)]}


class TestStates(unittest.TestCase):
    def test_happy_path(self):
        s = Session()
        for st in (S.CPU_VERIFIED, S.GPU_VERIFIED, S.LEDGER_VERIFIED, S.KEY_RELEASED, S.RUNNING, S.TERMINATED):
            s.to(st)
    def test_skip_rejected(self):
        with self.assertRaises(TransitionError): Session().to(S.KEY_RELEASED)
    def test_failed_is_terminal(self):
        s = Session(); s.to(S.FAILED)
        with self.assertRaises(TransitionError): s.to(S.CPU_VERIFIED)


class TestCerts(unittest.TestCase):
    def test_valid(self):
        root, inter, leaf, _ = pki()
        self.assertEqual(validate_chain([leaf, inter], [root]), leaf)
    def test_untrusted_root(self):
        _, inter, leaf, _ = pki(); other, _ = mk("other", ca=True)
        with self.assertRaises(CertError): validate_chain([leaf, inter], [other])
    def test_expired(self):
        root, rk = mk("root", ca=True); leaf, _ = mk("l", root, rk, days=(-30, -1))
        with self.assertRaises(CertError): validate_chain([leaf], [root])
    def test_revoked(self):
        root, inter, leaf, _ = pki()
        with self.assertRaises(CertError): validate_chain([leaf, inter], [root], {leaf.serial_number})
    def test_leaf_cannot_be_ca_issuer(self):
        root, rk = mk("root", ca=True); notca, nk = mk("notca", root, rk, ca=False)
        leaf, _ = mk("leaf", notca, nk)
        with self.assertRaises(CertError): validate_chain([leaf, notca], [root])
    def test_forged_signature(self):
        root, inter, leaf, _ = pki(); evil, ek = mk("evil", ca=True)
        forged, _ = mk("leaf", inter, ek)   # claims issuer 'inter' but signed by another key
        with self.assertRaises(CertError): validate_chain([forged, inter], [root])


class TestAttestation(unittest.TestCase):
    def setUp(self):
        self.root, self.inter, self.leaf, self.lk = pki()
        self.pol = Policy({"m-good"}, 5, {"ADV-1"}, [self.root])
    def ok(self, **o): return verify_evidence(evidence(self.leaf, self.lk, self.inter, **o), self.pol, "n1", "cpu")
    def test_accept(self): self.assertEqual(self.ok()["tcb"], 7)
    def test_bool_flag_has_no_effect(self):
        ev = evidence(self.leaf, self.lk, self.inter); ev["report"]["signature_verified"] = True
        with self.assertRaises(AttestationError):   # report mutated after signing -> bad sig
            verify_evidence(ev, self.pol, "n1", "cpu")
    def test_tampered_report(self):
        ev = evidence(self.leaf, self.lk, self.inter); ev["report"]["tcb"] = 99
        with self.assertRaises(AttestationError): verify_evidence(ev, self.pol, "n1", "cpu")
    def test_replay_nonce(self):
        with self.assertRaises(AttestationError): verify_evidence(evidence(self.leaf, self.lk, self.inter), self.pol, "other", "cpu")
    def test_bad_measurement(self):
        with self.assertRaises(AttestationError): self.ok(measurement="evil")
    def test_low_tcb(self):
        with self.assertRaises(AttestationError): self.ok(tcb=1)
    def test_advisory(self):
        with self.assertRaises(AttestationError): self.ok(advisories=["ADV-1"])
    def test_wrong_kind(self):
        with self.assertRaises(AttestationError): verify_evidence(evidence(self.leaf, self.lk, self.inter), self.pol, "n1", "gpu")
    def test_garbage_fails_closed(self):
        with self.assertRaises(AttestationError): verify_evidence({}, self.pol, "n1", "cpu")


class TestMerkle(unittest.TestCase):
    def test_inclusion_all_sizes(self):
        for n in range(1, 18):
            L = [bytes([i]) * 3 for i in range(n)]; root = merkle.mth(L)
            for i in range(n):
                p = merkle.inclusion_proof(i, L)
                self.assertTrue(merkle.verify_inclusion(L[i], i, n, p, root), (n, i))
                self.assertFalse(merkle.verify_inclusion(b"x", i, n, p, root))
    def test_consistency_all_sizes(self):
        for n in range(1, 18):
            L = [bytes([i]) for i in range(n)]
            for m in range(1, n + 1):
                p = merkle.consistency_proof(m, L)
                self.assertTrue(merkle.verify_consistency(m, n, merkle.mth(L[:m]), merkle.mth(L), p), (m, n))
    def test_consistency_detects_rewrite(self):
        L = [bytes([i]) for i in range(8)]; p = merkle.consistency_proof(3, L)
        fake_old = merkle.mth([b"a", b"b", b"c"])
        self.assertFalse(merkle.verify_consistency(3, 8, fake_old, merkle.mth(L), p))
    def test_known_vector_empty_and_single(self):
        self.assertEqual(merkle.mth([]).hex(), "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855")
        self.assertEqual(merkle.mth([b""]).hex(), "6e340b9cffb37a989ca544e6bb780a2c78901d3fb33738768511a30617afa01d")


class TestKeyRelease(unittest.TestCase):
    def test_denied_before_ledger(self):
        s = Session(); s.to(S.CPU_VERIFIED)
        with self.assertRaises(KeyReleaseDenied): release_key(s, LocalDevKMS(), "k", {})
        self.assertEqual(s.state, S.CPU_VERIFIED)
    def test_released_after_ledger(self):
        s = Session()
        for st in (S.CPU_VERIFIED, S.GPU_VERIFIED, S.LEDGER_VERIFIED): s.to(st)
        self.assertEqual(len(release_key(s, LocalDevKMS(), "k", {})), 32)
        self.assertEqual(s.state, S.KEY_RELEASED)


class TestAssembler(unittest.TestCase):
    def test_dependency_order(self):
        o = resolve(["MOD-07"]); self.assertLess(o.index("MOD-01"), o.index("MOD-07"))
    def test_unknown_module(self):
        with self.assertRaises(AssemblyError): resolve(["MOD-99"])
    def test_all_modules_assemble_and_zip(self):
        z = zipfile.ZipFile(io.BytesIO(assemble([f"MOD-{i:02d}" for i in range(1, 11)])))
        self.assertIn("cvm/attestation.py", z.namelist())
    def test_static_checker_catches_bad_code(self):
        bad = "import pickle\nsignature_verified = True\nrequests.get(u, verify=False)\neval('1')\n"
        self.assertEqual(len(static_check(bad, "x")), 4)
    def test_assembly_rejects_bad_extra_source(self):
        with self.assertRaises(AssemblyError): assemble(["MOD-01"], extra_sources={"cvm/x.py": "signature_verified = True"})


class TestApi(unittest.TestCase):
    def test_endpoints(self):
        from fastapi.testclient import TestClient
        from cvm_backend.api import app
        c = TestClient(app)
        self.assertEqual(c.get("/health").json(), {"status": "ok"})
        r = c.post("/assemble", json={"modules": ["MOD-07"]}).json()
        self.assertEqual(r["order"][0], "MOD-01")
        self.assertEqual(c.post("/assemble", json={"modules": ["MOD-99"]}).status_code, 422)


if __name__ == "__main__":
    unittest.main()


class TestGenerator(unittest.TestCase):
    class Fake:
        def __init__(self, outs): self.outs, self.seen = outs, []
        def generate(self, spec, feedback):
            self.seen.append(list(feedback)); return self.outs[min(len(self.seen) - 1, len(self.outs) - 1)]

    def test_repairs_after_feedback(self):
        from cvm_backend.generator import generate_with_repair
        g = self.Fake([{"a.py": "signature_verified = True"}, {"a.py": "x = 1"}])
        files, rounds, hist = generate_with_repair(g, "spec")
        self.assertEqual(rounds, 2); self.assertTrue(g.seen[1])      # issues were fed back
        self.assertEqual(files["a.py"], "x = 1")
    def test_gives_up_fail_closed(self):
        from cvm_backend.generator import generate_with_repair
        with self.assertRaises(AssemblyError):
            generate_with_repair(self.Fake([{"a.py": "eval('1')"}]), "spec", 2)
    def test_generate_endpoint_blocked(self):
        from fastapi.testclient import TestClient
        from cvm_backend.api import app
        self.assertEqual(TestClient(app).post("/generate").status_code, 503)
