# IIAP Checker

Rates one AI system's EU AI Act risk tier from a fact sheet, with the evidence behind every finding, so a human assessor can check it and sign off. It rates both sides: the vendor (provider duties) and the buyer (deployer duties). The project brief is [CLAUDE.md](CLAUDE.md).

This is the MVP: the rules file, an evaluator and a test runner. There is no document reading, LLM call, n8n workflow or user interface yet.

## Status

- All six known-answer test cases pass (89 checks), and 108 unit tests pass.
- The test cases were written alongside the rules, so passing shows the tool does what it was designed to do.
- On the third-party [AI Act Evaluation Benchmark](benchmarks/ai_act_evaluation_benchmark/README.md) (339 synthetic scenarios, fact sheets written blind), the settled tier matched the label in 113 of 339 cases (33%). Most misses trace to labels that depart from the Act's text; 5 are rules gaps and 6 fact-sheet errors. The tool returned high risk or prohibited for none of the 183 scenarios labelled limited or minimal.
- 31 provisions cited in the rules file are still `unverified` against the Official Journal. `iiap check-rules` lists them, and every finding that rests on one says so.
- Not legal advice. The tool gathers facts and routes them; a person makes every judgement call.

## Quick start

Python 3.12 or later.

```sh
python3.12 -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/pytest                        # all tests
.venv/bin/python tests/run_cases.py     # the six test cases and what each returned
.venv/bin/iiap evaluate tests/cases/02_cv_ranking/facts.json --summary
.venv/bin/iiap check-rules              # check the rules file, list references still to verify
```

`iiap evaluate` prints the JSON result; `--summary` prints a readable version and `--as-of YYYY-MM-DD` sets the assessment date. Install in editable mode or run from the checkout: the tool reads `rules/` and `schemas/` from the repository.

## What is where

| Path | What it is |
|---|---|
| `rules/eu_ai_act.yaml` | The decision tree, B0 to B8. All rule logic lives here and nowhere else, so the n8n front end can read the same file. |
| `schemas/rules.schema.json` | The shape of the rules file. Any front end can check the file against it before reading it. |
| `schemas/fact_sheet.schema.json` | The evaluator's input: one AI system's facts, each with an evidence tag. |
| `schemas/result.schema.json` | The evaluator's output. |
| `src/iiap/logic.py` | Three-valued condition logic (true, false, unknown). |
| `src/iiap/rules.py` | Loads the rules file and checks every reference in it. |
| `src/iiap/evaluate.py` | Walks a fact sheet through the rules and builds the result. |
| `src/iiap/report.py`, `src/iiap/cli.py` | The readable summary and the `iiap` command. |
| `tests/cases/` | The brief's four test cases and their two variants, each a `facts.json` and an `expected.yaml`. |
| `tests/run_cases.py` | Runs the cases and prints what each returned. |

## How a rating works

1. **Facts in.** The fact sheet answers the questions listed under `facts` in the rules file. Each answer is `documentary` (quoted from a source document, with its location), `inferred` (with the reasoning shown) or `unread` (needed but not found). A fact the sheet leaves out counts as unread.
2. **The walk.** Branches run in the order B0, B1, B3, B4, B5, B2, B6, B7, B8. B2 (does the buyer become the provider?) runs after B4 and B5 because Art. 25 only bites once the system is high risk.
3. **Three-valued logic.** Every condition comes out true, false or unknown. An unread fact is unknown, never "no". It only matters where it could change the answer: if a system makes no decisions about people, an unread social-scoring fact changes nothing and the result stays final.
4. **Outcomes.** A settled outcome applies its tier, duties, caveats and exit. A human call (`human_call` in the rules) is never answered by the tool: the result lists the question, the facts behind it and what each answer leads to, and the walk carries on with the result marked provisional.
5. **Exits.** Not an AI system, out of scope, or banned: the walk stops after that branch and the result records why. Purely personal use takes out the deployer only (Art. 2(10)); the provider's duties still apply.

## Reading a result

- `headline`: the legal tier and the date it applies from, never a score. Other settled tiers follow ("also ..."). If anything is open, it says how many human calls and unread facts remain, and which more serious tier is still possible.
- `status`: `final`, or `provisional` while a human call is open or an unread fact could change the result.
- `tiers` (settled), `possible_tiers` (waiting on a human call or a fact) and `exits`.
- `duties.provider` and `duties.deployer`, each with the outcomes that triggered it and the date it applies from.
- `human_calls`: the question, the facts behind it, the evidence to request (such as the provider's documented Art. 6(3) assessment) and what yes and no lead to.
- `evidence_needed`: unread facts that could change the result, and the outcomes that need them.
- `caveats`: transition rules, such as Art. 111(2) for systems already on the market before 2 Dec 2027.
- `flags`: other laws to check, such as GDPR. Flags only; there is no GDPR assessment yet.
- `failure_impact`: "how bad if it fails", in plain notes, reported apart from the tier.
- `findings`: every outcome that applies, needs a human call or is undetermined, with its reason, its evidence tag (the weakest tag among the facts it used), those facts, its legal references and whether it rests on an unverified one.
- `trace`: every outcome of every branch, with its result and the facts it read (`null` means unread). Out-of-scope results keep their trace too.
- `provenance`: the rules version and sha256, the fact sheet's sha256 (of its canonical JSON), the assessment date and the evaluator version, so a later change to the product or the rules can trigger a re-assessment.

## Verification status of the law

Every legal reference carries `verified` or `unverified`. Verified means checked against the Official Journal; the OJ page is filled in where the brief's verification log gives one. The branches the brief marks verified (B3's new bans in Art. 5(1)(ba) and (bb), B4, B5, B6 and B8) are `verified`. B0, B1, B2, the B3 core bans, B7 and the GDPR and NIS2 notes are `unverified` until checked. `iiap check-rules` lists each unverified reference and each verified one still missing its page, and every finding says whether it rests on unverified law.

## Choices made for the MVP

- A claimed Art. 6(3) exemption is a human call, and the provider's documented assessment is requested as evidence.
- A finding's evidence tag is the weakest tag among the facts it used.
- Failure impact is plain-language notes, with no rating.
- The headline names the most serious settled tier; transparency duties stack on top.
- The brief's two variants are separate test cases, so there are six.
- Results show the date each tier and duty applies from. The assessment date comes from `--as-of`, else the sheet's `as_of`, else today. The test cases pin 15 Dec 2026.

## Not built yet

Document ingestion and extraction, LLM calls (to sit behind one model-agnostic interface), the n8n workflow, a user interface, the sign-off record for human calls, the audit log, and GDPR checks beyond flagging.

## Test data

The six fixtures in `tests/cases/` are synthetic: the vendors are fictional and the document quotes were written for these tests. Later test data could come from the AI Act Evaluation Benchmark, the appliedAI Risk Classification Database and the TESSA benchmark, once their labels are checked against the Omnibus dates.
