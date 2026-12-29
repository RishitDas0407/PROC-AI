# PROC-AI · BIAL Tender and Vendor Evaluation Workspace

**[Open the live workspace](https://proc-ai-cyan.vercel.app/login)** · [Try the fictional tender](docs/guide.md#walk-through-t-demo-001) · [Run locally](docs/guide.md#local-setup) · [Developer guide](docs/guide.md)

PROC-AI helps procurement teams answer two questions before awarding a contract. **Which bids meet the requirements? Which eligible bid offers the best value under the published rules?** The workspace connects each recommendation to the original documents, reviewer decisions and scoring calculations.

> **Pilot access** — Sign in with your assigned account. Use fictional documents and prices only. To explore independently, [start a local demo on Windows](docs/guide.md#windows-quick-start).

## Why the lowest quote didn’t win

In the fictional **Terminal cleaning services** tender (`T-DEMO-001`), three vendors submit bids. The lowest quote is ₹3.10 crore. After reviewing the evidence, the team has two eligible bids, and the higher-priced one ranks first.

| Vendor | What the reviewer finds | Effect on the evaluation |
| --- | --- | --- |
| Sparkline | The latest submission, v2, contains a placeholder letter in the bid-security slot. | The reviewer rejects the evidence. ₹3.10 crore is excluded from the price benchmark. |
| Nimbus | Page 1 of the bid form says ₹3.30 crore. Page 1 of the pricing schedule says ₹3.45 crore. | The published rule gives precedence to the schedule. The reviewer records the correction, making ₹3.45 crore the lowest eligible price. |
| Clearview | Both documents agree on ₹3.60 crore. A verified completion record earns 5/5 for past performance. | The performance advantage outweighs the price difference. |

### How the scorecard reaches 91.33

Both eligible vendors receive 4/5 for technical capability and equipment. Nimbus has no verified performance history, so the tender’s 60% baseline gives it 15 of 25 points.

| Rank | Vendor | Price / 40 | Technical / 25 | Equipment / 10 | Performance / 25 | Total / 100 |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 1 | **Clearview** | 38.33 | 20 | 8 | 25 | **91.33** |
| 2 | Nimbus | 40.00 | 20 | 8 | 15 | **83.00** |

Clearview earns **38.33 price points** from `(3.45 ÷ 3.60) × 40`. It gives up 1.67 points on price and gains 10 on performance, finishing **8.33 points ahead**. The evaluation team reviews the recommendation and signs off before an administrator records the decision.

<details>
<summary>View the scorecard from the fictional browser test</summary>

![PROC-AI scorecard showing the reviewed price benchmark, evaluator ratings and performance points for Clearview and Nimbus](docs/scorecard.png)

</details>

## From publication to award

| Stage | Responsible role | What happens in the workspace |
| --- | --- | --- |
| Publish | Procurement admin | Defines scope, IST deadline, required files, eligibility checks and price lines. Weights must total 100. Publication locks the rubric and the audit trail records deadline extensions. |
| Submit | Vendor | Uploads mandatory files and enters every price line. Each revision creates a separate receipt. Vendors can retrieve their own versions. |
| Open sealed bids | Procurement admin and assigned evaluators | Before closing, staff can see the bid count while files and prices stay sealed. After closing, reviewers evaluate the latest timely version. |
| Verify | Assigned evaluator | Checks file and page references, resolves discrepancies and documents manual findings. Original submissions remain available alongside reviewed values. |
| Score | Evaluation team | Excludes pending and ineligible bids from the price benchmark. Averages evaluator ratings out of five and scales each average to its criterion weight. Flags ties and incomplete reviews. |
| Decide | Evaluation team and procurement admin | Changes to reviewed inputs clear prior sign-offs. Once all assigned evaluators sign, an admin records an award or no-award decision with a rationale. |

## How document review works

The application uses **pypdf**, currency patterns and checklist keywords to suggest findings from text-based PDFs. A filled upload slot alone cannot establish eligibility. Reviewers can confirm, correct, reject or manually enter findings, with a source and reason. Scanned or unreadable pages require manual review.

Only human-reviewed values feed the scorecard. The audit trail records reviewer decisions, sign-offs and the final rationale. See the [scoring and review logic](app.py) for implementation details.

## Architecture and verification

| Component | Implementation |
| --- | --- |
| Web interface | Flask, Jinja [templates](templates/), [CSS and JavaScript](static/) |
| Hosted pilot | [Vercel Python Function](api/index.py) with Neon PostgreSQL for accounts, bids, files and audit history |
| Local demo | Python and SQLite with generated test accounts and a [Windows launcher](Start-BIAL.cmd) |
| Regression coverage | [Workflow tests](test_app.py), [Chromium walkthrough](browser_test.py), [PostgreSQL persistence](verify_vercel.py) and [release checks](test_release.py) |

For installation, testing and recovery, see the [Vercel instructions](docs/guide.md#vercel-setup), [release checks](docs/guide.md#release-checks-and-build) and [private hosting guide](docs/guide.md#private-pilot-installation).
