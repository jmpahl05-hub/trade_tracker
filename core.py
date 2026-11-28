"""Scoring + statistics. Pure pandas, no Streamlit. Mirrors the workbook formulas."""
import numpy as np
import pandas as pd

INPUT_COLS = ["Date", "Session", "Instrument", "Direction", "RejTF", "RejType", "LRLR",
              "DataHL", "EqualHL", "RelEqHL", "UntappedFVG", "UntappedTF", "VShape",
              "IntendedRR", "MovedBE", "BETime", "ResultR", "Screenshot", "Notes"]
CALC_COLS = ["Valid", "Pools", "Score", "Grade", "Outcome"]
POOL_COLS = {"DataHL": "Data high/low", "EqualHL": "Equal highs/lows",
             "RelEqHL": "Relative equal highs/lows", "UntappedFVG": "Untapped FVG"}


def _yes(s):
    return s.astype(str).str.strip().str.lower().eq("yes")


def compute(df: pd.DataFrame, S: dict) -> pd.DataFrame:
    """Add Valid / Pools / Score / Grade / Outcome (same rules as the Trade Log sheet)."""
    d = df.copy().reset_index(drop=True)
    for c in INPUT_COLS:
        if c not in d:
            d[c] = np.nan
    d["ResultR"] = pd.to_numeric(d["ResultR"], errors="coerce")
    d["IntendedRR"] = pd.to_numeric(d["IntendedRR"], errors="coerce")
    d["Date"] = pd.to_datetime(d["Date"], errors="coerce")
    d.insert(0, "#", np.arange(1, len(d) + 1))

    pools = pd.concat([_yes(d[c]) for c in POOL_COLS], axis=1)
    pools.columns = list(POOL_COLS)
    d["Pools"] = pools.sum(axis=1).astype(int)
    d["Valid"] = np.where(_yes(d["LRLR"]) & (d["Pools"] >= 1), "Yes", "No")

    w = S["weights"]
    pool_credit = dict(zip(POOL_COLS, S["pool_credit"].values()))  # same order as Grading Key
    scores = []
    for i, r in d.iterrows():
        if r["Valid"] != "Yes" or pd.isna(r["RejTF"]) or pd.isna(r["RejType"]) or pd.isna(r["VShape"]) \
                or r["RejTF"] not in S["tf_credit"] or r["RejType"] not in S["type_bonus"]:
            scores.append(np.nan); continue
        rej = w["rejection"] * min(1, S["tf_credit"][r["RejTF"]] + S["type_bonus"][r["RejType"]])
        best = max([pool_credit[c] for c in POOL_COLS if pools.loc[i, c]] + [0])
        liq = w["liquidity"] * min(1, best + S["stack_bonus"] * max(0, r["Pools"] - 1))
        v = w["vshape"] * (1 if _yes(pd.Series([r["VShape"]])).iloc[0] else 0)
        scores.append(rej + liq + v)
    d["Score"] = scores

    cuts = sorted(S["grades"])
    def grade(row):
        if row["Valid"] == "No":
            return "N/V"
        if pd.isna(row["Score"]):
            return ""
        g = cuts[0][1]
        for lo, name in cuts:
            if row["Score"] >= lo:
                g = name
        return g
    d["Grade"] = d.apply(grade, axis=1)

    def outcome(r):
        if pd.isna(r):
            return ""
        return "BE" if abs(r) <= S["be_band"] else ("Win" if r > 0 else "Loss")
    d["Outcome"] = d["ResultR"].map(outcome)
    return d


# ---------------------------------------------------------------- statistics
def _pct(x):
    return np.nan if x is None else x


def overall(d: pd.DataFrame, S: dict) -> pd.DataFrame:
    """The OVERALL PERFORMANCE table: All trades vs Valid setups only."""
    def stats(x: pd.DataFrame, is_all: bool):
        t = x[x["ResultR"].notna()]
        wins, losses, bes = (t["Outcome"] == "Win").sum(), (t["Outcome"] == "Loss").sum(), (t["Outcome"] == "BE").sum()
        n = len(t)
        aw = t.loc[t["Outcome"] == "Win", "ResultR"].mean()
        al = t.loc[t["Outcome"] == "Loss", "ResultR"].mean()
        gross_l = t.loc[t["Outcome"] == "Loss", "ResultR"].sum()
        tot = t["ResultR"].sum()
        return {
            "Total trades": n, "Wins": wins, "Losses": losses, "Break-evens": bes,
            "Break-even rate": bes / n if n else np.nan,
            "Win rate": wins / (wins + losses) if wins + losses else np.nan,
            "Average win (R)": aw, "Average loss (R)": al,
            "Realized reward : risk": aw / abs(al) if pd.notna(aw) and pd.notna(al) and al != 0 else np.nan,
            "Average intended RR": t["IntendedRR"].mean(),
            "Expectancy (avg R per trade)": tot / n if n else np.nan,
            "Total R": tot,
            "Profit factor": t.loc[t["Outcome"] == "Win", "ResultR"].sum() / abs(gross_l) if gross_l else np.nan,
            "Average trade score": x["Score"].mean(),
        }
    a = stats(d, True)
    v = stats(d[d["Valid"] == "Yes"], False)
    notes = {
        "Break-evens": "Within the break-even band set in Settings",
        "Break-even rate": "Break-evens / total trades. Does not affect win rate",
        "Win rate": "Wins / (wins + losses). Break-evens left out",
        "Realized reward : risk": "Average win / average loss",
        "Average intended RR": "From your Intended RR column",
        "Expectancy (avg R per trade)": "Break-evens count as 0R trades",
        "Profit factor": "Gross R won / gross R lost",
        "Average trade score": "Out of 100, valid setups only",
    }
    out = pd.DataFrame({"Metric": list(a), "All trades": list(a.values()), "Valid setups only": list(v.values())})
    out["Note"] = out["Metric"].map(notes).fillna("")
    t = d[d["ResultR"].notna()]
    extra = pd.DataFrame([
        {"Metric": "Invalid trades (rule breaks)", "All trades": (d["Valid"] == "No").sum(), "Valid setups only": np.nan,
         "Note": "No LRLR or no pool marked at the target"},
        {"Metric": "R from invalid trades", "All trades": d.loc[d["Valid"] == "No", "ResultR"].sum(), "Valid setups only": np.nan, "Note": ""},
    ])
    return pd.concat([out, extra], ignore_index=True)


def breakdown(d: pd.DataFrame, key, labels) -> pd.DataFrame:
    """Valid setups with a result, grouped. `key` is a column name or {label: column} for pool flags."""
    v = d[(d["Valid"] == "Yes") & d["ResultR"].notna()]
    rows = []
    for lab in labels:
        if isinstance(key, dict):
            col = [c for c, n in key.items() if n == lab][0]
            g = v[_yes(v[col])]
        else:
            g = v[v[key].astype(str) == str(lab)]
        w, l = (g["Outcome"] == "Win").sum(), (g["Outcome"] == "Loss").sum()
        rows.append({"Group": lab, "Trades": len(g), "Wins": w,
                     "Win rate (excl. BE)": w / (w + l) if w + l else np.nan,
                     "Avg R": g["ResultR"].sum() / len(g) if len(g) else np.nan,
                     "Total R": g["ResultR"].sum(), "Break-evens": (g["Outcome"] == "BE").sum()})
    return pd.DataFrame(rows)


def monthly(d: pd.DataFrame, first_month: pd.Timestamp, months: int = 24) -> pd.DataFrame:
    t = d[d["ResultR"].notna()].copy()
    def row(label, x):
        n = len(x); w = (x["Outcome"] == "Win").sum(); l = (x["Outcome"] == "Loss").sum(); e = (x["Outcome"] == "BE").sum()
        tot = x["ResultR"].sum(); gl = x.loc[x["Outcome"] == "Loss", "ResultR"].sum()
        return {"Month": label, "Trades": n, "Wins": w, "Losses": l, "Break-evens": e,
                "Win rate (excl. BE)": w / (w + l) if w + l else np.nan,
                "BE rate": e / n if n else np.nan, "Total R": tot if n else np.nan,
                "Avg R per trade": tot / n if n else np.nan,
                "Avg win (R)": x.loc[x["Outcome"] == "Win", "ResultR"].mean(),
                "Avg loss (R)": x.loc[x["Outcome"] == "Loss", "ResultR"].mean(),
                "Profit factor": x.loc[x["Outcome"] == "Win", "ResultR"].sum() / abs(gl) if gl else np.nan,
                "Avg score": x["Score"].mean(), "Invalid trades": (x["Valid"] == "No").sum()}
    rows = [row("ALL TIME", t)]
    start = pd.Timestamp(first_month).replace(day=1)
    for i in range(months):
        m = start + pd.DateOffset(months=i)
        x = t[(t["Date"] >= m) & (t["Date"] < m + pd.DateOffset(months=1))]
        rows.append(row(m.strftime("%b %Y"), x))
    out = pd.DataFrame(rows)
    mask = out["Month"] != "ALL TIME"
    last = t["Date"].max()
    out["Cumulative R"] = np.nan
    out.loc[mask, "Cumulative R"] = out.loc[mask, "Total R"].fillna(0).cumsum()
    out.loc[0, "Cumulative R"] = out.loc[0, "Total R"]
    if pd.notna(last):
        keep = pd.to_datetime(out.loc[mask, "Month"], format="%b %Y") <= last
        out.loc[mask & ~keep.reindex(out.index, fill_value=False), "Cumulative R"] = np.nan
    return out


def history(d: pd.DataFrame) -> pd.DataFrame:
    t = d[d["ResultR"].notna()].copy()
    t["Cumulative R"] = t["ResultR"].cumsum()
    wins = (t["Outcome"] == "Win").cumsum(); losses = (t["Outcome"] == "Loss").cumsum()
    t["Running win rate (excl. BE)"] = (wins / (wins + losses)).where(wins + losses > 0)
    t["Running avg R"] = t["Cumulative R"] / np.arange(1, len(t) + 1)
    t["Drawdown from peak (R)"] = t["Cumulative R"] - np.maximum(0, t["Cumulative R"].cummax())
    return t[["#", "Date", "Session", "Instrument", "Direction", "Grade", "Outcome", "ResultR",
              "Cumulative R", "Running win rate (excl. BE)", "Running avg R", "Drawdown from peak (R)"]]


# ---------------------------------------------------------------- trade review ("coach")
def coach(d: pd.DataFrame, n: int, S: dict) -> dict:
    """Rule-based review of one trade using the Grading Key. Returns score parts + feedback lists."""
    r = d[d["#"] == n].iloc[0]
    w = S["weights"]
    pool_names = list(POOL_COLS.values())
    pool_credit = dict(zip(POOL_COLS, S["pool_credit"].values()))
    flags = {c: str(r[c]).strip().lower() == "yes" for c in POOL_COLS}
    present = [POOL_COLS[c] for c, on in flags.items() if on]
    P = int(r["Pools"])
    best = max([pool_credit[c] for c, on in flags.items() if on] + [0])
    tf_cr = S["tf_credit"].get(r["RejTF"], 0)
    tb = S["type_bonus"].get(r["RejType"], 0)
    stack = S["stack_bonus"]
    v_yes = str(r["VShape"]).strip().lower() == "yes"
    lrlr = str(r["LRLR"]).strip().lower() == "yes"
    valid = r["Valid"] == "Yes"
    R, rr = r["ResultR"], r["IntendedRR"]
    outcome = r["Outcome"]
    be_moved = str(r["MovedBE"]).strip().lower() == "yes"

    rej_pts = w["rejection"] * min(1, tf_cr + tb)
    liq_pts = w["liquidity"] * min(1, best + stack * max(0, P - 1))
    v_pts = w["vshape"] if v_yes else 0
    parts = [("Rejection area", rej_pts, w["rejection"]), ("Liquidity target", liq_pts, w["liquidity"]),
             ("V-shape entry", v_pts, w["vshape"])]

    right, wrong, tips = [], [], []
    # --- rules / validity
    if lrlr:
        right.append("Traded with good structure (LRLR present): the main rule for a valid setup.")
    else:
        wrong.append("No LRLR. Trading without clean structure breaks your validity rule, so this trade is not gradable.")
    if P >= 1:
        right.append(f"Had {P} liquidity pool{'s' if P > 1 else ''} at the target ({', '.join(present)}).")
    else:
        wrong.append("No liquidity pool marked at the target. Without a pool you have nothing to aim at, which makes the trade invalid.")
    # --- scoring components
    if v_yes:
        right.append(f"V-shape entry: your most heavily weighted criterion ({w['vshape']:g} pts). Keep waiting for this.")
    else:
        wrong.append(f"No V-shape entry. That left {w['vshape']:g} points on the table, the biggest single criterion in your grading.")
    if r["RejTF"] in S["tf_credit"]:
        if tf_cr >= 0.9:
            right.append(f"Rejected from a {r['RejTF']} FVG: higher-timeframe rejection carries more weight.")
        elif tf_cr <= 0.7:
            wrong.append(f"Rejection came from a {r['RejTF']} FVG, which earns only {tf_cr:.0%} credit in your grading key. A higher-timeframe FVG is the stronger area to reject from.")
    if "sweep" in str(r["RejType"]).lower():
        right.append("Rejection included a data high/low sweep in the FVG, which adds a bonus.")
    if best >= 0.8:
        right.append("Targeted a data high/low, your top-ranked liquidity pool.")
    elif 0 < best <= 0.5:
        wrong.append("Target pool is low-ranked (relative equal highs/lows or untapped FVG only). A data or equal high/low is a stronger magnet.")
    if P >= 3:
        right.append(f"Stacked {P} pools at the target, which lifts the liquidity score toward its cap.")
    elif P == 1:
        tips.append("Only one pool at the target. Look for setups where two or more pools line up at the same level.")

    # --- execution / management
    if pd.notna(R):
        if outcome == "Win":
            cap = R / rr if pd.notna(rr) and rr > 0 else np.nan
            if pd.notna(cap) and cap >= 0.9:
                right.append(f"Captured {R:+.2f}R, close to the {rr:.2f}R you planned.")
            elif pd.notna(cap):
                wrong.append(f"Banked {R:+.2f}R against a planned {rr:.2f}R ({cap:.0%} of the plan). Check whether the exit followed your plan or was early.")
            if not valid:
                wrong.append("This was a winner on an invalid setup. It's the riskiest kind, because it rewards breaking the rules.")
        elif outcome == "Loss":
            if valid and (r["Score"] or 0) >= 70:
                right.append("Stuck to the process: a valid, well-graded setup. A full loss here is within normal variance.")
            elif valid:
                wrong.append("Lower-graded setup that lost. Lower grades should be taken less often or skipped.")
            if not be_moved:
                tips.append("Did not move to break-even. If price offered a clear swing in your favor first, review your BE rule.")
        else:  # BE
            if be_moved:
                tips.append("Stopped out at break-even. Review the chart: did price reach the target afterwards? If it did, your BE placement may be too tight.")
            if not valid:
                right.append("Break-even on an invalid setup: you kept the damage small.")
        if be_moved and outcome == "Win":
            right.append("Moved to break-even and still captured the winner, so you managed risk without cutting the trade short.")
    if not valid and pd.notna(R) and outcome == "Loss":
        wrong.append("Loss on an invalid setup: a rule break, not a market loss. Count it as a discipline miss.")

    # --- what would raise the score
    if valid:
        gains = []
        if not v_yes:
            gains.append((w["vshape"], f"Waiting for a V-shape entry would have added about +{w['vshape']:g} points."))
        top_tf = max(S["tf_credit"].values())
        g_tf = w["rejection"] * (min(1, top_tf + tb) - min(1, tf_cr + tb))
        if g_tf > 0:
            tops = [k for k, v in S["tf_credit"].items() if v == top_tf]
            gains.append((g_tf, f"A {'/'.join(tops)} rejection FVG would have added about +{g_tf:.1f} points."))
        g_pool = w["liquidity"] * (min(1, 0.8 + stack * max(0, P - 1)) - min(1, best + stack * max(0, P - 1))) if best < 0.8 else 0
        if g_pool > 0:
            gains.append((g_pool, f"Targeting a data high/low instead would have added about +{g_pool:.1f} points."))
        if P < 4:
            g_st = w["liquidity"] * (min(1, best + stack * P) - min(1, best + stack * max(0, P - 1)))
            if g_st > 0:
                gains.append((g_st, f"One more pool stacked at the target would have added about +{g_st:.1f} points."))
        for _, t in sorted(gains, reverse=True)[:3]:
            tips.append(t)

    # --- your own numbers for context (small samples flagged)
    v = d[(d["Valid"] == "Yes") & d["ResultR"].notna()]
    if valid and r["Grade"] in set(v["Grade"]):
        g = v[v["Grade"] == r["Grade"]]
        note = " (small sample)" if len(g) < 10 else ""
        tips.append(f"Your {r['Grade']} setups so far: {len(g)} trades, avg {g['ResultR'].mean():+.2f}R{note}.")
    other = "No" if v_yes else "Yes"
    a, b = v[v["VShape"] == ("Yes" if v_yes else "No")], v[v["VShape"] == other]
    if len(a) >= 3 and len(b) >= 3:
        tips.append(f"V-shape {'Yes' if v_yes else 'No'}: avg {a['ResultR'].mean():+.2f}R over {len(a)} trades; "
                    f"V-shape {other}: avg {b['ResultR'].mean():+.2f}R over {len(b)}. Small samples, so treat as a hint.")

    return {"n": int(n), "valid": valid, "score": r["Score"], "grade": r["Grade"], "outcome": outcome, "R": R,
            "parts": parts, "right": right, "wrong": wrong, "tips": tips}
