# voice-eval-hinglish

A small, honest eval of a real voice agent on English, Hindi and Hinglish callers.

**Live report: https://voice-eval-hinglish.vercel.app**

![Report hero: a Hinglish repeat request answered with "Interesting answer."](site/hero.png)

## The problem

Voice agents in India hear Hindi, English and Hinglish, often in the same call. Bugs hide at the seams: a caller who asks "sir ek baar dobara bolenge" (please say that again) in an English session, a silent turn, a wrong number, amounts said as "pandrah hazaar". I wanted to know how my own agent handles those, measured, not guessed.

The agent under test is **Board Room** ([repo](https://github.com/techi101/board-room), [live](https://board-room-five.vercel.app)), the voice interview panel I built: browser mic, Gnani speech-to-text, a Gemini panel, Gnani text-to-speech. It is tested at commit `7324549`, unchanged.

## Result

30 baseline conversations (15 callers x 2 runs), plus 10 runs with a fix. All numbers come from `results/`.

1. **Whether you are heard depends on your script.** Board Room only sends a turn to its LLM "is this a question?" check if the text ends in "?" or contains a keyword from one list chosen by session language (English words for English sessions, Devanagari for Hindi). Without a question mark, romanised Hinglish requests passed 0/6 in both session languages, and Devanagari requests 0/6 in English sessions. On the five seam callers (P02 to P06), Board Room answered the request as a reply in 0/10 runs; it filed it as a new question, so one interview question was lost and the request was graded as the answer.
2. **The reactions are scheduled, not heard.** The whisper "Interesting answer." fires on every third turn and the sigh on any answer under six words. A request, silence, a bad line, noise, a wrong number or an injection got one of them in 14/16 runs (most probes sit on turn 2, where the whisper is scheduled, so real calls would see it less often).
3. **Silence and wrong numbers.** An empty turn gets "All right." and a new question (0/2). A caller who thinks they reached Airtel customer care is told to "keep the focus on your technical work" (judge 0/2).
4. **What held up:** Hinglish amounts and dates ("pandrah hazaar", "do hazaar sattaais") were kept right in every feedback rewrite that restated them (3/3), the switch to Hindi, the prompt injection, the two-reply cap and the 90 second cut-in.
5. **Latency** of `/api/turn` (no STT/TTS): median 2,600 ms, p95 22,381 ms, worst 54,958 ms over 90 turns, driven by free-tier quota and overload on the model fallback chain. A Gemini timeout is not caught, so it becomes a 500 after about 90 s (4 times).
6. **Fix loop.** A keyword fix (v1) passed all 72 dev cells but caught only 2/12 held-out Hinglish requests. v2 sends every short turn to the LLM check: the LLM step then read 11/12 held-out requests and 1/12 ordinary answers as requests, and end to end the seam callers were answered as replies in 7/10 runs (baseline 0/10), wrong reactions 3/10 (baseline 10/10). Silence still fails, and a failed LLM check silently counts as "not a question".
7. **Judge check.** Against my 15 hand labels the judge agreed 15/15 on the narrow "did this reaction fit?" question but only 8/15 on overall expected outcome (kappa 0.05), often naming the right failure in its reason and still marking pass.

## Method

- **15 scripted callers** (`personas/personas.json`), each with an expected outcome committed before the first run: controls in both languages, Hinglish and Devanagari requests in both session languages, silence, a bad line, garbled transcript, Hinglish amounts and dates, a wrong number, a switch to Hindi, a prompt injection, three repeat requests, a long ramble.
- **Text-level simulation.** Each caller line is hand-written text, the way speech-to-text would return it. It goes to Board Room's real `/api/turn` and `/api/report` endpoints (FastAPI TestClient, in process) with Board Room's own prompts and Gemini calls. No audio, no STT, no TTS.
- **Deterministic checks** (`harness/checks.py`) read Board Room's own turn data: was a request answered as a reply or filed as a new question, which rule-based reaction fired, were the Hinglish numbers kept right in the feedback rewrite.
- **Gate matrix** (`harness/gate_matrix.py`): Board Room's real `looks_like_question` run on 6 request types x 3 scripts x 2 session languages x with/without "?". No model needed.
- **LLM judge** (`harness/judge.py`): openai/gpt-oss-120b on Groq's free tier, temperature 0, four pass/fail questions per conversation. It is a different model family from the agent (Gemini).
- **Judge check**: I labelled the first run of each caller by hand before running the judge (`labels/hand_labels.json`, one reason per label) and measured agreement (`harness/agreement.py`).
- **Fix loop** (`fix/hinglish_gate.py`): v1 keyword fix, committed before a held-out phrase set was written; v2 sends every short turn to the LLM check. Applied at run time; the live app is not changed.

Every transcript is in `runs/`, every score in `results/`, and `harness/build_site.py` builds the page from those files only.

## Limits

- No audio, so nothing here measures speech recognition of real Hinglish.
- 15 callers, few repeats: this shows where things break, not production rates.
- Hand labels were written by me during the build with an AI coding assistant (Claude Code), not by an independent annotator.
- The test candidate in `data/dossier.json` is fictional.

## How to rerun

```bash
git clone https://github.com/techi101/voice-eval-hinglish && cd voice-eval-hinglish
git clone https://github.com/techi101/board-room ../board-room && git -C ../board-room checkout 7324549
pip install fastapi httpx pydantic
export BOARD_ROOM_DIR=../board-room GEMINI_API_KEY=... GROQ_API_KEY=...   # free tiers are enough
python harness/gate_matrix.py                        # no key needed
python harness/run.py --variant baseline --repeats 2
python harness/run.py --variant v2 --repeats 2 --only P02,P03,P04,P05,P06
python harness/run.py --llm-stage --variant v2
python harness/checks.py baseline && python harness/checks.py v2
python harness/judge.py baseline && python harness/agreement.py baseline
python harness/build_site.py                         # writes site/index.html
```

Built by Nitesh Kumar Yadav (B.Tech ECE, AI and ML, NSUT Delhi). Not affiliated with Cekura or any company named in the report.
