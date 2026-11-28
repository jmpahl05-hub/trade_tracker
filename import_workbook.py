"""One-time import: IFVG Trade Journal .xlsx -> data/ (CSV + JSON + screenshots).

Usage:  python import_workbook.py path/to/IFVG_Trade_Journal.xlsx
Re-running overwrites data/trades.csv, data/backtests.csv and data/settings.json.
"""
import json, re, sys, datetime as dt
from pathlib import Path
import openpyxl
import pandas as pd

from core import INPUT_COLS

DATA = Path(__file__).parent / "data"
SHOTS = Path(__file__).parent / "static" / "screenshots"


def _t(v):
    if v is None or v == "":
        return ""
    if isinstance(v, dt.datetime):
        v = v.time()
    if isinstance(v, dt.time):
        return v.strftime("%H:%M")
    return str(v)


def read_log(ws):
    rows = []
    for r in range(5, ws.max_row + 1):
        if all(ws.cell(r, c).value in (None, "") for c in range(2, 21)):
            continue
        d = ws.cell(r, 2).value
        row = dict(zip(INPUT_COLS[:16], [ws.cell(r, c).value for c in range(2, 18)]))
        row["Date"] = d.date().isoformat() if isinstance(d, dt.datetime) else str(d or "")
        row["BETime"] = _t(row["BETime"])
        row["ResultR"] = ws.cell(r, 18).value
        row["Screenshot"] = ""
        row["Notes"] = ws.cell(r, 20).value or ""
        link = ws.cell(r, 19).value
        row["_link"] = re.search(r"!A(\d+)", link).group(1) if isinstance(link, str) and "!A" in link else None
        rows.append(row)
    return rows


def extract_shots(wb, sheet, prefix, rows):
    """Save images, return {header_row: [filenames]}."""
    ws = wb[sheet]
    heads = sorted(r for r in range(1, ws.max_row + 1)
                   if isinstance(ws.cell(r, 1).value, str) and re.match(r"(Live|Backtest) trades? #", ws.cell(r, 1).value))
    out = {}
    for im in sorted(ws._images, key=lambda i: i.anchor._from.row):
        r = im.anchor._from.row + 1
        h = max(x for x in heads if x <= r)
        out.setdefault(h, [])
        fn = f"{prefix}_{h}_{len(out[h]) + 1}.png"
        (SHOTS / fn).write_bytes(im._data())
        out[h].append(fn)
    return out


def settings_from_key(ws):
    g = lambda a: ws[a].value
    return {
        "weights": {"rejection": g("B4"), "liquidity": g("B5"), "vshape": g("B6")},
        "tf_credit": {ws.cell(r, 1).value: ws.cell(r, 2).value for r in range(10, 16)},
        "type_bonus": {ws.cell(r, 1).value: ws.cell(r, 2).value for r in range(18, 20)},
        "pool_credit": {ws.cell(r, 1).value: ws.cell(r, 3).value for r in range(22, 26)},
        "stack_bonus": g("B27"),
        "sessions": [ws.cell(r, 1).value for r in range(42, 46)],
        "grades": [[float(ws.cell(r, 1).value), ws.cell(r, 2).value] for r in range(48, 54)],
        "be_band": g("B55"),
        "instruments": ["MNQ", "NQ", "MES", "ES"],
    }


def main(path):
    DATA.mkdir(exist_ok=True); SHOTS.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.load_workbook(path)
    for f in SHOTS.glob("*"):
        f.unlink()
    for sheet_log, sheet_shots, prefix, out in [
        ("Trade Log", "Trade Screenshots", "live", "trades.csv"),
        ("Backtest Log", "Backtest Screenshots", "backtest", "backtests.csv"),
    ]:
        rows = read_log(wb[sheet_log])
        shots = extract_shots(wb, sheet_shots, prefix, rows)
        for r in rows:
            h = int(r.pop("_link")) if r.get("_link") else None
            r["Screenshot"] = ";".join(shots.get(h, []))
        df = pd.DataFrame(rows, columns=INPUT_COLS)
        df.to_csv(DATA / out, index=False)
        print(f"{out}: {len(df)} rows, {sum(len(v) for v in shots.values())} images")
    s = settings_from_key(wb["Grading Key"])
    insts = set(pd.read_csv(DATA / "trades.csv")["Instrument"].dropna()) | set(pd.read_csv(DATA / "backtests.csv")["Instrument"].dropna())
    s["instruments"] = sorted(set(s["instruments"]) | insts)
    (DATA / "settings.json").write_text(json.dumps(s, indent=2))
    print("settings.json written")


if __name__ == "__main__":
    main(sys.argv[1])
