import io
import os
import tempfile
import unittest

tmp = tempfile.TemporaryDirectory()
os.environ["BIAL_MODE"] = "local"
os.environ["BIAL_DATA"] = tmp.name
import app as m


class Workflow(unittest.TestCase):
    def setUp(self):
        m.app.testing = True
        self.assertEqual(str(m.root), tmp.name)
        with m.sqlite3.connect(m.root / "workspace.db") as db:
            db.execute("DELETE FROM files")
            db.execute("DELETE FROM tenders")
        self.c = m.app.test_client()
        self.path = "/t/" + m.demo

    def post(self, path, code=302, **data):
        with self.c.session_transaction() as s:
            data["csrf"] = s["csrf"]
        response = self.c.post(path, data=data)
        self.assertEqual(
            response.status_code, code, response.get_data(as_text=True)[:1500]
        )
        return response

    def login(self, u):
        self.c.get("/login")
        self.post("/login", user=u, password=m.credentials[u])
        self.page("/")

    def page(self, path, *strings):
        response = self.c.get(path)
        self.assertEqual(response.status_code, 200)
        for s in strings:
            self.assertIn(s, response.text)
        return response.text

    def record(self):
        with m.sqlite3.connect(m.root / "workspace.db") as db:
            return m.json.loads(
                db.execute(
                    "SELECT data FROM tenders WHERE id=?", (self.path[3:],)
                ).fetchone()[0]
            )

    def action(self, a, code=302, **kw):
        self.post(self.path, code, action=a, revision=self.record()["revision"], **kw)

    def test_demo(self):
        self.login("Owner")
        self.post("/demo")
        self.post("/demo")
        self.page(self.path, "Close early", "Sealed bidding")
        t = self.record()
        self.assertEqual(len(t["bids"]["Sparkline"]), 2)
        file = "/file/" + t["bids"]["Sparkline"][-1]["files"][2]["id"]
        for u in ["Owner", "Admin", "Clearview", "Asha", "Dev"]:
            self.login(u)
            self.assertEqual(self.c.get(file).status_code, 403)
        self.login("Sparkline")
        self.assertTrue(self.c.get(file).data.startswith(b"%PDF"))
        self.assertNotIn("Nimbus", self.page(self.path, "Receipt"))
        self.login("Admin")
        self.post("/demo", 403)
        self.action("close", 403, reason="test")
        self.login("Owner")
        self.action("close", reason="test")
        self.action("award", 400, vendor="Clearview", reason="early")
        self.login("Dev")
        self.assertEqual(self.c.get(file).status_code, 403)
        self.login("Asha")
        self.assertEqual(self.c.get(file).status_code, 200)
        for v in t["bids"]:
            self.action("extract", vendor=v)
        bids = self.path + "?tab=bids"
        self.page(
            bids,
            "Missing evidence",
            "Placeholder letter",
            "Conflicting prices",
            "Nimbus-Bid-form.pdf",
            "Nimbus-Pricing-schedule.pdf",
            "₹33,000,000",
            "₹34,500,000",
        )
        for v, p in zip(t["bids"], [31000000, 36000000, 34500000]):
            bad = v == "Sparkline"
            self.action(
                "review",
                vendor=v,
                doc0="Correct" if v == "Nimbus" else "Confirm",
                doc1="Confirm",
                doc2="Reject" if bad else "Confirm",
                source0="p1 form",
                source1="p1 total",
                source2="p1 letter" if bad else "p1 guarantee",
                reason="Schedule governs",
                check0="Fail" if bad else "Pass",
                p0=p,
            )
            self.page(bids)
            if not bad:
                self.action(
                    "rate", vendor=v, r1=4, r2=4, source="Form p1 technical plan"
                )
        scores = self.path + "?tab=scores"
        self.page(
            scores, "Recommended · Clearview", "91.33", "83.00", "15.00", "Ineligible"
        )
        self.action("sign", reason="Recommend Clearview")
        self.action("rate", vendor="Nimbus", r1=5, r2=4, source="Revised p1")
        self.page(scores, "88.00", "Awaiting sign-off")
        self.login("Admin")
        self.action("award", 403, vendor="Clearview", reason="stale")
        self.login("Asha")
        self.action("rate", vendor="Nimbus", r1=4, r2=4, source="Rechecked p1")
        self.action("sign", reason="Recommend Clearview")
        self.login("Admin")
        self.page(scores, "Record final decision")
        self.action("award", vendor="Clearview", reason="Best score")
        self.page(
            self.path + "?tab=audit",
            "Sign-offs cleared",
            "Final decision",
            "Schedule governs",
            "Submitted v2",
        )
        self.page(scores, "91.33", "83.00", "Best score")
        self.assertEqual(self.record()["bids"], t["bids"])

    def test_new(self):
        self.login("Admin")
        self.page("/?new=1", "Save draft")
        fields = {
            "team": ["Dev", "Asha"],
            "price": 40,
            "performance": 25,
            "criteria": "Quality=34",
            "title": "Test",
            "scope": "Clean",
            "end": "2099-01-01T12:00",
            "docs": "Proof",
            "checks": "Certificate",
            "prices": "Labor",
            "test": "on",
        }
        self.post("/new", 400, **fields)
        fields["criteria"] = "Quality=35"
        self.path = self.post("/new", **fields).location.split("?")[0]
        self.action("publish")
        self.action("publish", 403)
        self.action("extend", end="2099-01-02T12:00", reason="Additional time")
        self.login("Orchid")
        self.action("submit", 400, p0=200)
        self.action("submit", 400, d0=(io.BytesIO(b"corrupt"), "proof.pdf"))
        for p in [200, 300]:
            self.action("submit", p0=p, d0=(io.BytesIO(b"corrupt"), "proof.pdf"))
        self.login("Owner")
        self.action("close", reason="test")
        self.login("Dev")
        self.action("extract", vendor="Orchid")
        self.page(self.path + "?tab=bids", "manual review required", "entered ₹300")
        self.action(
            "review",
            vendor="Orchid",
            doc0="Manual",
            source0="Original certificate",
            check0="Pass",
            p0=300,
            reason="Manual",
        )
        self.action("rate", vendor="Orchid", r2=3, source="Certificate")
        self.action("sign", 400, reason="early")
        self.login("Asha")
        self.action("rate", vendor="Orchid", r2=5, source="Certificate")
        self.page(self.path + "?tab=scores", "83.00")

    def test_tie(self):
        self.login("Owner")
        self.path = self.post(
            "/new",
            team="Dev",
            price=40,
            performance=25,
            criteria="Quality=35",
            title="Test",
            scope="Clean",
            end="2099-01-01T12:00",
            docs="Proof",
            checks="Certificate",
            prices="Labor",
            test="on",
        ).location.split("?")[0]
        self.action("publish")
        for u in ["Nimbus", "Orchid"]:
            self.login(u)
            self.action("submit", p0=200, d0=(io.BytesIO(b"proof"), "proof.txt"))
        self.login("Owner")
        self.action("close", reason="test")
        self.login("Dev")
        for u in ["Nimbus", "Orchid"]:
            self.action("extract", vendor=u)
            self.action(
                "review",
                vendor=u,
                doc0="Manual",
                source0="Certificate",
                check0="Pass",
                p0=200,
                reason="Read original",
            )
            self.action("rate", vendor=u, r2=4, source="Certificate")
        scores = self.path + "?tab=scores"
        self.page(scores, "Tie ·")
        self.action("sign", reason="Tied")
        self.login("Owner")
        self.action("history", vendor="Orchid", score=5, source="Contract 1")
        self.page(scores, "Recommended · Orchid", "93.00", "Awaiting sign-off")
        self.action("history", vendor="Orchid", score="none", source="Wrong vendor")
        self.login("Dev")
        self.action("sign", reason="No award due to unresolved tie")
        self.login("Admin")
        self.action("award", vendor="No award", reason="Tie")
        self.page(scores, "Final decision · No award")
        self.action("history", 403, vendor="Orchid", score=5, source="Late")

    def test_resolution(self):
        self.login("Owner")
        self.post("/demo")
        if self.record()["decision"]:
            # Each case needs a fresh tender.
            self.fail("Test isolation failed")
        self.action("close", reason="Review checks")
        self.login("Asha")
        data = {
            "vendor": "Nimbus",
            "doc0": "Confirm",
            "doc1": "Confirm",
            "doc2": "Confirm",
            "source0": "form p1",
            "source1": "schedule p1",
            "source2": "security p1",
            "check0": "Pass",
            "reason": "schedule governs",
            "p0": 34500000,
        }
        self.action("review", 400, **data)
        self.action("extract", vendor="Nimbus")
        self.action("review", 400, **data)
        data["doc0"] = "Correct"
        self.action("review", 400, **{**data, "p0": 33000000})
        self.action("sign", 400, reason="unresolved")
        self.action("review", **data)
        r = self.record()["reviews"]["Nimbus"]
        self.assertEqual((r["original"], r["prices"]), ([33000000], [34500000]))
        self.post(
            self.path,
            400,
            action="rate",
            vendor="Nimbus",
            revision=0,
            r1=4,
            r2=4,
            source="stale",
        )


class PostgresTrust(unittest.TestCase):
    def test_root_bundle(self):
        import ssl
        from unittest.mock import patch

        import certifi

        self.assertGreater(
            ssl.create_default_context(cafile=certifi.where()).cert_store_stats()[
                "x509_ca"
            ],
            0,
        )
        for override in ("", "C:/pilot roots/trusted.pem"):
            with (
                patch.dict(
                    os.environ,
                    DATABASE_URL="postgresql://localhost/test?sslmode=require",
                    PGSSLROOTCERT=override,
                ),
                patch("psycopg.connect") as connect,
            ):
                m.connect_postgres()
                self.assertEqual(connect.call_args.kwargs["sslmode"], "verify-full")
                self.assertEqual(
                    connect.call_args.kwargs["sslrootcert"], override or certifi.where()
                )
