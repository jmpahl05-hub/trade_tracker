"""File storage + optional GitHub sync.

Streamlit Cloud's disk is wiped when the app restarts, so edits made in the app are
only permanent if they are also committed back to your GitHub repo. Add this to the
app's Secrets (Streamlit Cloud -> app -> Settings -> Secrets) to turn that on:

    [github]
    token  = "ghp_xxx"            # fine-grained token, Contents: read & write on this repo
    repo   = "your-user/your-repo"
    branch = "main"
    folder = "data"               # folder in the repo that holds trades.csv etc. (optional)

Without it the app still works; it just saves to local disk (fine when run on your own computer).
"""
import base64, json
from pathlib import Path
import pandas as pd

from core import INPUT_COLS

DATA = Path(__file__).parent / "data"
ROOT = Path(__file__).parent
SHOTS = ROOT / "static" / "screenshots"   # served at /app/static/screenshots/<file>
FILES = {"live": "trades.csv", "backtest": "backtests.csv"}


DEFAULT_SETTINGS = {"weights": {"rejection": 25, "liquidity": 35, "vshape": 40}, "tf_credit": {"5m": 0.6, "15m": 0.7, "1H": 0.8, "4H": 0.9, "Daily": 1, "Weekly": 1}, "type_bonus": {"FVG rejection": 0, "Data high/low sweep in FVG": 0.2}, "pool_credit": {"Data high/low": 0.8, "Equal highs/lows": 0.65, "Relative equal highs/lows": 0.5, "Untapped FVG": 0.35}, "stack_bonus": 0.1, "sessions": ["Asia", "London", "NY AM", "NY PM"], "grades": [[0.0, "F"], [40.0, "D"], [55.0, "C"], [70.0, "B"], [85.0, "A"], [95.0, "A+"]], "be_band": 0.1, "instruments": ["ES", "MES", "MNQ", "NQ"]}


def load_settings() -> dict:
    """Read data/settings.json; fall back to the built-in defaults if it is missing."""
    p = DATA / "settings.json"
    if p.exists():
        return json.loads(p.read_text())
    return json.loads(json.dumps(DEFAULT_SETTINGS))


def load_log(kind: str) -> pd.DataFrame:
    p = DATA / FILES[kind]
    df = pd.read_csv(p, dtype=str) if p.exists() else pd.DataFrame(columns=INPUT_COLS)
    for c in INPUT_COLS:
        if c not in df:
            df[c] = ""
    df = df[INPUT_COLS].fillna("")
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce").dt.date
    for c in ("IntendedRR", "ResultR"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


# ------------------------------------------------------------------ GitHub sync
def _gh():
    try:
        import streamlit as st
        cfg = st.secrets.get("github")
        return dict(cfg) if cfg else None
    except Exception:
        return None


def github_enabled() -> bool:
    c = _gh()
    return bool(c and c.get("token") and c.get("repo"))


def _push(rel_path: str, content: bytes, message: str):
    """rel_path is relative to the data folder, or starts with 'static/' for screenshots."""
    import requests
    c = _gh()
    folder = c.get("folder", "data").strip("/")
    repo_path = rel_path if rel_path.startswith("static/") else f"{folder}/{rel_path}"
    url = f"https://api.github.com/repos/{c['repo']}/contents/{repo_path}"
    h = {"Authorization": f"Bearer {c['token']}", "Accept": "application/vnd.github+json"}
    branch = c.get("branch", "main")
    r = requests.get(url, headers=h, params={"ref": branch}, timeout=30)
    body = {"message": message, "content": base64.b64encode(content).decode(), "branch": branch}
    if r.status_code == 200:
        body["sha"] = r.json()["sha"]
    r = requests.put(url, headers=h, json=body, timeout=60)
    r.raise_for_status()


def save_log(kind: str, df: pd.DataFrame) -> str:
    out = df[INPUT_COLS].copy()
    out["Date"] = pd.to_datetime(out["Date"], errors="coerce").dt.strftime("%Y-%m-%d").fillna("")
    out = out.fillna("")
    out = out[~(out.astype(str).apply(lambda col: col.str.strip()).eq("").all(axis=1))]
    DATA.mkdir(exist_ok=True)
    out.to_csv(DATA / FILES[kind], index=False)
    if github_enabled():
        try:
            _push(FILES[kind], (DATA / FILES[kind]).read_bytes(), f"Update {FILES[kind]} from app")
            return "Saved and synced to GitHub."
        except Exception as e:
            return f"Saved locally, but GitHub sync failed: {e}"
    return "Saved (local disk only; add GitHub secrets to keep it across restarts)."


def save_settings(S: dict) -> str:
    DATA.mkdir(exist_ok=True)
    (DATA / "settings.json").write_text(json.dumps(S, indent=2))
    if github_enabled():
        try:
            _push("settings.json", (DATA / "settings.json").read_bytes(), "Update settings from app")
            return "Saved and synced to GitHub."
        except Exception as e:
            return f"Saved locally, but GitHub sync failed: {e}"
    return "Saved (local disk only)."


def save_screenshot(kind: str, name: str, data: bytes) -> str:
    SHOTS.mkdir(parents=True, exist_ok=True)
    safe = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in name)
    fn = f"{kind}_{pd.Timestamp.now():%Y%m%d%H%M%S}_{safe}"
    (SHOTS / fn).write_bytes(data)
    if github_enabled():
        try:
            _push(f"static/screenshots/{fn}", data, f"Add screenshot {fn}")
        except Exception:
            pass
    return fn
