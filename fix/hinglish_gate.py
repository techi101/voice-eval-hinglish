"""Candidate fix for Board Room's 'is the candidate asking the panel something?' gate.

Board Room (backend/board.py, looks_like_question) only sends a candidate turn to the LLM
"is this a question?" check if the text ends with '?' or its first 14 words contain a
keyword from ONE list chosen by the session language. The lists are English-only for
English sessions and Devanagari (plus 'repeat'/'sorry') for Hindi sessions, so romanised
Hinglish never matches, and Devanagari never matches in an English session.

This fix keeps the same shape (cheap rule first, LLM confirms) but:
  1. checks the English AND Devanagari lists in every session, and
  2. adds romanised Hinglish request words.
A false positive only costs one extra LLM call, because the LLM still decides.

This list was frozen (committed) BEFORE the held-out phrase set in
personas/heldout_phrases.json was written. It is applied at run time by the harness
(--variant patched); the live Board Room app is not changed.
"""

HINGLISH_HINTS = [
    "dobara", "dubara", "dobaara", "phir se", "fir se", "ek baar aur", "ek bar aur",
    "samajh nahi", "samjh nahi", "samjha nahi", "samjhi nahi", "samajh nahin", "nahi samjha", "nahi samjhi",
    "kya matlab", "matlab kya", "kaun si", "kaunsi", "kaun sa", "konsi", "kon si", "kaun se",
    "awaaz", "aawaz", "awaz", "aavaaz", "sunai nahi", "sun nahi", "suna nahi",
    "kya main", "kya mai", "kya hum", "kya aap", "ek minute", "ek second", "thoda time",
    "repeat", "sorry", "pardon", "clear nahi",
]


def install(board_module):
    """Replace board.looks_like_question with the language-agnostic version."""
    en = board_module.ASK_HINTS["en"]
    hi = board_module.ASK_HINTS["hi"]
    hints = list(dict.fromkeys(en + hi + HINGLISH_HINTS))

    def looks_like_question(answer: str, lang: str) -> bool:
        a = (answer or "").strip().lower()
        if not a:
            return False
        if a.endswith("?"):
            return True
        head = " ".join(a.split()[:14])
        return any(h in head for h in hints)

    board_module.looks_like_question = looks_like_question
    return looks_like_question
