"""Usage: python3 -I validate.py out/S001.json [more files]  -- checks fact sheets."""
import json, sys, os, datetime
import jsonschema
here = os.path.dirname(os.path.abspath(__file__))
schema = json.load(open(os.path.join(here, "..", "..", "schemas", "fact_sheet.schema.json")))
idx = json.load(open(os.path.join(here, "facts_index.json")))
bad = 0
for p in sys.argv[1:]:
    errs = []
    try:
        d = json.load(open(p))
        for e in jsonschema.Draft202012Validator(schema).iter_errors(d):
            errs.append(e.message[:150])
        for fid, f in d.get("facts", {}).items():
            if fid not in idx: errs.append(f"unknown fact {fid}"); continue
            t, vals, v = idx[fid]["type"], idx[fid]["values"], f.get("value")
            if f.get("evidence") == "unread": continue
            if t == "bool" and not isinstance(v, bool): errs.append(f"{fid}: needs true/false")
            if t == "enum" and v not in vals: errs.append(f"{fid}: {v!r} not in {vals}")
            if t == "list" and (not isinstance(v, list) or any(x not in vals for x in v)): errs.append(f"{fid}: bad list {v!r}")
            if t == "date":
                try: datetime.date.fromisoformat(v)
                except Exception: errs.append(f"{fid}: needs YYYY-MM-DD")
        missing = [k for k in idx if k not in d.get("facts", {})]
        if missing: print("  note", os.path.basename(p), "omits", len(missing), "facts (counted as unread)")
    except Exception as e:
        errs.append(str(e)[:200])
    if errs:
        bad += 1; print("FAIL", p); [print("  ", e) for e in errs[:12]]
print(f"{len(sys.argv)-1-bad} ok, {bad} failed")
sys.exit(1 if bad else 0)
