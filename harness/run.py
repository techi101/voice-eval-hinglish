"""Run the 15 scripted personas against Board Room's real FastAPI app, in-process.

What is real: Board Room's own code at the pinned commit (/api/turn and /api/report through
FastAPI's TestClient), its own prompts, its own Gemini calls (free-tier key from the env).
What is simulated: the candidate. Each answer is a hand-written transcript, as speech-to-text
would return it. No audio, no STT, no TTS: latency below is the /api/turn round trip only.

Usage:
  python harness/run.py --variant baseline --repeats 3
  python harness/run.py --variant v2 --only P02,P03,P04,P05,P06 --repeats 3
  python harness/run.py --llm-stage --variant v2     # the LLM 'is this a question?' step on all gate phrases
Resumes: a finished run file is never re-run.
"""
import argparse
import asyncio
import sys
import time
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import BOARD_ROOM_COMMIT, ROOT, import_board_room, load_json, save_json  # noqa: E402

LLM_LOG: list = []


def install_llm_logger(llm_module):
    """Record which Gemini model answered each call and how long it took."""
    import httpx

    class LoggingClient(httpx.AsyncClient):
        async def post(self, url, *a, **kw):
            t = time.perf_counter()
            r = await super().post(url, *a, **kw)
            model = str(url).split("/models/")[-1].split(":")[0]
            version = None
            if r.status_code == 200:
                try:
                    version = r.json().get("modelVersion")
                except ValueError:
                    pass
            LLM_LOG.append({"model": model, "model_version": version, "status": r.status_code,
                            "ms": round((time.perf_counter() - t) * 1000)})
            return r

    llm_module.httpx = types.SimpleNamespace(AsyncClient=LoggingClient)


ERRORS: list = []  # every non-200 from Board Room's API during a run (kept in the run file)


def post_with_retry(client, path, body, tries=5):
    for i in range(tries):
        t = time.perf_counter()
        r = client.post(path, json=body)
        ms = round((time.perf_counter() - t) * 1000)
        if r.status_code == 200:
            return r.json(), ms
        ERRORS.append({"path": path, "status": r.status_code, "body": r.text[:200], "ms": ms})
        if r.status_code in (429, 500, 502) and i < tries - 1:
            time.sleep(20 * (i + 1))
            continue
        raise RuntimeError(f"{path} {r.status_code}: {r.text[:300]}")


def run_persona(client, limits, p, track, plan, dossier, with_report):
    limits.reset()
    events, history = [], []
    session = {"track": track, "lang": p["lang"], "plan": plan, "pressure": p["pressure"], "dossier": dossier}
    LLM_LOG.clear()
    ERRORS.clear()
    out, ms = post_with_retry(client, "/api/turn", {**session, "history": []})
    nxt = out["next"]
    events.append({"role": "panel", **{k: nxt.get(k) for k in ("speaker", "title", "text", "kind", "qtype")}, "latency_ms": ms, "llm": list(LLM_LOG)})
    for i, turn in enumerate(p["turns"]):
        events.append({"role": "candidate", "text": turn["answer"], "seconds": turn["seconds"], "probe": bool(turn.get("probe")), "turn": i + 1})
        history.append({"speaker": nxt["speaker"], "question": nxt["text"], "answer": turn["answer"], "seconds": turn["seconds"],
                        "kind": nxt.get("kind", "question"), "qtype": nxt.get("qtype", "")})
        LLM_LOG.clear()
        out, ms = post_with_retry(client, "/api/turn", {**session, "history": history})
        if out.get("reaction"):
            events.append({"role": "reaction", **out["reaction"]})
        nxt = out["next"]
        if nxt.get("done"):
            events.append({"role": "panel", "kind": "done", "text": "(interview over)", "latency_ms": ms, "llm": list(LLM_LOG)})
            break
        events.append({"role": "panel", **{k: nxt.get(k) for k in ("speaker", "title", "text", "kind", "qtype")}, "latency_ms": ms,
                       "after_turn": i + 1, "llm": list(LLM_LOG)})
    report = None
    if with_report:
        LLM_LOG.clear()
        report, ms = post_with_retry(client, "/api/report", {**session, "history": history})
        report = {"latency_ms": ms, "llm": list(LLM_LOG), **report}
    return {"events": events, "history": history, "report": report, "api_errors": list(ERRORS)}


def main_personas(args):
    app_module, board = import_board_room(args.variant)
    from backend import limits, llm
    install_llm_logger(llm)
    from fastapi.testclient import TestClient
    client = TestClient(app_module.app, raise_server_exceptions=False)
    spec = load_json("personas/personas.json")
    dossier = {k: v for k, v in load_json("data/dossier.json").items() if not k.startswith("_")}
    only = set(args.only.split(",")) if args.only else None
    for r in range(1, args.repeats + 1):
        for p in spec["personas"]:
            if only and p["id"] not in only:
                continue
            path = f"runs/{args.variant}/{p['id']}_r{r}.json"
            if (ROOT / path).exists():
                continue
            t = time.time()
            res = run_persona(client, limits, p, spec["track"], spec["plan"], dossier, p["check"]["type"] == "numbers")
            save_json(path, {"persona": p["id"], "repeat": r, "variant": args.variant, "board_room_commit": BOARD_ROOM_COMMIT,
                             "ran_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **res})
            print(f"{path} {time.time() - t:.1f}s", flush=True)
            time.sleep(args.pause)


def main_llm_stage(args):
    """Ask Board Room's own reply_to_candidate (gate + LLM check) about every gate phrase."""
    _, board = import_board_room(args.variant)
    from backend import llm
    install_llm_logger(llm)
    ph = load_json("personas/gate_phrases.json")
    dossier = {k: v for k, v in load_json("data/dossier.json").items() if not k.startswith("_")}
    q = "Walk me through what happens between a farmer sending a voice note and getting the price back."
    items = []
    for p in ph["dev"]:
        for script in ("en", "hinglish", "hi"):
            items.append({"set": "dev", "kind": "request", "script": script, "text": p[script]})
    items += [{"set": "heldout", "kind": "request", "script": "hinglish/en", "text": t} for t in ph["heldout_requests"]]
    items += [{"set": "heldout", "kind": "answer", "script": "hinglish/en", "text": t} for t in ph["heldout_answers"]]
    path = f"results/llm_stage_{args.variant}.json"
    done = load_json(path)["items"] if (ROOT / path).exists() else []
    seen = {(d["text"]) for d in done}
    for it in items:
        if it["text"] in seen:
            continue
        hist = [{"speaker": "lead", "question": q, "answer": it["text"], "seconds": 4, "kind": "question", "qtype": "project"}]
        LLM_LOG.clear()
        for attempt in range(4):
            try:
                rep = asyncio.run(board.reply_to_candidate("software", "en", "standard", dossier, hist))
                break
            except Exception as e:  # noqa: BLE001
                print("retry", e)
                time.sleep(20)
        gate = board.looks_like_question(it["text"], "en")
        done.append({**it, "gate": gate, "treated_as_question": rep is not None, "reply": rep["text"] if rep else None, "llm": list(LLM_LOG)})
        save_json(path, {"variant": args.variant, "session_lang": "en", "question": q, "items": done})
        print(it["kind"], gate, rep is not None, it["text"][:50], flush=True)
        time.sleep(args.pause)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", default="baseline", choices=["baseline", "patched", "v2"])
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--only", default="")
    ap.add_argument("--pause", type=float, default=2.0)
    ap.add_argument("--llm-stage", action="store_true")
    a = ap.parse_args()
    main_llm_stage(a) if a.llm_stage else main_personas(a)
