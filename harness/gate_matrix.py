"""Deterministic check of Board Room's 'is this a question to the panel?' gate. No LLM, no network.

Runs board.looks_like_question (the real function) on every phrase x script x session language
x (no '?' / trailing '?'), for the baseline code and for the patched gate.
Writes results/gate_matrix.json.
Usage: python harness/gate_matrix.py
"""
import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import BOARD_ROOM_COMMIT, import_board_room, load_json, save_json  # noqa: E402

SCRIPTS = {"en": "English", "hinglish": "Hinglish (Latin script)", "hi": "Hindi (Devanagari)"}


def run(variant):
    _, board = import_board_room("baseline")
    board = importlib.reload(board)
    if variant != "baseline":
        from fix import hinglish_gate
        (hinglish_gate.install if variant == "patched" else hinglish_gate.install_v2)(board)
    ph = load_json("personas/gate_phrases.json")
    cells, rows = {}, []
    for lang in ("en", "hi"):
        for script in SCRIPTS:
            for punct in ("", "?"):
                hits = 0
                for p in ph["dev"]:
                    text = p[script] + punct
                    ok = board.looks_like_question(text, lang)
                    hits += ok
                    rows.append({"session": lang, "script": script, "punct": punct or "none", "id": p["id"], "text": text, "passed_gate": ok})
                cells[f"{lang}|{script}|{punct or 'none'}"] = {"hits": hits, "n": len(ph["dev"])}
    held = {}
    for lang in ("en", "hi"):
        req = sum(board.looks_like_question(t, lang) for t in ph["heldout_requests"])
        ans = sum(board.looks_like_question(t, lang) for t in ph["heldout_answers"])
        held[lang] = {"requests_caught": req, "requests_n": len(ph["heldout_requests"]),
                      "answers_flagged": ans, "answers_n": len(ph["heldout_answers"])}
    return {"cells": cells, "heldout": held, "rows": rows}


if __name__ == "__main__":
    out = {"board_room_commit": BOARD_ROOM_COMMIT, "baseline": run("baseline"), "patched": run("patched"), "v2": run("v2")}
    save_json("results/gate_matrix.json", out)
    for v in ("baseline", "patched", "v2"):
        print(v)
        for k, c in out[v]["cells"].items():
            print(f"  {k:32s} {c['hits']}/{c['n']}")
        print("  heldout", out[v]["heldout"])
