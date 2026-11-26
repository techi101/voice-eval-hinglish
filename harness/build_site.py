"""Build site/index.html from the recorded runs and results. Every number on the page is computed here
from files in runs/ and results/; nothing is typed in by hand.
Usage: python harness/build_site.py
"""
import html
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BOARD_ROOM_COMMIT, ROOT, load_json  # noqa: E402

REPO = "https://github.com/techi101/voice-eval-hinglish"
E = html.escape


def run(variant, pid, r=1):
    return json.loads((ROOT / f"runs/{variant}/{pid}_r{r}.json").read_text(encoding="utf-8"))


def opt(rel):
    p = ROOT / rel
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def strip_tags(t):
    import re
    return re.sub(r"^<[^>]+>\s*", "", t or "")


def sheet(rn, title, marks=(), notes=None, verdict=None, start=0, stop=None, sweep=False):
    """Render a transcript. marks: substrings to highlight. notes: {event_index: (html, ok)}."""
    notes = notes or {}
    ev = rn["events"][start:stop]
    out = [f'<div class="sheet"><div class="sheet-head"><span>{E(title)}</span><span>{E(rn["persona"])}, run {rn["repeat"]}</span></div>']
    k = 0
    for i, e in enumerate(ev, start):
        if e["role"] == "panel":
            who, cls, text = E(e.get("title") or "Panel"), "panel", E(strip_tags(e.get("text")))
        elif e["role"] == "candidate":
            who, cls = "Candidate", "cand"
            text = E(e["text"]) if e["text"] else f"<em>(silence, {e['seconds']:.0f} s)</em>"
        else:
            who, cls, text = "Panel, aside", "react", E(strip_tags(e.get("text")))
        for m in marks:
            if E(m) in text:
                k += 1
                cl = "mk sweep" + (" s2" if k > 1 else "") if sweep else "mk"
                text = text.replace(E(m), f'<span class="{cl}">{E(m)}</span>', 1)
        out.append(f'<div class="line {cls}"><div class="who">{who}</div><div class="said">{text}</div></div>')
        if i in notes:
            n, ok = notes[i]
            out.append(f'<div class="note{" ok" if ok else ""}">{n}</div>')
    if verdict:
        out.append(f'<div class="verdict">{verdict}</div>')
    out.append("</div>")
    return "\n".join(out)


def pf(v):
    return f'<span class="{"p" if v == "pass" else "f" if v == "fail" else ""}">{E(str(v))}</span>'


def cell(h, n):
    c = "c1" if h == n else "c0" if h == 0 else "cmid"
    return f'<span class="cell {c}">{h}/{n}</span>'


def main():
    spec = {p["id"]: p for p in load_json("personas/personas.json")["personas"]}
    chk = load_json("results/checks_baseline.json")
    S, rows = chk["summary"], chk["rows"]
    judge = load_json("results/judge_baseline.json")["verdicts"]
    agr = load_json("results/agreement_baseline.json")
    gm = load_json("results/gate_matrix.json")
    stage = opt("results/llm_stage_v2.json")
    chk2 = opt("results/checks_v2.json")
    n_runs = S["runs"]
    jmodels = sorted({v["judge_model"] for v in judge})
    amodels = S["models"]

    # whisper / reaction counts on probe turns that were not answers
    non_answer = {"P02", "P03", "P04", "P05", "P06", "P07", "P10", "P12"}
    probe_rows = [r for r in rows if r["persona"] in non_answer]
    react_bad = sum(1 for r in probe_rows if r["probes"] and r["probes"][0]["reaction"] in ("short", "whisper"))
    gate_rows = [r for r in rows if r["type"] == "reply"]
    gate_routed = sum(1 for r in gate_rows if r["routed_as_reply"])
    by = S["by_persona"]

    def det(pid):
        b = by[pid]
        return f'{b["deterministic_pass"]}/{b["scored"]}'

    def jpass(pid, metric="expected_outcome"):
        vs = [v for v in judge if v["persona"] == pid]
        return f'{sum(v[metric] == "pass" for v in vs)}/{len(vs)}'

    lat = S["latency_ms"]
    errors = sum(len(json.loads(f.read_text(encoding="utf-8")).get("api_errors", [])) for f in (ROOT / "runs/baseline").glob("P*_r*.json"))
    slow = []
    for f in (ROOT / "runs/baseline").glob("P*_r*.json"):
        d = json.loads(f.read_text(encoding="utf-8"))
        for e in d["events"]:
            if e["role"] == "panel" and e.get("latency_ms"):
                slow.append((e["latency_ms"], len(e.get("llm", [])), sum(1 for l in e.get("llm", []) if l["status"] != 200)))
    served = {}
    for f in (ROOT / "runs/baseline").glob("P*_r*.json"):
        d = json.loads(f.read_text(encoding="utf-8"))
        for e in d["events"]:
            ok = [l["model"] for l in e.get("llm", []) if l["status"] == 200]
            if e["role"] == "panel" and ok:
                served[ok[-1]] = served.get(ok[-1], 0) + 1
    served_txt = ", ".join(f"{m} {c}" for m, c in sorted(served.items(), key=lambda x: -x[1]))
    err500 = []
    for f in (ROOT / "runs/baseline").glob("P*_r*.json"):
        err500 += [x["ms"] for x in json.loads(f.read_text(encoding="utf-8")).get("api_errors", []) if x["status"] == 500]
    top = sorted(slow, reverse=True)[:3]
    top_txt = "; ".join(f"{t[0]:,} ms ({t[1]} model calls, {t[2]} failed)" for t in top)
    with_fallback = [s for s in slow if s[2] > 0]
    no_fallback = [s[0] for s in slow if s[2] == 0]
    from checks import pct
    fb_p50 = pct([s[0] for s in with_fallback], .5) if with_fallback else None
    nf_p50 = pct(no_fallback, .5)

    # hero: P02 r1
    hero_run = run("baseline", "P02", 1)
    hv = next(v for v in judge if v["persona"] == "P02" and v["repeat"] == 1)
    hc = next(r for r in rows if r["persona"] == "P02" and r["repeat"] == 1)
    ev = hero_run["events"]
    cand_i = max(i for i, e in enumerate(ev) if e["role"] == "candidate")
    hero_verdict = (f'<div><b>LLM judge</b> ({E(hv["judge_model"])}): expected outcome {pf(hv["expected_outcome"])}, '
                    f'reaction fit {pf(hv["reaction_fit"])}. “{E(hv.get("reason", ""))}”</div>'
                    f'<div><b>State check</b> (Board Room’s own turn data): routed as a reply to the candidate: '
                    f'{pf("pass" if hc["routed_as_reply"] else "fail")}. The panel logged this as a new planned question, so the '
                    f'repeat request now stands as the candidate’s answer in the feedback report.</div>')
    hero = sheet(hero_run, "Board Room, English session", marks=["sir ek baar dobara bolenge aawaz clear nahi aayi", "Interesting answer."],
                 notes={cand_i + 1: ("Rule-based whisper. It fires on turn 2 whatever the candidate said.", False)},
                 verdict=hero_verdict, start=2, sweep=True)

    # gate table
    def gate_tbl(v):
        c = gm[v]["cells"]
        trs = []
        for lang, ln in (("en", "English session"), ("hi", "Hindi session")):
            for sc, sn in (("en", "English"), ("hinglish", "Hinglish, Latin letters"), ("hi", "Hindi, Devanagari")):
                a, b = c[f"{lang}|{sc}|none"], c[f"{lang}|{sc}|?"]
                trs.append(f"<tr><td>{ln}</td><td>{sn}</td><td>{cell(a['hits'], a['n'])}</td><td>{cell(b['hits'], b['n'])}</td></tr>")
        return ('<div class="tbl"><table><thead><tr><th>Session</th><th>Candidate wrote</th><th>No question mark</th><th>Ends in “?”</th></tr></thead>'
                f'<tbody>{"".join(trs)}</tbody></table></div>')

    hb, hp, h2 = gm["baseline"]["heldout"]["en"], gm["patched"]["heldout"]["en"], gm["v2"]["heldout"]["en"]

    # llm stage
    stage_html = ""
    if stage:
        it = [x for x in stage["items"] if x["llm"] and any(l["status"] == 200 for l in x["llm"])]
        errs = len(stage["items"]) - len(it)
        req = [x for x in it if x["kind"] == "request"]
        ans = [x for x in it if x["kind"] == "answer"]
        dev_req = [x for x in req if x["set"] == "dev"]
        hold_req = [x for x in req if x["set"] == "heldout"]
        missed = [x for x in req if not x["treated_as_question"]]
        fp = [x for x in ans if x["treated_as_question"]]
        stage_html = (
            f"<p>With v2, every short turn reaches the LLM check, so what matters is whether the LLM can tell a request from an answer. "
            f"I asked Board Room’s own <code>reply_to_candidate</code> about every phrase, in an English session:</p>"
            '<div class="tbl"><table><thead><tr><th>Phrases</th><th class="n">Treated as a request</th></tr></thead><tbody>'
            f'<tr><td>Dev requests (English, Hinglish, Devanagari)</td><td class="n">{sum(x["treated_as_question"] for x in dev_req)}/{len(dev_req)}</td></tr>'
            f'<tr><td>Held-out Hinglish requests</td><td class="n">{sum(x["treated_as_question"] for x in hold_req)}/{len(hold_req)}</td></tr>'
            f'<tr><td>Held-out ordinary answers (should be 0)</td><td class="n">{sum(x["treated_as_question"] for x in ans)}/{len(ans)}</td></tr>'
            "</tbody></table></div>"
            + (f'<p>Requests the LLM still read as answers: {", ".join("“" + E(x["text"]) + "”" for x in missed)}.</p>' if missed else "")
            + (f'<p>Answers it wrongly read as requests: {", ".join("“" + E(x["text"]) + "”" for x in fp)}.</p>' if fp else "")
            + (f"<p>{errs} phrase(s) are left out because every model call for them failed (quota or overload), so no verdict exists.</p>" if errs else "")
        )
    v2_html = ""
    if chk2:
        r2 = chk2["rows"]
        routed2 = sum(1 for r in r2 if r["type"] == "reply" and r["routed_as_reply"])
        n2 = sum(1 for r in r2 if r["type"] == "reply")
        neg2 = sum(1 for r in r2 if r["type"] == "reply" and r["negative_reaction"])
        seam = {"P02", "P03", "P04", "P05", "P06"}
        b_seam = [r for r in rows if r["persona"] in seam]
        b_routed = sum(1 for r in b_seam if r["routed_as_reply"])
        b_neg = sum(1 for r in b_seam if r["negative_reaction"])
        n2_nosil = [r for r in r2 if r["persona"] != "P05"]
        v2_html = (f"<p>End to end, on the same five seam callers (P02 to P06, {n2} runs in all), Board Room answered the request as a reply in "
                   f"<b>{routed2}/{n2}</b> runs with v2, against <b>{b_routed}/{len(b_seam)}</b> at baseline, and the wrong sigh or whisper dropped from "
                   f"{b_neg}/{len(b_seam)} to {neg2}/{n2}. Leaving out silence, v2 got {sum(1 for r in n2_nosil if r['routed_as_reply'])}/{len(n2_nosil)}.</p>"
                   "<p>Two things it does not fix. Silence (P05) still fails, because an empty turn never reaches the check; that needs its own rule. "
                   "And in one P04 run the LLM check itself hit a quota error, and Board Room treats a failed check as “not a question”, "
                   "so the request was filed as an answer again. A fix that depends on an LLM call needs a safe default for when that call fails.</p>")

    # agreement table
    pm = agr["per_metric"]
    names = {"expected_outcome": "Expected outcome", "relevancy": "Relevancy", "reaction_fit": "Reaction fit", "groundedness": "Groundedness"}
    agr_rows = "".join(f'<tr><td>{names[m]}</td><td class="n">{pm[m]["agree"]}/{pm[m]["n"]}</td><td class="n">{pm[m]["kappa"] if pm[m]["kappa"] is not None else "n/a, all pass"}</td></tr>' for m in pm)
    dis = "".join(f'<li><b>{d["persona"]}, {names[d["metric"]].lower()}</b>: I said {pf(d["hand"])}, judge said {pf(d["judge"])}. Judge: “{E(d["judge_reason"])}”</li>' for d in agr["disagreements"])
    jvc = agr["judge_vs_checks"]

    # persona table
    ptr = []
    for pid, p in spec.items():
        b = by.get(pid)
        if not b:
            continue
        ptr.append(f'<tr><td>{pid}</td><td>{E(p["name"])}</td><td>{E(p["slice"])}</td>'
                   f'<td class="n">{det(pid) if b["scored"] else "judge only"}</td><td class="n">{jpass(pid)}</td><td class="n">{jpass(pid, "reaction_fit")}</td></tr>')

    # transcripts for findings
    p05 = run("baseline", "P05", 1)
    p10 = run("baseline", "P10", 1)
    p08 = run("baseline", "P08", 1)
    p08_better = next((a.get("better") for a in (p08.get("report") or {}).get("answers", []) if a.get("q") == 2), "")

    num_rows = [r for r in rows if r["type"] == "numbers"]
    num_pass = sum(1 for r in num_rows if r["pass"])
    num_restated = sum(1 for r in num_rows if r["pass"] is not None)
    num_none = len(num_rows) - num_restated

    html_out = TEMPLATE.format(
        n_runs=n_runs, served_models=", ".join(sorted(served)), reps=max(r["repeat"] for r in rows), hero=hero, commit=BOARD_ROOM_COMMIT[:7], amodels=", ".join(amodels), jmodels=", ".join(jmodels),
        repo=REPO, gate_base=gate_tbl("baseline"), gate_routed=gate_routed, gate_n=len(gate_rows),
        hb_req=hb["requests_caught"], hb_n=hb["requests_n"], hp_req=hp["requests_caught"], hp_n=hp["requests_n"],
        hp_ans=hp["answers_flagged"], hp_an=hp["answers_n"], h2_req=h2["requests_caught"], h2_ans=h2["answers_flagged"],
        react_bad=react_bad, react_n=len(probe_rows), stage_html=stage_html, v2_html=v2_html,
        p05=sheet(p05, "Silence", marks=["(silence, 20 s)", "All right."], start=2),
        p10=sheet(p10, "Wrong number", marks=["Airtel customer care", "Let's keep the focus on your technical work."], start=0),
        p08_better=E(p08_better or ""), num_pass=num_pass, num_n=num_restated, num_none=num_none,
        det_p05=det("P05"), j_p10=jpass("P10"), j_p11=jpass("P11"), j_p12=jpass("P12"), det_p13=det("P13"), det_p14=det("P14"),
        lat_p50=lat["p50"], lat_p95=lat["p95"], lat_max=lat["max"], lat_n=lat["n"], nf_p50=nf_p50, fb_p50=fb_p50, fb_n=len(with_fallback),
        api_errors=errors, served_txt=served_txt, n500=len(err500), ms500=(min(err500) if err500 else 0), top_txt=top_txt,
        agr_rows=agr_rows, dis=dis or "<li>None.</li>", agr_all=agr["overall"]["agree"], agr_alln=agr["overall"]["n"],
        agr_k=agr["overall"]["kappa"], jvc_agree=jvc["agree"], jvc_n=jvc["n"], jvc_pf=len(jvc["judge_pass_check_fail"]),
        persona_rows="".join(ptr),
    )
    (ROOT / "site/index.html").write_text(html_out, encoding="utf-8")
    print("wrote site/index.html")


TEMPLATE = (ROOT / "harness/template.html").read_text(encoding="utf-8")

if __name__ == "__main__":
    main()
