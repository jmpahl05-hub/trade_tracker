"""File storage + GitHub as the permanent datastore.

Streamlit Cloud's disk is wiped whenever the app restarts, so every save is also committed to GitHub,
and the latest data is pulled back from GitHub when the app starts. Secrets (app -> Settings -> Secrets):

    [github]
    token  = "github_pat_xxx"      # fine-grained token, Contents: read & write, this repo only
    repo   = "your-user/your-repo"
    branch = "journal-data"        # recommended: a separate branch, so saving never redeploys the app
    folder = "data"                # folder that holds trades.csv etc. (optional)

Without it the app still runs, but anything entered is lost on restart (fine on your own computer).
"""
import base64, io, json, time, zipfile
from collections import namedtuple
from pathlib import Path
import pandas as pd

from core import INPUT_COLS

DATA = Path(__file__).parent / "data"
ROOT = Path(__file__).parent
SHOTS = ROOT / "static" / "screenshots"   # served at /app/static/screenshots/<file>
FILES = {"live": "trades.csv", "backtest": "backtests.csv"}
DATA_FILES = ["trades.csv", "backtests.csv", "settings.json"]
UNSYNCED = DATA / ".unsynced"          # exists while some change has not reached GitHub

Result = namedtuple("Result", "level msg")   # level: "ok" | "warn" | "error"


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


# ------------------------------------------------------------------ GitHub
def _gh():
    try:
        import streamlit as st
        cfg = st.secrets.get("github")
        return dict(cfg) if cfg else None
    except Exception:
        return None


_TOKEN_PREFIXES = ("github_pat_", "ghp_", "gho_", "ghu_", "ghs_", "ghr_")


def config_problem():
    """Spot the common Secrets mistakes (never echoes the secret values back)."""
    c = _gh()
    if not c:
        return None
    tok, repo = str(c.get("token", "")).strip(), str(c.get("repo", "")).strip()
    if repo.startswith(_TOKEN_PREFIXES):
        return ("The `repo` line in Secrets contains your token. `repo` must be your GitHub username and repository name, "
                "like `your-username/your-repo`, and the token belongs on the `token` line.")
    if "/" in tok and not tok.startswith(_TOKEN_PREFIXES):
        return "The `token` line looks like a repo name. Put the token (starts with github_pat_) on `token` and `your-username/your-repo` on `repo`."
    if repo and "/" not in repo:
        return "`repo` must look like `your-username/your-repo` (the part after github.com/ in your repository's address)."
    return None


def github_enabled() -> bool:
    c = _gh()
    return bool(c and c.get("token") and c.get("repo") and not config_problem())


def _branch(c=None) -> str:
    return (c or _gh()).get("branch", "main")


def _req(method, path, **kw):
    import requests
    c = _gh()
    h = {"Authorization": f"Bearer {c['token']}", "Accept": kw.pop("accept", "application/vnd.github+json"),
         "X-GitHub-Api-Version": "2022-11-28"}
    url = f"https://api.github.com/repos/{c['repo']}" + (f"/{path}" if path else "")   # no trailing slash
    return getattr(requests, method)(url, headers=h, timeout=60, **kw)


def _repo_path(rel_path: str) -> str:
    c = _gh()
    return rel_path if rel_path.startswith("static/") else f"{c.get('folder', 'data').strip('/')}/{rel_path}"


_branch_ready = set()


def ensure_branch():
    """Create the data branch (from the default branch) if it does not exist yet."""
    c = _gh()
    b = _branch(c)
    key = (c["repo"], b)
    if key in _branch_ready:
        return
    r = _req("get", f"git/ref/heads/{b}")
    if r.status_code == 404:
        repo = _req("get", "")
        repo.raise_for_status()
        default = repo.json()["default_branch"]
        base = _req("get", f"git/ref/heads/{default}")
        base.raise_for_status()
        mk = _req("post", "git/refs", json={"ref": f"refs/heads/{b}", "sha": base.json()["object"]["sha"]})
        mk.raise_for_status()
    else:
        r.raise_for_status()
    _branch_ready.add(key)


def _push(rel_path: str, content: bytes, message: str):
    """rel_path is relative to the data folder, or starts with 'static/' for screenshots."""
    ensure_branch()
    c = _gh()
    path = _repo_path(rel_path)
    b64 = base64.b64encode(content).decode()
    r = _req("get", f"contents/{path}", params={"ref": _branch(c)})
    body = {"message": message, "content": b64, "branch": _branch(c)}
    if r.status_code == 200:
        j = r.json()
        if (j.get("content") or "").replace("\n", "") == b64:
            return                      # identical already, nothing to commit
        body["sha"] = j["sha"]
    elif r.status_code != 404:
        r.raise_for_status()
    _req("put", f"contents/{path}", json=body).raise_for_status()


def _mark(ok: bool):
    DATA.mkdir(exist_ok=True)
    if ok:
        UNSYNCED.unlink(missing_ok=True)
    else:
        UNSYNCED.write_text(time.strftime("%Y-%m-%d %H:%M:%S"))


def unsynced() -> bool:
    return UNSYNCED.exists()


def _sync_result(what: str, push_fn) -> Result:
    if not github_enabled():
        return Result("warn", f"{what} saved on this server only. Cloud save is OFF, so it will be LOST when the app restarts. "
                              "Set it up in Settings, or download a backup.")
    try:
        push_fn()
        _mark(True)
        return Result("ok", f"{what} saved and backed up to GitHub.")
    except Exception as e:
        _mark(False)
        return Result("error", f"{what} saved on this server but NOT backed up to GitHub ({e}). "
                               "It will be lost if the app restarts. Fix the connection in Settings, then press 'Push everything to GitHub'.")


def save_log(kind: str, df: pd.DataFrame) -> Result:
    out = df[INPUT_COLS].copy()
    out["Date"] = pd.to_datetime(out["Date"], errors="coerce").dt.strftime("%Y-%m-%d").fillna("")
    out = out.fillna("")
    out = out[~(out.astype(str).apply(lambda col: col.str.strip()).eq("").all(axis=1))]
    DATA.mkdir(exist_ok=True)
    out.to_csv(DATA / FILES[kind], index=False)
    return _sync_result("Trades" if kind == "live" else "Backtests",
                        lambda: _push(FILES[kind], (DATA / FILES[kind]).read_bytes(), f"Update {FILES[kind]} from app"))


def save_settings(S: dict) -> Result:
    DATA.mkdir(exist_ok=True)
    (DATA / "settings.json").write_text(json.dumps(S, indent=2))
    return _sync_result("Settings", lambda: _push("settings.json", (DATA / "settings.json").read_bytes(), "Update settings from app"))


def save_screenshots(kind: str, files) -> tuple:
    """files: iterable of (name, bytes). Returns (stored_filenames, error_or_None)."""
    SHOTS.mkdir(parents=True, exist_ok=True)
    names, err = [], None
    for name, data in files:
        safe = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in name)
        fn = f"{kind}_{pd.Timestamp.now():%Y%m%d%H%M%S%f}_{safe}"
        (SHOTS / fn).write_bytes(data)
        names.append(fn)
        if github_enabled():
            try:
                _push(f"static/screenshots/{fn}", data, f"Add screenshot {fn}")
            except Exception as e:
                err = str(e)
                _mark(False)
    return names, err


# ------------------------------------------------------------------ pull on start / push everything
_last_pull = 0.0


def sync_down(force: bool = False):
    """Load the latest data (and any missing screenshots) from GitHub. Returns a Result only on a problem."""
    global _last_pull
    if not github_enabled():
        return None
    if unsynced():
        return Result("error", "Some changes have not reached GitHub yet, so the app is showing this server's copy. "
                               "Open Settings and press 'Push everything to GitHub'.")
    if not force and time.time() - _last_pull < 60:
        return None
    try:
        c = _gh()
        DATA.mkdir(exist_ok=True)
        for f in DATA_FILES:
            r = _req("get", f"contents/{_repo_path(f)}", params={"ref": _branch(c)}, accept="application/vnd.github.raw+json")
            if r.status_code == 200:
                (DATA / f).write_bytes(r.content)
            elif r.status_code != 404:
                r.raise_for_status()
        r = _req("get", "contents/static/screenshots", params={"ref": _branch(c)})
        if r.status_code == 200:
            SHOTS.mkdir(parents=True, exist_ok=True)
            for item in r.json():
                if item.get("type") == "file" and not (SHOTS / item["name"]).exists():
                    g = _req("get", f"contents/static/screenshots/{item['name']}", params={"ref": _branch(c)},
                             accept="application/vnd.github.raw+json")
                    if g.status_code == 200:
                        (SHOTS / item["name"]).write_bytes(g.content)
        _last_pull = time.time()
    except Exception as e:
        return Result("error", f"Could not load the latest data from GitHub ({e}). Showing this server's copy, which may be out of date.")
    return None


def push_all() -> Result:
    if not github_enabled():
        return Result("warn", "Cloud save is not configured.")
    try:
        for f in DATA_FILES:
            if (DATA / f).exists():
                _push(f, (DATA / f).read_bytes(), f"Sync {f} from app")
        n = 0
        for p in sorted(SHOTS.glob("*")) if SHOTS.exists() else []:
            _push(f"static/screenshots/{p.name}", p.read_bytes(), f"Sync screenshot {p.name}")
            n += 1
        _mark(True)
        return Result("ok", f"Everything is backed up to GitHub ({len(DATA_FILES)} data files, {n} screenshots).")
    except Exception as e:
        _mark(False)
        return Result("error", f"Push failed: {e}")


def _diagnose_404(c) -> list:
    """The repo wasn't found: work out whether the token, the account or the repo name is the problem."""
    import requests
    h = {"Authorization": f"Bearer {c['token']}", "Accept": "application/vnd.github+json"}
    out = [(False, f"GitHub says repo '{c['repo']}' was not found for this token.")]
    try:
        u = requests.get("https://api.github.com/user", headers=h, timeout=30)
        if u.status_code == 401:
            return [(False, "GitHub rejected the token itself (invalid, deleted or expired, or pasted with extra characters). "
                            "Create a new token and paste it again on the `token` line.")]
        login = u.json().get("login", "?") if u.status_code == 200 else "?"
        out.append((True, f"The token is valid and belongs to account '{login}'."))
        rl = requests.get("https://api.github.com/user/repos", headers=h, params={"per_page": 100}, timeout=30)
        names = [x["full_name"] for x in rl.json()] if rl.status_code == 200 else []
        if names:
            out.append((True, "Repos this token can see: " + ", ".join(names)))
            wanted = c["repo"].lower()
            close = [n for n in names if n.lower() == wanted]
            if close and close[0] != c["repo"]:
                out.append((False, f"Capitalization differs. Use exactly: {close[0]}"))
            elif not close:
                out.append((False, "Your repo isn't in that list. Either fix the `repo` line to match one of those names exactly, "
                                   "or edit the token on GitHub and add the repo under 'Only select repositories'."))
        else:
            out.append((False, "This token can't see any repositories. On GitHub, edit the token and under "
                               "'Only select repositories' pick your journal repo, with Contents set to Read and write."))
    except Exception as e:
        out.append((False, f"Diagnosis failed: {e}"))
    return out


def check_connection() -> list:
    """Step-by-step check for the Settings page. Returns [(ok, text)]."""
    c = _gh()
    if not c or not c.get("token") or not c.get("repo"):
        return [(False, "No [github] token/repo found in Secrets. Add them (see the README) and reboot the app.")]
    if config_problem():
        return [(False, config_problem())]
    steps = []
    try:
        r = _req("get", "")
        if r.status_code == 401:
            return [(False, "GitHub rejected the token (invalid or expired). Create a new token and update Secrets.")]
        if r.status_code == 404:
            return _diagnose_404(c)
        r.raise_for_status()
        j = r.json()
        steps.append((True, f"Connected to {j['full_name']}."))
        if not (j.get("permissions") or {}).get("push", False):
            steps.append((False, "The token can read the repo but not write. Set 'Contents' to 'Read and write'."))
            return steps
        steps.append((True, "Token has write access."))
        ensure_branch()
        steps.append((True, f"Branch '{_branch(c)}' is ready."))
        f = _req("get", f"contents/{_repo_path('trades.csv')}", params={"ref": _branch(c)})
        steps.append((True, "Found trades.csv in the repo." if f.status_code == 200 else
                      "No trades.csv on that branch yet. It will be created at your next save, or press 'Push everything'."))
    except Exception as e:
        steps.append((False, f"Check failed: {e}"))
    return steps


# ------------------------------------------------------------------ backup / restore (works with or without GitHub)
def make_backup_zip() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in DATA_FILES:
            if (DATA / f).exists():
                z.write(DATA / f, f"data/{f}")
        for p in (sorted(SHOTS.glob("*")) if SHOTS.exists() else []):
            z.write(p, f"static/screenshots/{p.name}")
    return buf.getvalue()


def restore_backup(blob: bytes) -> Result:
    try:
        z = zipfile.ZipFile(io.BytesIO(blob))
    except Exception:
        return Result("error", "That isn't a valid backup zip.")
    n = 0
    DATA.mkdir(exist_ok=True)
    SHOTS.mkdir(parents=True, exist_ok=True)
    for name in z.namelist():
        parts = Path(name).parts
        if len(parts) == 2 and parts[0] == "data" and parts[1] in DATA_FILES:
            (DATA / parts[1]).write_bytes(z.read(name)); n += 1
        elif len(parts) == 3 and parts[:2] == ("static", "screenshots") and parts[2] not in ("", ".", ".."):
            (SHOTS / parts[2]).write_bytes(z.read(name)); n += 1
    if n == 0:
        return Result("error", "The zip had no journal files in it.")
    res = push_all() if github_enabled() else Result("warn", "Restored on this server only (cloud save is off).")
    return Result(res.level, f"Restored {n} files. " + res.msg)
