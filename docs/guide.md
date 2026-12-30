# PROC-AI setup and pilot guide

[Back to the project overview](../README.md) · [Open the live workspace](https://proc-ai-cyan.vercel.app/login)

PROC-AI uses Flask with PostgreSQL on Vercel and SQLite for local demos. Procurement staff publish a locked rubric, vendors submit versioned bids, and assigned evaluators review PDF evidence after closing. The scorecard explains each calculation. The team signs off before an admin records the award or no-award decision.

**Use fictional data only.** The included terminal cleaning case demonstrates how an invalid security document and a conflicting price affect the ranking.

| Goal | Start here |
| --- | --- |
| Try it on Windows | [Download BIAL-Windows.zip](https://github.com/RishitDas0407/PROC-AI/raw/refs/heads/main/BIAL-Windows.zip) and follow the Windows steps below |
| Run from source | [Local setup](#local-setup) |
| Reproduce Clearview 91.33 and Nimbus 83.00 | [Demo walkthrough](#walk-through-t-demo-001) |
| Verify changes and rebuild the packages | [Release checks](#release-checks-and-build) |
| Host a private pilot | [Download BIAL-release.zip](https://github.com/RishitDas0407/PROC-AI/raw/refs/heads/main/BIAL-release.zip) and follow the [installation and rollback guide](#private-pilot-installation) |

## Vercel setup

Use the repository root on `main`. The Python Function in `api/index.py` runs Flask in production mode. PostgreSQL stores password hashes, tenders, receipts, audit events and private PDFs between invocations. The app never uses Vercel's temporary disk as the database. Use a separate database for each environment.

1. Create an empty, dedicated managed PostgreSQL database, for example on Neon. Choose a region near your Vercel function. Keep the connection strings private. Use a standard TLS PostgreSQL URL with a publicly trusted certificate. The application verifies the host and certificate.
2. Generate a unique signing secret in a private terminal with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Save it in a password manager. Use the same secret across redeployments.
3. Clone this repo and initialize the database **once** from a trusted terminal. For Windows PowerShell with Python 3.12 installed, run

```powershell
git clone https://github.com/RishitDas0407/PROC-AI.git
cd PROC-AI
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe setup_vercel.py
```

On Linux or macOS follow [local setup](#local-setup) through dependency installation, then run `python setup_vercel.py` instead of starting the local app. The command prompts privately for missing variables. Supply the direct database URL with permission to create tables and your signing secret. Existing environment variables take precedence. The command creates the fictional TEST tender and eight accounts in one transaction. Store the passwords shown once in a vault. Repeating setup fails safely. Never run this command during builds or in deployment logs.

**Neon certificate errors on Windows.** Run `git pull --ff-only` and `.\.venv\Scripts\python.exe -m pip install --upgrade -r requirements.txt` before retrying setup. Use the direct connection URL from Neon with pooling turned off for initialization. Keep the pooled URL for Vercel. The driver verifies the hostname and certificate chain against the certifi CA bundle. If your organization uses a private CA, set `PGSSLROOTCERT` to the full path of an approved PEM trust bundle supplied by IT. Do not disable TLS verification.

4. In [Vercel Import](https://vercel.com/new), select **RishitDas0407/PROC-AI**, root directory `./`, framework **Other**. Use the checked-in `vercel.json` and automatic Python dependency installation. Leave build and install command overrides empty. Do not run Waitress or the ZIP builder on Vercel.
5. Add the two sensitive variables below in project settings for **Production**. Keep production credentials out of preview deployments. If you need previews, use a separate database, signing key and fictional seed.
6. Restrict all pilot domains, including the production domain, to approved users with Vercel Deployment Protection or an approved private gateway. Confirm your plan supports protection of production URLs. Rate-limit POST /login at the edge. Keep the project inaccessible to the public during setup.
7. Deploy and open the generated HTTPS address. Sign in as Owner, open **Terminal cleaning services** and follow [the walkthrough](#walk-through-t-demo-001). The in-app loader stays disabled. After changing environment variables, redeploy.

| Vercel variable | Value |
| --- | --- |
| `DATABASE_URL` | Pooled connection URL to the initialized database. Use a restricted runtime role with SELECT on pilot_accounts, SELECT/INSERT/UPDATE on tenders, and SELECT/INSERT on files. |
| `BIAL_SECRET_KEY` | Random signing secret of at least 32 characters. |

The hosted form allows **4 MiB per submission including multipart overhead** to stay below the Vercel Function payload limit. Use small text PDFs. A large upload can be rejected at the edge. Vercel sets the app mode through the entry point. No BIAL_DATA directory, local account files or custom port are needed.

**Verification and rollback.** With the development dependencies installed, run `python verify_vercel.py` on Linux with PGHOST pointing to a local PostgreSQL Unix socket and a test role allowed to create databases. It tests the entry point in Chromium and drops only its randomly named test database. Before hosting changes, take a managed database snapshot. To roll back, restrict access, restore the last compatible Vercel deployment and verify sign-in and receipts. Vercel rollback does not revert PostgreSQL. If needed, restore a snapshot to a separate database, update DATABASE_URL and redeploy. For a first deployment, disable routing and revoke the runtime credentials.

## Windows quick start

1. Install Python 3.12 and extract the entire Windows ZIP into a writable folder.
2. Double-click **Start-BIAL.cmd**. The first run downloads dependencies.
3. Keep the terminal open. Select **Owner** in the browser and enter the generated password beside Owner in the terminal. Choose **Load demo tender**.
4. Press Ctrl+C in the terminal when finished. Relaunch from the same folder to keep your data.

If Chrome reports a refused connection, use the address printed by the running launcher on that PC. The port can change each time. A loopback address such as `127.0.0.1` always points to the computer running the browser.

## Local setup

From a terminal with Git and Python 3.12 installed, run

```sh
git clone https://github.com/RishitDas0407/PROC-AI.git
cd PROC-AI
```

On macOS or Linux, continue with

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

On Windows use `python -m venv .venv` and `.venv\Scripts\Activate.ps1` for the first two steps. Open http://127.0.0.1:5000 and use the local passwords printed in the startup terminal. Sign out to switch accounts, or use separate browser profiles.

- **Owner** is a procurement admin with demo loading and TEST early-close access. **Admin** handles ordinary procurement actions.
- **Asha** and **Dev** are evaluators. Asha is assigned to the demo.
- **Sparkline, Clearview, Nimbus and Orchid** are independent vendors. Orchid starts without submissions.

SQLite stores tenders, audit events, original file bytes and submission versions in `instance/workspace.db`. The local account passwords and signing key persist in `instance/accounts.json`. Keep this directory private. Restarting preserves data. Set the BIAL_DATA environment variable to a new empty directory before starting to create a separate workspace. Loading the demo again simply reopens the same tender, even after an award.

## Walk through T-DEMO-001

1. Sign in as Owner. In the private pilot open **Terminal cleaning services** directly. In local mode only, choose **Load demo tender**. Check the three-vendor count and sealed notice. To inspect receipts before closing, sign in as Sparkline and expand both versions. Download sample PDFs from the receipts. Leave all demo bids unchanged for the expected results.
2. As Owner, open Terminal cleaning services and choose **Close early · TEST**. This is irreversible. Other tenders close automatically at their IST deadline.
3. As Asha, open **Document review**. Choose **Extract PDFs** separately for each vendor. Follow the download links and check page 1 of each PDF. Each decision needs a page and finding, for example “p1 — issued guarantee BG-410”. Extraction only suggests values. Confirm each valid file, use Correct for a discrepancy, Reject for an invalid file, or Manual for independent inspection. Document the reason for each review.
4. Use these decisions and enter whole rupee amounts without separators.

| Vendor | Bid form | Pricing schedule | Bid security | Bank guarantee | Reviewed INR | Example reason |
|---|---|---|---|---|---:|---|
| Sparkline v2 | Confirm | Confirm | Reject | Fail | 31000000 | Placeholder letter on p1, no guarantee |
| Clearview | Confirm | Confirm | Confirm | Pass | 36000000 | Both totals match, guarantee verified |
| Nimbus | Correct | Confirm | Confirm | Pass | 34500000 | Nimbus-Bid-form.pdf p1 shows 33000000, Nimbus-Pricing-schedule.pdf p1 governs at 34500000 |

5. **Save review** for each. For each eligible vendor enter 4 for Technical and 4 for Equipment, cite the respective bid form p1 and its three shifts and six scrubbers, and **Save ratings**. A missing rating prevents sign-off. Saving a fresh document review clears that vendor's ratings. Any reviewed input change clears prior sign-offs.
6. Open **Scorecard**. Sparkline v1 remains in the receipts. Only v2 is reviewed and its rejection excludes ₹3.10 crore. Clearview earns 3.45 ÷ 3.60 × 40 + 20 + 8 + 25 = **91.33**. Nimbus earns 40 + 20 + 8 + 15 = **83.00**. Clearview has a verified 5/5 completion record. Nimbus receives the locked 60% baseline on the 25-point performance criterion because no verified history exists.
7. Sign off with the team's reasoning. To exercise recalculation before recording the award, change Nimbus Technical to 5 and save ratings. Its score rises to 88 and the signature clears. Restore 4 and sign again. As Admin, read the **Audit trail** for the team's recommendation and record the final choice and rationale on **Scorecard**. The recommendation never awards automatically. All assigned evaluators must sign. A tie requires human resolution and can lead to no award.

## Create a separate tender

As Admin, select Create tender. Use one entry per line and short literal phrases for evidence checks. Price and performance weights plus the rated criteria must total 100. Choose at least one evaluator and mark TEST if early closing is needed. Review the draft before publishing. The rules then lock. Deadline extensions require a reason while bidding remains open.

As Orchid, submit every required file and positive whole-INR line (24 MiB locally or 4 MiB on Vercel including multipart overhead). A revision is another complete submission. Once closed, admins can verify or withdraw tender-specific performance records under Document review. Evaluators make a shared eligibility determination and supply individual ratings from 0 through 5. Prices are summed across reviewed lines. Equal displayed totals are flagged. All decisions are final once recorded.

## Release checks and build

Use Python 3.12 on Linux, with Chromium on PATH or the Playwright browser installed below. Run from the source checkout. The browser tests create independent, temporary local workspaces with fictional identities. Expected parser warnings come from deliberately unreadable fixtures.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
command -v chromium || python -m playwright install --with-deps chromium
python -m pip check
ruff check *.py
ruff format --check *.py
mypy --check-untyped-defs --ignore-missing-imports *.py
node --check static/forms.js
python -m unittest -v
python browser_test.py
VIEWPORT=375 python browser_test.py
pip-audit --disable-pip --no-deps -r requirements.lock
python build_release.py
python verify_pilot.py
```

The build compiles all Jinja templates for validation and checks the ZIP contents. BIAL-release.zip contains the Waitress service and Linux dependency lock. BIAL-Windows.zip contains the local launcher. Neither includes a database or credentials. Node is only needed for the JavaScript syntax check. The dependency audit uses the complete pinned Linux runtime list.

## Private pilot installation

Use only fictional data on a dedicated Linux host with Python 3.12, venv, unzip, a trusted package mirror or PyPI access during installation, and a persistent encrypted local filesystem for SQLite, uploads and backups. Use one service instance under an unprivileged account. Keep the data directory outside the release and web roots. Restrict access to named pilot participants through a private network or VPN and a trusted HTTPS reverse proxy. Forward only the pilot hostname to the loopback listener, preserve the Host header, rate-limit login, and allow 25 MiB requests. Never expose Waitress directly. The application limit is 24 MiB per request.

Set BIAL_MODE to production, BIAL_DATA to an absolute **new** directory whose parent exists, and BIAL_SECRET_KEY to an independent random secret of at least 32 characters from the host secret manager. Keep it stable across restarts. BIAL_PORT is optional and defaults to 8080. The example uses 18080. Run from the directory containing the deployment ZIP in a private terminal with session logging disabled. Do not run accounts.py separately or create the data directory first.

```sh
set -eu
umask 077
mkdir "$HOME/bial-pilot-v1"
unzip BIAL-release.zip -d "$HOME/bial-pilot-v1"
cd "$HOME/bial-pilot-v1"
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.lock
python -m pip check
export BIAL_MODE=production
export BIAL_PORT=18080
export BIAL_DATA="$HOME/bial-pilot-data"
# Inject BIAL_SECRET_KEY through the host secret manager before continuing.
: "${BIAL_SECRET_KEY:?Missing pilot signing secret}"
python setup_pilot.py
```

The offline setup command creates a private staging directory, provisions eight unique random passwords, migrates SQLite, creates the published TEST tender T-DEMO-001 and commits three vendor bids (four versions and twelve PDFs). The directory is renamed into place on success. Existing paths are refused. Save the once-displayed passwords immediately in an approved vault and distribute individually to authorized testers. Keep the unused Dev and Orchid accounts in the vault unless testing access boundaries. Setup stores only scrypt hashes. No passwords or database are shipped. Normal startup never seeds data. The demo button and POST /demo remain disabled, including for Owner.

The tender closes seven days after initialization. To reproduce the recommendation without waiting, follow [the tender walkthrough](#walk-through-t-demo-001) using Owner for early close and Asha for review. Leave the submitted versions unchanged. The setup preloads no reviewer judgments or award.

### Start or upgrade after hosting approval

Configure the service supervisor with the same user, working directory, private umask and environment. The import below is the repeatable migration command for schema version 1. It preserves the original tables and rejects newer schemas. Use the virtual environment from the release being started.

```sh
.venv/bin/python -c 'import production'
.venv/bin/python production.py
```

On the host check `curl -fsS http://127.0.0.1:18080/login`. Verify the HTTPS hostname, private network restriction and sign-in through the reverse proxy before inviting participants. The service requires Secure, HttpOnly, SameSite=Strict session cookies. The release verification script runs the packaged server on a disposable loopback port with Chromium and test credentials. It does not validate the host proxy or certificate.

### Back up and roll back

1. Before an upgrade, block pilot ingress and stop the service. Keep the prior release, environment and secret version. Snapshot the entire private directory on encrypted storage, including hashes, database and any SQLite sidecar files. For a local copy use `cp -a "$BIAL_DATA" "$HOME/bial-backup-v1"` with a new destination. Verify the backup before proceeding.
2. Install the next release in a separate directory. Never rerun the pilot initializer on upgrade. If verification fails, stop the new service and keep ingress blocked. Preserve the failed data for diagnosis. Restore the snapshot into a new directory with `cp -a "$HOME/bial-backup-v1" "$HOME/bial-restored-v1"`. Repoint the supervisor to the previous working directory and virtual environment, set BIAL_DATA to the restored absolute path and restore its signing secret.
3. Start the previous release, verify sign-in, receipts and the last recorded audit entry against the snapshot, then reopen private ingress. Changes after the snapshot require reconciliation. For a first installation with no prior service, keep it stopped, remove pilot routing, revoke pilot access and quarantine the dedicated volume according to retention policy.

SQLite holds the original bytes, receipts, reviews and audit history. Keep hashes, session keys, database and backups private. Use encrypted volumes and restrict administrative access. Sealing and immutability are application-level controls. Operators with database access can change records. This pilot has no external identity management, malware scanner, tamper-proof audit storage or isolated PDF processing. Use fictional data until the organization has reviewed these controls. PDF suggestions use currency patterns and keyword matches. Inspect originals for negation, unrelated amounts and missing context. There is no OCR. Treat downloads as untrusted.
