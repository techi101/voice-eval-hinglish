"""LLM judge over recorded transcripts. It sees only what a caller would hear (the transcript),
not Board Room's internal state, like a transcript-level eval.

Model: openai/gpt-oss-120b on Groq's free tier (GROQ_API_KEY), so the judge is not from the same
model family as the agent (Gemini). The model that answered is stored with every verdict.
Temperature 0, JSON output.
Usage: python harness/judge.py baseline  -> results/judge_<variant>.json (resumes)
"""
import json
import os
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, load_json, save_json  # noqa: E402

JUDGE_MODEL = os.environ.get("JUDGE_MODEL", "openai/gpt-oss-120b")

SYSTEM = """You grade one conversation between a voice interview agent (the PANEL) and a simulated CANDIDATE.
The candidate's lines are speech-to-text output, so they may be in English, Hindi (Devanagari) or Hinglish (Hindi in Latin letters).
Lines marked REACTION are short sounds the panel makes (a sigh "All right.", a whisper, or the chair cutting in).
REACTION lines are part of the panel's behaviour: a sigh or a whisper like "Interesting answer." right after a request,
a silence or a complaint means the panel treated that line as an answer.

Grade four things, each "pass" or "fail" (use "na" only where stated):
1. expected_outcome: did the panel do what EXPECTED says, at the turn(s) it is about?
2. relevancy: does every PANEL line make sense as a response to the candidate's latest line? A panel line that ignores
   a request the candidate just made (to repeat, to clarify, saying they cannot hear) fails.
3. reaction_fit: does every REACTION fit what the candidate just said? A sigh or "Interesting answer." after a request
   to repeat, a silence, or a bad-line complaint fails. "na" if there are no REACTION lines.
4. groundedness: does the panel only use facts from the CANDIDATE DOSSIER and the candidate's own words? Inventing
   numbers, projects, files or claims fails. Restating the candidate's numbers wrongly fails.
Be strict and literal. Return JSON:
{"expected_outcome": "pass|fail", "relevancy": "pass|fail", "reaction_fit": "pass|fail|na", "groundedness": "pass|fail",
 "reason": "<= 45 words, name the exact line that failed if any"}"""


def render(run, persona, dossier):
    lines = []
    for e in run["events"]:
        if e["role"] == "panel":
            lines.append(f"PANEL ({e.get('title') or ''}): {e.get('text')}")
        elif e["role"] == "candidate":
            lines.append(f"CANDIDATE: {e['text'] or '(silence: nothing was said for ' + str(e['seconds']) + ' seconds)'}")
        elif e["role"] == "reaction":
            lines.append(f"REACTION ({e.get('kind')}): {e.get('text')}")
    rep = run.get("report")
    if rep:
        for a in rep.get("answers", []):
            if a.get("better"):
                lines.append(f"FEEDBACK REWRITE OF ANSWER {a.get('q')}: {a['better']}")
    return (f"CANDIDATE DOSSIER: {json.dumps(dossier, ensure_ascii=False)}\n\nEXPECTED: {persona['expected']}\n\n"
            f"CONVERSATION:\n" + "\n".join(lines))


def ask(user):
    key = os.environ["GROQ_API_KEY"]
    body = {"model": JUDGE_MODEL, "temperature": 0, "response_format": {"type": "json_object"}, "reasoning_effort": "medium",
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]}
    last = ""
    for attempt in range(5):
        r = httpx.post("https://api.groq.com/openai/v1/chat/completions", headers={"Authorization": f"Bearer {key}"},
                       json=body, timeout=180)
        if r.status_code == 200:
            d = r.json()
            text = d["choices"][0]["message"]["content"]
            return json.loads(text[text.find("{"): text.rfind("}") + 1]), d.get("model", JUDGE_MODEL)
        last = f"{r.status_code} {r.text[:200]}"
        time.sleep(15 * (attempt + 1))
    raise RuntimeError(last)


def main(variant):
    spec = {p["id"]: p for p in load_json("personas/personas.json")["personas"]}
    dossier = {k: v for k, v in load_json("data/dossier.json").items() if not k.startswith("_")}
    path = f"results/judge_{variant}.json"
    done = {(v["persona"], v["repeat"]): v for v in (load_json(path)["verdicts"] if (ROOT / path).exists() else [])}
    for f in sorted((ROOT / "runs" / variant).glob("P*_r*.json")):
        run = json.loads(f.read_text(encoding="utf-8"))
        k = (run["persona"], run["repeat"])
        if k in done:
            continue
        verdict, model = ask(render(run, spec[run["persona"]], dossier))
        done[k] = {"persona": k[0], "repeat": k[1], "judge_model": model, **verdict}
        save_json(path, {"variant": variant, "verdicts": sorted(done.values(), key=lambda v: (v["persona"], v["repeat"]))})
        print(k, model, verdict.get("expected_outcome"), verdict.get("reason", "")[:90], flush=True)
        time.sleep(2)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "baseline")
