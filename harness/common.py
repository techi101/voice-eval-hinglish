"""Shared setup: import the real Board Room backend from a local checkout."""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BOARD_ROOM_DIR = Path(os.environ.get("BOARD_ROOM_DIR", r"C:\Users\Lenovo\Projects\board-room"))
BOARD_ROOM_COMMIT = "7324549280d7aa982d9e785b43c9a5b690869617"  # techi101/board-room main, tested as-is


def import_board_room(variant: str = "baseline"):
    """Return (app_module, board_module). variant='patched' installs fix/hinglish_gate.py."""
    if str(BOARD_ROOM_DIR) not in sys.path:
        sys.path.insert(0, str(BOARD_ROOM_DIR))
    from backend import app as app_module  # noqa: E402
    from backend import board  # noqa: E402
    if variant in ("patched", "v2"):
        sys.path.insert(0, str(ROOT))
        from fix import hinglish_gate
        (hinglish_gate.install if variant == "patched" else hinglish_gate.install_v2)(board)
    return app_module, board


def load_json(rel: str):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def save_json(rel: str, obj):
    p = ROOT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
