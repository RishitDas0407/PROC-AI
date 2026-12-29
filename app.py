import io
import itertools
import json
import os
import re
import secrets
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from flask import (
    Flask,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    send_file,
    session,
)
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
from werkzeug.security import check_password_hash
from werkzeug.utils import secure_filename

from accounts import admins, panel, users, vendors

app = Flask(__name__)
postgres = os.getenv("BIAL_STORAGE") == "postgres" or os.getenv("VERCEL") == "1"
production = postgres or os.getenv("BIAL_MODE") == "production"
root = Path(os.getenv("BIAL_DATA", app.instance_path))
auth = root / "accounts.json"
hashfile = root / "hashes.json"
if postgres:
    key = os.environ["BIAL_SECRET_KEY"]
    if len(key) < 32 or not os.getenv("DATABASE_URL"):
        raise RuntimeError(
            "Set DATABASE_URL and a dedicated BIAL_SECRET_KEY of 32+ characters"
        )
elif production:
    key = os.environ["BIAL_SECRET_KEY"]
    if (
        not os.getenv("BIAL_DATA")
        or not root.is_absolute()
        or len(key) < 32
        or auth.exists()
    ):
        raise RuntimeError(
            "Require dedicated absolute BIAL_DATA and a strong BIAL_SECRET_KEY"
        )
    if root.resolve().is_relative_to(Path(app.static_folder or "static").resolve()):
        raise RuntimeError("Private data cannot be served as static assets")
    credentials = json.loads(hashfile.read_text())
    if set(credentials) != set(users) or any(
        not h.startswith("scrypt:") for h in credentials.values()
    ):
        raise RuntimeError("Invalid account hashes")
else:
    if os.getenv("BIAL_MODE", "local") != "local" or hashfile.exists():
        raise RuntimeError("Invalid local workspace")
    root.mkdir(mode=0o700, exist_ok=True)
    if not auth.exists():
        auth.write_text(
            json.dumps(
                {u: secrets.token_urlsafe(10) for u in users + ["key"]}, indent=2
            )
        )
    credentials = json.loads(auth.read_text())
    key = credentials["key"]
app.config.update(
    SECRET_KEY=key,
    SESSION_COOKIE_SECURE=production,
    SESSION_COOKIE_NAME="__Host-bial" if production else "session",
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    MAX_CONTENT_LENGTH=(4 if postgres else 24) * 1024 * 1024,
    SESSION_COOKIE_SAMESITE="Strict",
)
ist = timezone(timedelta(hours=5, minutes=30))
demo = "T-DEMO-001"
if not postgres:
    with sqlite3.connect(root / "workspace.db") as db:
        if db.execute("PRAGMA user_version").fetchone()[0] > 1:
            raise RuntimeError("Unsupported database version")
        db.executescript("""
        BEGIN IMMEDIATE;
        CREATE TABLE IF NOT EXISTS tenders(id TEXT PRIMARY KEY, data TEXT);
        CREATE TABLE IF NOT EXISTS files(id TEXT PRIMARY KEY, tender TEXT, vendor TEXT, name TEXT, body BLOB);
        PRAGMA user_version=1;
        COMMIT;
        """)


def connect_postgres():
    import certifi
    import psycopg

    return psycopg.connect(
        os.environ["DATABASE_URL"],
        connect_timeout=10,
        sslmode="verify-full",
        sslrootcert=os.getenv("PGSSLROOTCERT") or certifi.where(),
        prepare_threshold=None,
    )


def query(statement, params=()):
    # Statements are application constants. Both drivers bind values separately.
    return g.db.execute(statement.replace("?", "%s") if postgres else statement, params)


def matches_password(user, password):
    if postgres:
        row = query("SELECT hash FROM pilot_accounts WHERE name=?", (user,)).fetchone()
        return bool(row and check_password_hash(row[0], password))
    if production:
        return check_password_hash(credentials[user], password)
    return secrets.compare_digest(credentials[user].encode(), password.encode())


def check(ok, message="Access denied", code=400):
    if not ok:
        abort(code, description=message)


@app.before_request
def setup():
    g.user = session.get("user")
    if request.method == "POST":
        check(
            request.form.get("csrf")
            and request.form.get("csrf") == session.get("csrf"),
            code=403,
        )
    if not postgres:
        g.db = sqlite3.connect(root / "workspace.db", timeout=15)
        if request.method == "POST":
            g.db.execute("BEGIN IMMEDIATE")
    elif (
        request.endpoint not in ("static", "logout", "login")
        or request.method == "POST"
    ):
        g.db = connect_postgres()
    session.setdefault("csrf", secrets.token_hex(16))
    if request.endpoint not in ("login", "static") and not g.user:
        return redirect("/login")


@app.teardown_request
def finish(error):
    if "db" in g:
        g.db.close()


@app.after_request
def secure(response):
    response.headers.update(
        {
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; form-action 'self'",
        }
    )
    return response


@app.errorhandler(400)
@app.errorhandler(403)
@app.errorhandler(413)
def error(e):
    return render_template("base.html", error=e.description), e.code


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = request.form["user"]
        check(
            u in users and matches_password(u, request.form["password"]),
            "Invalid login",
            403,
        )
        session.clear()
        session["user"] = u
        session.permanent = production
        return redirect("/")
    return render_template("login.html", users=users)


@app.post("/logout")
def logout():
    session.clear()
    return redirect("/login")


def stamp(ts):
    return datetime.fromtimestamp(ts, ist).strftime("%d %b %Y · %H:%M:%S IST")


def state(t):
    if t["decision"]:
        return "Decided"
    if not t["published"]:
        return "Draft"
    return "Open" if time.time() < t["end"] else "Review"


def visible(t):
    return g.user in admins or (
        t["published"]
        and (
            g.user in t["team"]
            or (g.user in vendors and (state(t) == "Open" or g.user in t["bids"]))
        )
    )


def get(tid):
    lock = " FOR UPDATE" if postgres and request.method == "POST" else ""
    row = query("SELECT data FROM tenders WHERE id=?" + lock, (tid,)).fetchone()
    check(row, code=403)
    t = json.loads(row[0])
    check(visible(t), code=403)
    return t


def log(t, event, actor=None):
    t["audit"].append([stamp(time.time()), actor or g.user, event])


def save(t, tab="overview"):
    query(
        "INSERT INTO tenders(id,data) VALUES (?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data,updated=now()"
        if postgres
        else "INSERT OR REPLACE INTO tenders VALUES (?,?)",
        (t["id"], json.dumps(t)),
    )
    g.db.commit()
    return redirect("/t/" + t["id"] + "?tab=" + tab)


def required(key):
    value = request.form[key].strip()
    check(value, "Complete all required fields.")
    return value


def lines(key):
    items = [s.strip() for s in required(key).splitlines() if s.strip()]
    check(items and len(set(items)) == len(items), "Use distinct entries.")
    return items


def deadline():
    try:
        return datetime.fromisoformat(required("end")).replace(tzinfo=ist).timestamp()
    except ValueError:
        abort(400, "Invalid date")


def number(x, low=1, high=10**13):
    check(
        re.fullmatch("[0-9]{1,14}", str(x)) and low <= int(x) <= high,
        f"Enter a whole number from {low} to {high}.",
    )
    return int(x)


def blank(tid, title, scope, end, docs, checks, prices, weights, team, test):
    return {
        "id": tid,
        "title": title,
        "scope": scope,
        "end": end,
        "docs": docs,
        "checks": checks,
        "prices": prices,
        "weights": weights,
        "team": team,
        "test": test,
        "published": False,
        "bids": {},
        "reviews": {},
        "ratings": {},
        "history": {},
        "signed": [],
        "audit": [],
        "decision": None,
        "revision": 0,
    }


@app.post("/new")
def create():
    check(g.user in admins, code=403)
    team = request.form.getlist("team")
    check(
        team and len(team) == len(set(team)) and set(team) <= set(panel),
        "Assign at least one evaluator.",
    )
    weights = {
        "Price": number(required("price"), 1, 100),
        "Performance": number(required("performance"), 1, 100),
    }
    for row in lines("criteria"):
        name, _, value = row.rpartition("=")
        name = name.strip()
        check(name and name not in weights, "Use unique criterion names with =weight.")
        weights[name] = number(value.strip(), 1, 100)
    check(sum(weights.values()) == 100, "Weights must total 100.")
    tid = "T-" + secrets.token_hex(3).upper()
    end = deadline()
    check(end > time.time(), "Choose a future deadline.")
    t = blank(
        tid,
        required("title"),
        required("scope"),
        end,
        lines("docs"),
        lines("checks"),
        lines("prices"),
        weights,
        team,
        "test" in request.form,
    )
    log(t, "Draft created")
    return save(t)


def submit(t, v, prices, uploads):
    files = []
    for slot, (name, body) in zip(t["docs"], uploads):
        check(body and name, "All mandatory files are required.")
        fid = secrets.token_hex(12)
        query("INSERT INTO files VALUES(?,?,?,?,?)", (fid, t["id"], v, name, body))
        files.append({"id": fid, "name": name, "slot": slot})
    now = time.time()
    check(now < t["end"], "Deadline passed.")
    versions = t["bids"].setdefault(v, [])
    receipt = secrets.token_hex(8).upper()
    versions.append({"receipt": receipt, "at": now, "files": files, "prices": prices})
    log(t, f"Submitted v{len(versions)} · receipt {receipt}", v)


@app.get("/file/<fid>")
def download(fid):
    row = query("SELECT tender,vendor,name FROM files WHERE id=?", (fid,)).fetchone()
    check(row, code=403)
    tid, v, name = row
    t = get(tid)
    check(
        g.user == v
        or (g.user in admins + t["team"] and state(t) in ["Review", "Decided"]),
        code=403,
    )
    return send_file(
        io.BytesIO(blob(fid)),
        download_name=name,
        as_attachment=True,
        mimetype="application/octet-stream",
    )


def blob(fid):
    return query("SELECT body FROM files WHERE id=?", (fid,)).fetchone()[0]


def pdf(v, slot, line):
    out = io.BytesIO()
    # Only fixed ASCII demo strings are drawn. No image processing is needed.
    writer = PdfWriter()
    page = writer.add_blank_page(width=595, height=842)
    font = DictionaryObject(
        {
            NameObject("/" + k): NameObject("/" + val)
            for k, val in {
                "Type": "Font",
                "Subtype": "Type1",
                "BaseFont": "Helvetica",
            }.items()
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
    )
    lines = [
        v + " / " + slot,
        "T-DEMO-001 | Terminal cleaning | FICTIONAL SAMPLE",
        line,
        "Technical plan: three shifts. Equipment: six scrubbers.",
    ]
    content = DecodedStreamObject()
    content.set_data(
        "".join(
            f"BT /F1 12 Tf 50 {750 - i * 55} Td ({text}) Tj ET\n"
            for i, text in enumerate(lines)
        ).encode("ascii")
    )
    page.replace_contents(content.flate_encode())
    writer.write(out)
    return out.getvalue()


@app.post("/demo")
def load_demo():
    check(not production and g.user == "Owner", code=403)
    if g.db.execute("SELECT 1 FROM tenders WHERE id=?", (demo,)).fetchone():
        return redirect("/t/" + demo)
    return save(fictional_tender())


def fictional_tender():
    t = blank(
        demo,
        "Terminal cleaning services",
        "Daily cleaning of terminal concourses and gates. The pricing schedule total governs discrepancies. Security requires an issued bank guarantee.",
        time.time() + 604800,
        ["Bid form", "Pricing schedule", "Bid security"],
        ["Bank guarantee"],
        ["Contract total"],
        {"Price": 40, "Technical": 25, "Equipment": 10, "Performance": 25},
        ["Asha"],
        True,
    )
    t["published"] = True
    log(t, "Demo published · rules locked")
    t["history"]["Clearview"] = [
        5,
        "Verified fictional contract CV-24 · completion certificate",
        "Owner",
    ]
    log(t, "Clearview · verified 5/5 · CV-24")
    for v, a, b in [
        ("Sparkline", 320, 320),
        ("Sparkline", 310, 310),
        ("Clearview", 360, 360),
        ("Nimbus", 330, 345),
    ]:
        evidence = (
            "Placeholder letter only. Security to follow."
            if a == 310
            else "Bank guarantee issued by Fictional Bank, ref BG-410."
        )
        values = [f"Total: INR {a * 100000}", f"Total: INR {b * 100000}", evidence]
        submit(
            t,
            v,
            [a * 100000],
            [
                (v + "-" + s.replace(" ", "-") + ".pdf", pdf(v, s, x))
                for s, x in zip(t["docs"], values)
            ],
        )
    return t


def extract(t, b):
    findings: list[dict] = []
    totals = set()
    for f in b["files"]:
        pages = []
        try:
            reader = PdfReader(io.BytesIO(blob(f["id"])))
            for p in reader.pages:
                pages.append(p.extract_text().strip()[:30000])
        except Exception:  # noqa: BLE001 - malformed PDFs must fall back to manual review
            pages = []
        rows = []
        for i, text in enumerate(pages, 1):
            hits = re.findall(
                r"(?i)(?:₹|INR|Rs\.?|total\s*[:=]?)\s*([\d,]+(?:\.\d+)?)\s*(crore|cr\b|lakh)?",
                text,
            )
            amounts = []
            for val, unit in hits:
                try:
                    amount = round(
                        float(val.replace(",", ""))
                        * ({"lakh": 100000, "": 1}.get(unit.lower(), 10000000)),
                        2,
                    )
                    if 0 < amount <= 10**14:
                        amounts.append(amount)
                        totals.add(amount)
                except ValueError:
                    pass
            matches = [s for s in t["checks"] if s.lower() in text.lower()]
            rows.append(
                {"page": i, "amounts": amounts, "matches": matches, "text": text[:600]}
            )
        warnings = []
        if not pages or not all(pages):
            warnings.append("Unreadable page or file · manual review required")
        if f["slot"].lower() == "bid security" and not any(r["matches"] for r in rows):
            warnings.append("Missing security evidence · verify the guarantee")
        elif not any(r["matches"] or r["amounts"] for r in rows):
            warnings.append("No matching evidence or price detected")
        findings.append({"rows": rows, "warnings": warnings})
    return {
        "files": findings,
        "conflict": len(totals) > 1,
        "missing": [
            s
            for s in t["checks"]
            if not any(s in r["matches"] for f in findings for r in f["rows"])
        ],
    }


def invalidate(t):
    if t["signed"]:
        log(t, "Sign-offs cleared · inputs changed")
    t["signed"] = []
    t["revision"] += 1


def status(t, v):
    return t["reviews"].get(v, {}).get("status", "Pending")


def scoring(t):
    eligible = [v for v in t["bids"] if status(t, v) == "Eligible"]
    issues = [v + " · pending review" for v in t["bids"] if status(t, v) == "Pending"]
    rows = []
    for v in eligible:
        price = sum(t["reviews"][v]["prices"])
        floor = min(sum(t["reviews"][k]["prices"]) for k in eligible)
        parts = []
        for name, w in t["weights"].items():
            if name == "Price":
                pts = floor / price * w
                formula = f"{floor:,} ÷ {price:,} × {w}"
            elif name == "Performance":
                if v in t["history"]:
                    rating, source, by = t["history"][v]
                    formula = f"{rating} ÷ 5 × {w} · {source} ({by})"
                    pts = rating * w / 5
                else:
                    formula = f"No verified history · baseline 60% × {w}"
                    pts = 0.6 * w
            else:
                ratings = t["ratings"].get(v, {})
                if not all(u in ratings for u in t["team"]):
                    issues.append(
                        v
                        + " · ratings needed from "
                        + ", ".join(u for u in t["team"] if u not in ratings)
                    )
                    break
                vals = [ratings[u]["scores"][name] for u in t["team"]]
                avg = sum(vals) / len(vals)
                formula = f"mean({', '.join(map(str, vals))}) = {avg:g} ÷ 5 × {w}"
                pts = avg * w / 5
            parts.append((name, formula, pts))
        else:
            rows.append((v, sum(x[2] for x in parts), parts))
    rows.sort(key=lambda x: -x[1])
    ties = [
        a[0] + " / " + b[0]
        for a, b in itertools.pairwise(rows)
        if round(a[1], 2) == round(b[1], 2)
    ]
    return rows, list(dict.fromkeys(issues)), ties


def review(t, v, b):
    r = t["reviews"].setdefault(v, {})
    check("suggest" in r, "Run extraction before reviewing this bid.")
    findings = r["suggest"]
    evidence = []
    for i, f in enumerate(b["files"]):
        result = required("doc" + str(i))
        check(result in ["Confirm", "Correct", "Reject", "Manual"])
        evidence.append([result, required("source" + str(i))])
    checks = [required("check" + str(i)) for i in range(len(t["checks"]))]
    check(set(checks) <= {"Pass", "Fail", "Pending"})
    prices = [
        number(required("p" + str(i))) if request.form.get("p" + str(i)) else None
        for i in range(len(t["prices"]))
    ]
    outcome = "Pending"
    if "Fail" in checks or any(x[0] == "Reject" for x in evidence):
        outcome = "Ineligible"
    elif "Pending" not in checks and all(prices):
        outcome = "Eligible"
    reason = required("reason")
    if outcome == "Eligible":
        for i, item in enumerate(findings["files"]):
            if item["warnings"]:
                check(
                    evidence[i][0] in ("Manual", "Correct"),
                    "Resolve flagged files with Manual or Correct and cite the evidence.",
                )
        if findings["conflict"] or findings["missing"]:
            check(
                any(d[0] in ("Correct", "Manual") for d in evidence),
                "Resolve conflicting prices or missing evidence with a correction or manual finding.",
            )
        if t["id"] == demo:
            amounts = {
                n for page in findings["files"][1]["rows"] for n in page["amounts"]
            }
            if len(amounts) == 1:
                check(
                    sum(n for n in prices if n is not None) in amounts,
                    "The demo requires the reviewed pricing schedule total.",
                )
    data = {
        "receipt": b["receipt"],
        "original": b["prices"],
        "status": outcome,
        "evidence": evidence,
        "checks": checks,
        "prices": prices,
        "reason": reason,
        "by": g.user,
    }
    r.update(data)
    t["ratings"].pop(v, None)
    log(t, v + " · review · " + json.dumps(data, ensure_ascii=False))
    invalidate(t)


@app.post("/t/<tid>")
def act(tid):
    t = get(tid)
    a = required("action")
    u = g.user
    admin = u in admins
    evaluator = u in t["team"]
    s = state(t)
    f = request.form
    if a == "publish":
        check(admin and s == "Draft", code=403)
        check(t["end"] > time.time(), "Choose a future deadline.")
        t["published"] = True
        log(t, "Published · rules locked · " + stamp(t["end"]))
    elif a in ("extend", "close"):
        check(s == "Open" and admin, code=403)
        old = t["end"]
        if a == "close":
            check(t["test"] and u == "Owner", code=403)
            t["end"] = time.time()
        else:
            t["end"] = deadline()
            check(t["end"] > old, "Choose a later deadline.")
        log(
            t,
            a
            + " · "
            + stamp(old)
            + " → "
            + stamp(t["end"])
            + " · "
            + required("reason"),
        )
    elif a == "submit":
        check(s == "Open" and u in vendors, code=403)
        prices = [number(required("p" + str(i))) for i in range(len(t["prices"]))]
        uploads = []
        for i in range(len(t["docs"])):
            file = request.files.get("d" + str(i))
            if not file or not file.filename:
                abort(400, "Attach the mandatory file for " + t["docs"][i] + ".")
            uploads.append((secure_filename(file.filename), file.read()))
        submit(t, u, prices, uploads)
        flash("Submission sealed. Your receipt is below.")
    else:
        check(s == "Review" and (admin or evaluator), code=403)
        check(
            str(t["revision"]) == f.get("revision"),
            "Inputs changed. Reload the tender before continuing.",
        )
        v = f.get("vendor", "")
        if a in ["extract", "review", "rate", "history"]:
            check(v in t["bids"])
            b = t["bids"][v][-1]
            if a == "extract":
                r = t["reviews"].setdefault(v, {})
                if "suggest" not in r:
                    r["suggest"] = extract(t, b)
                    log(t, v + " · extracted latest PDFs")
                    if "status" in r:
                        r["status"] = "Pending"
                        t["ratings"].pop(v, None)
                    invalidate(t)
            elif a == "history":
                check(admin, code=403)
                source = required("source")
                if f.get("score") == "none":
                    t["history"].pop(v, None)
                else:
                    t["history"][v] = [number(required("score"), 0, 5), source, u]
                log(t, v + " · performance " + required("score") + " · " + source)
                invalidate(t)
            elif a == "review":
                check(evaluator, code=403)
                review(t, v, b)
            else:
                check(evaluator and status(t, v) == "Eligible", code=403)
                scores = {
                    k: number(required("r" + str(i)), 0, 5)
                    for i, k in enumerate(t["weights"])
                    if k not in ["Price", "Performance"]
                }
                record = {"scores": scores, "source": required("source")}
                t["ratings"].setdefault(v, {})[u] = record
                log(t, v + " · ratings " + json.dumps(record, ensure_ascii=False))
                invalidate(t)
            flash(
                {
                    "review": "Review saved",
                    "extract": "Extraction complete",
                    "rate": "Ratings saved",
                    "history": "Performance record updated",
                }[a]
                + " · "
                + v
            )
            return save(t, "bids#" + v)
        rows, issues, _ties = scoring(t)
        check(not issues, "Complete all reviews and ratings.")
        if a == "sign":
            check(evaluator and u not in t["signed"], code=403)
            t["signed"].append(u)
            log(
                t,
                "Signed evaluation revision "
                + str(t["revision"])
                + " · "
                + required("reason"),
            )
        elif a == "award":
            check(admin and set(t["signed"]) == set(t["team"]), code=403)
            check(v in ["No award"] + [x[0] for x in rows])
            t["decision"] = v + " · " + required("reason")
            log(t, "Final decision · " + t["decision"])
        else:
            abort(400)
        return save(t, "scores")
    return save(t)


@app.context_processor
def context():
    u = g.user
    return {
        "production": production,
        "upload_limit": 4 if postgres else 24,
        "user": u,
        "admin": u in admins,
        "vendor": u in vendors,
        "panel": panel,
        "state": state,
        "stamp": stamp,
        "role": (
            "Procurement admin"
            if u in admins
            else "Vendor"
            if u in vendors
            else "Evaluator"
        ),
        "status": status,
        "money": lambda n: f"₹{n:,.0f}",
    }


@app.get("/")
def home():
    items = [
        json.loads(x[0])
        for x in g.db.execute(
            "SELECT data FROM tenders ORDER BY updated DESC"
            if postgres
            else "SELECT data FROM tenders ORDER BY rowid DESC"
        )
    ]
    items = [t for t in items if visible(t)]
    return render_template(
        "home.html",
        items=items,
        counts={
            s: sum(state(t) == s for t in items) for s in ["Open", "Review", "Decided"]
        },
    )


@app.get("/t/<tid>")
def detail(tid):
    t = get(tid)
    opened = state(t) in ["Review", "Decided"] and g.user not in vendors
    tab = request.args.get("tab", "overview")
    check(
        tab == "overview" or (opened and tab in ["bids", "scores", "audit"]), code=403
    )
    return render_template(
        "detail.html",
        t=t,
        opened=opened,
        tab=tab,
        evaluator=g.user in t["team"],
        results=scoring(t) if opened else None,
    )


if __name__ == "__main__":
    if production:
        raise RuntimeError("Use production.py")
    print("Local logins:")
    for u in users:
        print(u, credentials[u])
    app.run()
