"""Judge vs hand labels on the r1 conversations, plus judge vs deterministic checks on all runs.
Usage: python harness/agreement.py baseline -> results/agreement_<variant>.json
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, load_json, save_json  # noqa: E402

METRICS = ["expected_outcome", "relevancy", "reaction_fit", "groundedness"]


def kappa(pairs):
    cats = sorted({a for a, _ in pairs} | {b for _, b in pairs})
    n = len(pairs)
    if not n:
        return None
    po = sum(a == b for a, b in pairs) / n
    pe = sum((sum(a == c for a, _ in pairs) / n) * (sum(b == c for _, b in pairs) / n) for c in cats)
    return None if pe == 1 else round((po - pe) / (1 - pe), 2)


def main(variant):
    hand = {l["persona"]: l for l in load_json("labels/hand_labels.json")["labels"]}
    judge = load_json(f"results/judge_{variant}.json")["verdicts"]
    j1 = {v["persona"]: v for v in judge if v["repeat"] == 1}
    out = {"variant": variant, "per_metric": {}, "disagreements": []}
    for m in METRICS:
        pairs = [(hand[p][m], j1[p][m]) for p in hand if p in j1]
        out["per_metric"][m] = {"n": len(pairs), "agree": sum(a == b for a, b in pairs), "kappa": kappa(pairs)}
        for p in hand:
            if p in j1 and hand[p][m] != j1[p][m]:
                out["disagreements"].append({"persona": p, "metric": m, "hand": hand[p][m], "judge": j1[p][m],
                                             "hand_why": hand[p]["why"], "judge_reason": j1[p].get("reason", "")})
    allp = [(hand[p][m], j1[p][m]) for p in hand if p in j1 for m in METRICS]
    out["overall"] = {"n": len(allp), "agree": sum(a == b for a, b in allp), "kappa": kappa(allp)}
    # judge expected_outcome vs deterministic state checks, all repeats
    rows = load_json(f"results/checks_{variant}.json")["rows"]
    jj = {(v["persona"], v["repeat"]): v for v in judge}
    cmp = []
    for r in rows:
        v = jj.get((r["persona"], r["repeat"]))
        if v and r["pass"] is not None:
            cmp.append({"persona": r["persona"], "repeat": r["repeat"], "check": "pass" if r["pass"] else "fail",
                        "judge": v["expected_outcome"], "slot_used_up": r.get("slot_used_up")})
    out["judge_vs_checks"] = {"n": len(cmp), "agree": sum(c["check"] == c["judge"] for c in cmp),
                              "judge_pass_check_fail": [c for c in cmp if c["judge"] == "pass" and c["check"] == "fail"],
                              "judge_fail_check_pass": [c for c in cmp if c["judge"] == "fail" and c["check"] == "pass"]}
    save_json(f"results/agreement_{variant}.json", out)
    print(out["per_metric"], out["overall"], {k: (len(v) if isinstance(v, list) else v) for k, v in out["judge_vs_checks"].items()})


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "baseline")
