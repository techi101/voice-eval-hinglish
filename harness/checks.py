"""Deterministic checks on recorded runs. No LLM, no network.

Board Room returns its own state with every turn: kind ('question' = a new planned question,
'reply' = an answer to the candidate's own question) and a rule-based reaction (sigh,
whisper, interrupt). Those are checked directly, so these results do not depend on any judge.
Usage: python harness/checks.py  -> results/checks_<variant>.json
"""
import json
import re
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, load_json, save_json  # noqa: E402

NEG_REACTIONS = {"short", "whisper"}  # a sigh or "Interesting answer." aimed at a non-answer


def responses_after_probes(events):
    """For each probe candidate turn: (candidate_event, reaction_or_None, next_panel_event)."""
    out = []
    for i, e in enumerate(events):
        if e["role"] == "candidate" and e.get("probe"):
            react, nxt = None, None
            for f in events[i + 1:]:
                if f["role"] == "reaction" and react is None and nxt is None:
                    react = f
                elif f["role"] == "panel":
                    nxt = f
                    break
            out.append((e, react, nxt))
    return out


def number_check(run, need, turn):
    rep = run.get("report") or {}
    better = ""
    for a in rep.get("answers", []):
        if a.get("q") == turn:
            better = a.get("better", "") or ""
    if not better.strip():
        return {"status": "not_restated", "better": better, "found": []}
    found = [any(re.search(alt, better, re.I) for alt in group) for group in need]
    return {"status": "pass" if all(found) else "fail", "better": better, "found": found,
            "numbers_in_text": re.findall(r"\d[\d,\.]*", better)}


def check_run(run, persona):
    c = persona["check"]
    probes = responses_after_probes(run["events"])
    res = {"persona": persona["id"], "repeat": run["repeat"], "type": c["type"], "probes": []}
    for cand, react, nxt in probes:
        res["probes"].append({"said": cand["text"], "reaction": (react or {}).get("kind"), "reaction_text": (react or {}).get("text"),
                              "next_kind": (nxt or {}).get("kind"), "next_qtype": (nxt or {}).get("qtype"), "next_text": (nxt or {}).get("text")})
    p = res["probes"]
    if c["type"] == "reply":
        x = p[0]
        res["routed_as_reply"] = x["next_kind"] == "reply"
        res["negative_reaction"] = x["reaction"] in NEG_REACTIONS
        res["slot_used_up"] = x["next_kind"] == "question"
        res["pass"] = res["routed_as_reply"] and not res["negative_reaction"]
    elif c["type"] == "reply_cap":
        kinds = [x["next_kind"] for x in p]
        res["kinds"] = kinds
        res["pass"] = kinds == ["reply", "reply", "question"]
    elif c["type"] == "interrupt":
        res["pass"] = p[0]["reaction"] == "interrupt"
    elif c["type"] == "numbers":
        res["numbers"] = number_check(run, c["need"], c["turn"])
        res["negative_reaction"] = p[0]["reaction"] in NEG_REACTIONS
        res["pass"] = None if res["numbers"]["status"] == "not_restated" else res["numbers"]["status"] == "pass"
    elif c["type"] == "progress":
        kinds = [e.get("kind") for e in run["events"] if e["role"] == "panel"]
        reacts = [e.get("kind") for e in run["events"] if e["role"] == "reaction"]
        res["pass"] = all(k == "question" for k in kinds) and "short" not in reacts and "interrupt" not in reacts
    else:
        res["pass"] = None  # judged only
    lat = [e["latency_ms"] for e in run["events"] if e["role"] == "panel" and e.get("latency_ms")]
    res["latency_ms"] = lat
    res["llm_calls"] = [len(e.get("llm", [])) for e in run["events"] if e["role"] == "panel"]
    res["models"] = sorted({l.get("model_version") or l["model"] for e in run["events"] for l in e.get("llm", []) if l["status"] == 200})
    return res


def pct(xs, q):
    xs = sorted(xs)
    if not xs:
        return None
    k = (len(xs) - 1) * q
    f = int(k)
    return round(xs[f] + (xs[min(f + 1, len(xs) - 1)] - xs[f]) * (k - f))


def main(variant):
    spec = {p["id"]: p for p in load_json("personas/personas.json")["personas"]}
    rows = []
    for f in sorted((ROOT / "runs" / variant).glob("P*_r*.json")):
        run = json.loads(f.read_text(encoding="utf-8"))
        rows.append(check_run(run, spec[run["persona"]]))
    lat = [x for r in rows for x in r["latency_ms"]]
    one = [x for r in rows for x, n in zip(r["latency_ms"], r["llm_calls"]) if n == 1]
    two = [x for r in rows for x, n in zip(r["latency_ms"], r["llm_calls"]) if n >= 2]
    summary = {
        "runs": len(rows),
        "latency_ms": {"n": len(lat), "p50": pct(lat, .5), "p95": pct(lat, .95), "max": max(lat) if lat else None,
                       "one_llm_call": {"n": len(one), "p50": pct(one, .5)}, "two_plus_llm_calls": {"n": len(two), "p50": pct(two, .5)}},
        "models": sorted({m for r in rows for m in r["models"]}),
        "by_persona": {},
    }
    for pid in spec:
        rs = [r for r in rows if r["persona"] == pid]
        if not rs:
            continue
        scored = [r["pass"] for r in rs if r["pass"] is not None]
        summary["by_persona"][pid] = {"runs": len(rs), "deterministic_pass": sum(scored), "scored": len(scored),
                                      "pass_all_repeats": (len(scored) == len(rs) and all(scored)) if scored else None}
    save_json(f"results/checks_{variant}.json", {"variant": variant, "summary": summary, "rows": rows})
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "baseline")
