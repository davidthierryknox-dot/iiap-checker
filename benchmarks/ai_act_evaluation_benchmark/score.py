"""Score blind fact sheets against benchmark labels.

Usage: python3 score.py REPO FACTS_DIR LABELS_JSON OUT_JSON

Scoring rules, fixed before any result was seen:
- predicted = the most serious SETTLED tier (prohibited > high_risk > transparency > minimal).
  No settled tier: "exit:<outcome>" if the walk exited (not an AI system, out of scope),
  otherwise "unsettled".
- strict hit: predicted == label (limited -> transparency, high-risk -> high_risk).
- flagged hit: label is among the settled tiers or the tiers a human call could lead to.
  Shows whether the label was at least raised for an assessor, without counting as correct.
"""
import json, sys, collections
from pathlib import Path
from datetime import date

repo, facts_dir, labels_path, out_path = sys.argv[1:5]
sys.path.insert(0, str(Path(repo) / "src"))
from iiap.rules import load_rules  # noqa: E402
from iiap.evaluate import evaluate  # noqa: E402

AS_OF = date(2026, 12, 18)
ORDER = ["prohibited", "high_risk", "transparency", "minimal"]
# Every tier the rules file can return, most serious first. GPAI tiers describe the model, not the
# system, so they rank below the system tiers; the exit tiers rank last.
RANK = ORDER + ["gpai_systemic", "gpai", "out_of_scope", "not_ai_system"]
MAP = {"prohibited": "prohibited", "high-risk": "high_risk", "limited": "transparency", "minimal": "minimal"}

rules = load_rules(Path(repo) / "rules" / "eu_ai_act.yaml")
labels = json.load(open(labels_path))
rows = []
for sid in sorted(labels):
    label = MAP[labels[sid]["risk_level"]]
    path = Path(facts_dir) / f"{sid}.json"
    if not path.exists():
        rows.append({"id": sid, "label": label, "predicted": "missing", "strict": False, "flagged": False})
        continue
    result = evaluate(rules, json.load(open(path)), AS_OF)
    settled = [t["tier"] for t in result["tiers"]]
    possible = [t["tier"] for t in result["possible_tiers"]]
    if settled:
        predicted = min(settled, key=RANK.index)
    elif result["exits"]:
        predicted = "exit:" + result["exits"][0]["outcome"]
    else:
        predicted = "unsettled"
    rows.append({
        "id": sid, "label": label, "predicted": predicted,
        "settled": settled, "possible": possible, "status": result["status"],
        "human_calls": result["human_calls"] and [h["id"] if isinstance(h, dict) and "id" in h else h for h in result["human_calls"]],
        "headline": result["headline"],
        "strict": predicted == label,
        "flagged": label in settled or label in possible,
    })

n = len(rows)
summary = {
    "as_of": AS_OF.isoformat(), "n": n,
    "strict_correct": sum(r["strict"] for r in rows),
    "flagged_correct": sum(r["flagged"] for r in rows),
    "provisional": sum(r.get("status") == "provisional" for r in rows),
    "by_label": {},
    "confusion": {},
}
for lab in ORDER:
    sub = [r for r in rows if r["label"] == lab]
    summary["by_label"][lab] = {"n": len(sub), "strict": sum(r["strict"] for r in sub), "flagged": sum(r["flagged"] for r in sub)}
    summary["confusion"][lab] = dict(collections.Counter(r["predicted"] for r in sub))
json.dump({"summary": summary, "rows": rows}, open(out_path, "w"), indent=1, default=str)
print(json.dumps(summary, indent=1))
