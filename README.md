![PROC-AI — BIAL procurement pilot for tender and vendor evaluation](docs/banner.svg)

<p align="center">
  <strong><a href="https://proc-ai-cyan.vercel.app/login">Open the live workspace</a></strong> &nbsp; · &nbsp;
  <a href="docs/guide.md#walk-through-t-demo-001">Follow the demo</a> &nbsp; · &nbsp;
  <a href="docs/guide.md#local-setup">Run locally</a> &nbsp; · &nbsp;
  <a href="docs/guide.md">Technical guide</a>
</p>

# PROC-AI

When a vendor quotes one price on a bid form and another on the pricing schedule, which one should count? And how do you explain that choice to someone reviewing the award six months later?

PROC-AI brings the original bids, the reviewers’ notes and the final scorecard together. A procurement team can trace a decision back to the tender rules, the document a reviewer checked and the reason they accepted or corrected a value.

> **This is a pilot with fictional vendors and documents.** The live workspace requires an assigned account. If you don’t have one, [run the demo on your own computer](#try-it-yourself). Please keep real bids and confidential records out of the pilot.

<details>
<summary><strong>See the actual scorecard from the demo</strong></summary>

![Clearview scores 91.33 and Nimbus scores 83.00. The scorecard shows the formulas, evidence references and excluded bid.](docs/scorecard.png)

</details>

## Three bids for one airport terminal

The sample tender, **T-DEMO-001**, covers daily cleaning of terminal concourses and gates. Sparkline submits the lowest quote. Clearview ranks first. Here’s what happened in between.

| Vendor | What the reviewer found | How it affected the result |
| --- | --- | --- |
| **Sparkline** | Its latest bid quoted ₹3.10 crore. The file in the bid-security slot was a promise to provide a guarantee later. | The reviewer marked the bid ineligible. Its price dropped out of the comparison. |
| **Nimbus** | The bid form showed ₹3.30 crore. The pricing schedule showed ₹3.45 crore. | The tender gave the schedule precedence. The reviewer recorded ₹3.45 crore as the lowest eligible price and kept both originals. |
| **Clearview** | Both documents showed ₹3.60 crore. A verified completion record earned full marks for past performance. | Clearview gave up 1.67 points on price but gained 10 on performance. |

### Why Clearview finished 8.33 points ahead

Both eligible vendors earned 4 out of 5 for technical capability and equipment. Nimbus had no verified history, so it received the tender’s published baseline of 15 out of 25 for past performance.

| Vendor | Price / 40 | Technical / 25 | Equipment / 10 | Performance / 25 | Total / 100 |
| --- | ---: | ---: | ---: | ---: | ---: |
| **Clearview** | 38.33 | 20 | 8 | 25 | **91.33** |
| Nimbus | 40.00 | 20 | 8 | 15 | **83.00** |

The lowest eligible bid earns all 40 price points. For Clearview, the calculation is `₹3.45 crore ÷ ₹3.60 crore × 40 = 38.33`. The scorecard recommends Clearview. The evaluation team still has to sign off, and an admin records the decision and the reasons behind it.

## How the team works together

- **Procurement admins** set the deadline in IST, define mandatory evidence and assign evaluators. Publishing locks the rules and scoring weights. The audit trail records deadline extensions.
- **Vendors** upload documents, enter prices and revise their bids before closing. Each version gets its own receipt. Vendors can retrieve their own submissions. Staff see the bid count while prices and files stay sealed.
- **Evaluators** review the latest timely submission after closing. They check eligibility before scoring, cite their sources and explain corrections. Changes to reviewed inputs clear previous sign-offs.

### What the software checks

PROC-AI uses **pypdf** to read text-based PDFs. It looks for amounts and checklist terms, flags conflicting totals and points reviewers to the file and page. A keyword match can miss context, and a scanned page may have no readable text. Reviewers inspect the originals and enter manual findings when needed.

Only reviewed values count. Pending and ineligible bids stay out of the price benchmark. The scorecard flags ties, and the app blocks the final decision until required reviews and sign-offs are complete.

## Try it yourself

**Windows** — [Download the Windows package](https://github.com/RishitDas0407/PROC-AI/raw/refs/heads/main/BIAL-Windows.zip), extract it and run `Start-BIAL.cmd` with Python 3.12 installed. Keep the terminal open for the generated passwords.

**macOS or Linux** — From the cloned repository with Python 3.12 installed, run

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python launch.py
```

Sign in locally as **Owner** and select **Load demo tender**. Before closing it, sign in as **Sparkline** and compare the two receipts. Then follow the [review walkthrough](docs/guide.md#walk-through-t-demo-001) to reproduce the scorecard. The hosted pilot already has the tender, so the loader is disabled there.

## For developers

Flask serves the [Jinja templates](templates/) and enforces access to tenders and downloads. The [Vercel entry point](api/index.py) uses PostgreSQL for persistent storage. The local demo uses SQLite and runs without a cloud account.

| If you want to… | Start here |
| --- | --- |
| Trace a score from evidence to award | [Review and scoring logic](app.py) · [Workflow tests](test_app.py) |
| Check the interface and permissions | [Chromium walkthrough](browser_test.py) · [Release checks](docs/guide.md#release-checks-and-build) |
| Set up a separate hosted pilot | [Vercel guide](docs/guide.md#vercel-setup) · [PostgreSQL verification](verify_vercel.py) |
| Operate a private Linux installation | [Installation guide](docs/guide.md#private-pilot-installation) · [Rollback steps](docs/guide.md#back-up-and-roll-back) |
