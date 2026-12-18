# EU AI Act Rating Tool: project brief

## Purpose
Assess an AI system offered by a vendor and return its EU AI Act risk tier, with cited evidence, so a human assessor can sign off. The tool takes the busy work off the assessor. It does not make the final call on judgement questions.

Rates both sides: the vendor (provider duties) and the buyer (deployer duties).

## Non-negotiables
- **No vanity metrics.** The headline output is the legal tier itself, never an invented score out of 100.
- **Every finding carries an evidence tag:** `documentary` (quoted from a source document, with location), `inferred` (reasoned from documents, reasoning shown) or `unread` (needed but not found).
- **Every result records why**, including out-of-scope results, so a reviewer can check it and a product change can trigger re-assessment.
- **Human sign-off** is required for judgement calls (marked `human_call` in the rules file). The tool gathers the facts; a person decides.
- **Report "how bad if it fails" separately from the legal tier.** They are different questions (e.g. a spam filter is minimal tier but carries real cyber risk under NIS2/GDPR).
- **Model-agnostic.** No logic may depend on a specific LLM. Keep model calls behind one interface.

## Architecture: two layers
1. **Durable core** (never model-dependent): the rules file, the evidence schema, the sign-off record, the audit log.
2. **Swappable scaffolding**: prompts and step-by-step extraction helpers. Keep it thin. A stronger model should be able to skip it and still produce the same core outputs.

Two front ends will eventually read the same rules file: a plain-code version (this repo) and an n8n workflow. Rule logic lives in the rules file only, never duplicated in either front end.

## MVP scope (build this first, nothing else)
1. `rules/eu_ai_act.yaml`: the decision tree below, versioned in Git. Each branch has an id, the question, the facts it needs, the possible outcomes, a `human_call` flag where judgement is involved, legal references, and applicable dates.
2. A small evaluator that takes a JSON fact sheet for one AI system and walks the tree, returning tier(s), triggered duties, reasons, evidence tags and any `human_call` items.
3. A test runner that checks the four test cases below.

**Out of scope for the MVP:** document ingestion, LLM calls, n8n, any user interface, GDPR checks beyond flagging.

Start in plan mode and show me the plan before writing code.

## Decision tree (rules file content)
- **B0 Is it an AI system?** Works with some autonomy and infers from inputs how to produce outputs (predictions, recommendations, decisions). Pure rules-based software fails. Record the reason.
- **B1 Scope exclusions:** military/defence, pure scientific research, purely personal non-professional use. Out of scope still records why and flags that GDPR may still apply.
- **B2 Role:** provider vs deployer. A deployer becomes a provider if it brands a high-risk system as its own, substantially modifies it, or repurposes it into a high-risk use.
- **B3 Article 5 banned practices:** manipulation causing significant harm; exploiting vulnerabilities; social scoring; crime prediction from profiling alone; untargeted face scraping; emotion recognition at work or school (medical/safety excepted); biometric categorisation of sensitive traits; real-time remote biometric ID in public for policing (narrow exceptions). `human_call` for manipulation and parts of vulnerability and social scoring.
  - New Art. 5(1)(ba) and (bb), from 2 Dec 2026: AI generating or manipulating realistic intimate material of an identifiable person without explicit consent; AI generating child sexual abuse material ("without right" defence excepted). Art. 5(1a): for providers, banned only if (i) that is the intended purpose, or (ii) it is a reasonably foreseeable, reproducible outcome without significant modification AND there are no reasonable and adequate safeguards to prevent it and correct misuse. For deployers, banned only if used for that purpose. Facts to pull: intended purpose, safeguards in place (refusal training, output filters, abuse detection, notice and action). `human_call` on whether safeguards are "reasonable and adequate". Status: `verified`.
- **B4 Annex I product route:** high risk if a safety component of, or itself, a product under Section A product-safety law AND that product needs a third-party conformity check. Applies from 2 Aug 2028. Status: `verified`.
  - Safety component test (amended Art. 3(14), new Art. 6(1a)-(1c)): a component fulfils a safety function where its provider-determined intended purpose is to prevent or mitigate risks to health and safety of persons or property. Systems used solely for non-safety user assistance, performance optimisation, service efficiency, automation, convenience or quality control are NOT safety components, UNLESS their failure or malfunction would endanger health and safety (then they are). A product needing third-party assessment only for non-health-and-safety risks (e.g. radio spectrum) does not meet the condition. Being inside a regulated product does not by itself make an AI system a safety component.
  - This narrows the old open question. Remaining `human_call`: whether failure "would endanger health and safety" where the provider's stated purpose is non-safety.
  - Section B products (now including machinery, Reg. 2023/1230): only Art. 6(1), 60a and 102-112 apply directly; duties arrive through the sectoral law.
- **B5 Annex III use-case route:** biometrics; critical infrastructure; education; employment; essential services (credit, life/health insurance pricing, public benefits, emergency triage); law enforcement; migration/border; justice and elections. Article 6(3) exemption: narrow procedural task, improving prior human work, pattern detection without replacing judgement, preparatory task. Profiling people always stays high risk. Applies from 2 Dec 2027. Status: `verified`. A provider relying on Art. 6(3) must still document its assessment before market placement and register the system (simplified Annex VIII); authorities can request that assessment, so the tool should ask for it as evidence.
  - Existing systems (Art. 111(2)): high-risk systems already on the market before the Chapter III date are covered only if significantly changed in design afterwards; grace applies per type and model. Systems intended for public authorities must comply by 2 Aug 2030 regardless.
- **B6 Article 50 transparency** (stacks on any tier): chatbots disclose AI; generative providers mark output machine-readably; deployers label deepfakes and public-interest AI text unless human-edited; deployers inform people exposed to emotion recognition or biometric categorisation. Applies from 2 Aug 2026. Transition (Art. 111(4)): generative systems placed on the market before 2 Aug 2026 have until 2 Dec 2026 for Art. 50(2) marking only. Status: `verified` (Regulation (EU) 2026/1744).
- **B7 General-purpose AI models:** applies only to model makers, or to vendors who substantially modify a model. Systemic-risk models carry extra duties.
- **B8 Minimal risk:** catch-all, voluntary codes only. AI literacy (Art. 4) still applies to all providers and deployers, but softened: "take measures to support" AI literacy of staff and others operating AI on their behalf; no "sufficient" level mandated; no duty to measure individual staff knowledge. Enforced by national market surveillance authorities. Status: `verified` (Regulation (EU) 2026/1744, Art. 4 as replaced).

## Test cases (expected answers)
| Case | Expected result |
|---|---|
| Shop cameras score shoppers' emotions at the till to push upsells | `human_call` on B3 manipulation; transparency duty to inform shoppers; GDPR biometric data flag; high risk via Annex III 1(c) emotion recognition from 2 Dec 2027 (agreed 15 Dec 2026) |
| Recruitment platform ranks CVs and filters candidates before a human sees them | High risk via Annex III employment; 6(3) exemption fails because ranking is profiling |
| Bank website chatbot answering FAQs, no decisions about people | Transparency duties only. Variant: if it assesses loan eligibility → high risk (credit scoring) |
| Email spam filter in a company inbox | Minimal risk; separate failure-impact note on cyber risk. Variant: at a critical digital infrastructure operator → `human_call` on Annex III |

Later test data: AI Act Evaluation Benchmark, appliedAI Risk Classification Database, TESSA benchmark (lawyer-validated). Check their labels against Omnibus dates before trusting them.

## Verification log
Every legal fact in the rules file carries a `status` (`verified` or `unverified`) and a source with article and OJ page. Verified means checked against the Official Journal text.

Source: Regulation (EU) 2026/1744 of 8 July 2026 (Digital Omnibus on AI), OJ L 24.7.2026, in force 27 July 2026 (third day after publication, Art. 4 of 2026/1744). ELI: http://data.europa.eu/eli/reg/2026/1744/oj. Checked against the full OJ PDF on 15 Dec 2026.

| Fact | Provision | OJ page | Status |
|---|---|---|---|
| Art. 50(2) marking: generative systems on the market before 2 Aug 2026 have until 2 Dec 2026 | Art. 111(4) as added | 35 | `verified` |
| AI literacy: "take measures to support"; no guarantee of any specific level for any individual | Art. 4(1) as replaced | 16 | `verified` |
| New bans (ba), (bb) apply from 2 Dec 2026, with 1a/1b limits | Art. 5 as amended; Art. 113(a) | 18, 35 | `verified` |
| Annex III high risk from 2 Dec 2027; Annex I from 2 Aug 2028 | Art. 113(c) | 35 | `verified` |
| Safety component definition and Art. 6(1a)-(1c) | Art. 3(14); Art. 6 | 16, 18 | `verified` |
| Machinery moved from Annex I Section A to Section B | Annex I | 36 | `verified` |
| Earlier "Dec 2027 watermarking" figure | n/a | n/a | wrong, from a secondary table; do not use |

Also relevant for later branches (not in MVP): deployers may cross-reference their GDPR DPIA in the fundamental rights impact assessment (Art. 27(4), p. 20); providers of high-risk systems must have written agreements with third-party suppliers of models, tools and components (Art. 25(4), p. 20). Both are useful evidence requests when rating a vendor.
