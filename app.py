"""IFVG Trade Journal - Streamlit app (live trades, backtests, stats, settings)."""
from pathlib import Path
import datetime as dt
import numpy as np
import pandas as pd
import streamlit as st

import core
import storage
from core import INPUT_COLS, CALC_COLS, POOL_COLS

st.set_page_config(page_title="IFVG Trade Journal", page_icon="📈", layout="wide")

YESNO = ["Yes", "No"]
PAGES = ["Dashboard", "Trade Log", "Monthly Stats", "Trade History",
         "Backtest Dashboard", "Backtest Log", "Settings"]


# ------------------------------------------------------------------ helpers
def fmt_metric(name, v):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "n/a"
    if name in ("Break-even rate", "Win rate"):
        return f"{v:.1%}"
    if name in ("Total trades", "Wins", "Losses", "Break-evens", "Invalid trades (rule breaks)"):
        return f"{int(v)}"
    if name == "Average trade score":
        return f"{v:.1f}"
    return f"{v:.2f}"


def table_cfg(df):
    cfg = {}
    for c in df.columns:
        if c == "Win rate (excl. BE)" or c in ("BE rate",):
            cfg[c] = st.column_config.NumberColumn(c, format="%.0f%%")
        elif c in ("Avg R", "Total R", "Avg R per trade", "Avg win (R)", "Avg loss (R)", "Profit factor",
                   "Cumulative R", "Running avg R", "Drawdown from peak (R)", "ResultR"):
            cfg[c] = st.column_config.NumberColumn(c, format="%.2f")
        elif c == "Avg score":
            cfg[c] = st.column_config.NumberColumn(c, format="%.1f")
    return cfg


def pctify(df):
    out = df.copy()
    for c in ("Win rate (excl. BE)", "BE rate", "Running win rate (excl. BE)"):
        if c in out:
            out[c] = out[c] * 100
    if "Running win rate (excl. BE)" in out:
        out = out.rename(columns={"Running win rate (excl. BE)": "Running win rate (excl. BE)"})
    return out


def show(df, **kw):
    p = pctify(df)
    cfg = table_cfg(p)
    if "Running win rate (excl. BE)" in p:
        cfg["Running win rate (excl. BE)"] = st.column_config.NumberColumn(format="%.0f%%")
    st.dataframe(p, hide_index=True, use_container_width=True, column_config=cfg, **kw)


@st.cache_data(show_spinner=False)
def _img(path):
    return Path(path).read_bytes()


def computed(kind):
    S = storage.load_settings()
    raw = storage.load_log(kind)
    return core.compute(raw, S), S, raw


# ------------------------------------------------------------------ dashboards
def dashboard(kind):
    d, S, _ = computed(kind)
    title = "IFVG Trade Dashboard" if kind == "live" else "IFVG Backtest Dashboard"
    st.title(title)
    st.caption("Calculated from the " + ("Trade Log" if kind == "live" else "Backtest Log") +
               ". 'Valid setups only' excludes trades that broke your rules (no LRLR or no pool at the target).")
    if d["ResultR"].notna().sum() == 0:
        st.info("No completed trades yet. Add one on the log page.")
        return

    o = core.overall(d, S)
    row = o.set_index("Metric")
    c = st.columns(6)
    for col, (lab, m) in zip(c, [("Trades", "Total trades"), ("Total R", "Total R"), ("Win rate", "Win rate"),
                                  ("Expectancy (R)", "Expectancy (avg R per trade)"),
                                  ("Profit factor", "Profit factor"), ("Avg score", "Average trade score")]):
        col.metric(lab, fmt_metric(m, row.loc[m, "All trades"]))

    st.subheader("Overall performance")
    disp = o.copy()
    for col in ("All trades", "Valid setups only"):
        disp[col] = [fmt_metric(m, v) for m, v in zip(o["Metric"], o[col])]
    st.dataframe(disp, hide_index=True, use_container_width=True)

    h = core.history(d)
    left, right = st.columns(2)
    with left:
        st.subheader("Cumulative R")
        st.line_chart(h.set_index("#")["Cumulative R"])
    with right:
        st.subheader("Total R by grade (valid setups)")
        g = core.breakdown(d, "Grade", [x[1] for x in sorted(S["grades"], reverse=True)])
        st.bar_chart(g.set_index("")["Total R"])

    sections = [
        ("By grade (valid setups)", "Grade", [x[1] for x in sorted(S["grades"], reverse=True)]),
        ("By rejection FVG timeframe", "RejTF", list(S["tf_credit"])),
        ("By rejection type", "RejType", list(S["type_bonus"])),
        ("By pool present at target (a trade counts in every pool it had)", POOL_COLS, list(POOL_COLS.values())),
        ("By number of pools stacked", "Pools", [1, 2, 3, 4]),
        ("By session", "Session", S["sessions"]),
        ("Break-even management (moved to BE?)", "MovedBE", YESNO),
        ("By V-shape entry", "VShape", YESNO),
    ]
    for title, key, labels in sections:
        st.subheader(title)
        t = core.breakdown(d, key, labels)
        t.columns = [title.split(" (")[0].replace("By ", "").capitalize() if c == "" else c for c in t.columns]
        show(t)
    st.caption("Small samples are noisy. Treat these splits as meaningful only after a few dozen trades per bucket.")


def monthly_page():
    d, S, _ = computed("live")
    st.title("Monthly Stats (live trades only)")
    st.caption("Reads from the Trade Log only. Backtests are never included. Win rate leaves break-evens out.")
    first = d["Date"].min()
    default = (first if pd.notna(first) else pd.Timestamp.today()).replace(day=1).date()
    start = st.date_input("First month shown (24 months start from here)", value=default)
    m = core.monthly(d, pd.Timestamp(start))
    show(m)
    active = m[(m["Month"] != "ALL TIME") & (m["Trades"] > 0)]
    if len(active):
        st.subheader("Total R by month")
        st.bar_chart(active.set_index("Month")["Total R"])


def history_page():
    d, S, _ = computed("live")
    st.title("Trade History (live trades only)")
    st.caption("Every live trade in order, with running totals. Calculated automatically.")
    h = core.history(d)
    if h.empty:
        st.info("No completed trades yet.")
        return
    show(h)
    a, b = st.columns(2)
    with a:
        st.subheader("Cumulative R")
        st.line_chart(h.set_index("#")["Cumulative R"])
    with b:
        st.subheader("Drawdown from peak (R)")
        st.area_chart(h.set_index("#")["Drawdown from peak (R)"])


# ------------------------------------------------------------------ logs
def log_page(kind):
    d, S, raw = computed(kind)
    label = "Trade Log" if kind == "live" else "Backtest Log"
    st.title(("IFVG " + label))
    st.caption("Entry model: IFVG only. Edit cells directly, add rows at the bottom of the table, "
               "or use the form. Grey columns are calculated.")

    # ---- quick-add form
    with st.expander("➕ Add a trade", expanded=False):
        with st.form(f"add_{kind}", clear_on_submit=True):
            c1, c2, c3, c4 = st.columns(4)
            date = c1.date_input("Date", value=dt.date.today())
            session = c2.selectbox("Session", S["sessions"], index=min(2, len(S["sessions"]) - 1))
            inst = c3.selectbox("Instrument", S["instruments"])
            direction = c4.selectbox("Direction", ["Long", "Short"])
            c1, c2, c3, c4 = st.columns(4)
            tf = c1.selectbox("Rejection FVG timeframe", list(S["tf_credit"]))
            rtype = c2.selectbox("Rejection type", list(S["type_bonus"]))
            lrlr = c3.selectbox("LRLR present?", YESNO)
            vshape = c4.selectbox("V-shape entry?", YESNO)
            c1, c2, c3, c4 = st.columns(4)
            data_hl = c1.selectbox("Data high/low at target?", YESNO, index=1)
            eq = c2.selectbox("Equal highs/lows at target?", YESNO, index=1)
            rel = c3.selectbox("Relative equal highs/lows?", YESNO, index=1)
            unt = c4.selectbox("Untapped FVG at target?", YESNO, index=1)
            c1, c2, c3, c4 = st.columns(4)
            unt_tf = c1.selectbox("Untapped FVG timeframe", [""] + list(S["tf_credit"]))
            rr = c2.number_input("Intended RR", min_value=0.0, value=2.0, step=0.1)
            be = c3.selectbox("Moved to BE?", YESNO, index=1)
            betime = c4.text_input("BE time (ET, HH:MM)")
            res = st.number_input("Final result (R)  — leave 0 if still open and fix later", value=0.0, step=0.25)
            notes = st.text_area("Notes")
            shots = st.file_uploader("Screenshots", type=["png", "jpg", "jpeg"], accept_multiple_files=True)
            if st.form_submit_button("Add trade"):
                names = [storage.save_screenshot(kind, f.name, f.getvalue()) for f in shots]
                new = pd.DataFrame([{
                    "Date": date, "Session": session, "Instrument": inst, "Direction": direction,
                    "RejTF": tf, "RejType": rtype, "LRLR": lrlr, "DataHL": data_hl, "EqualHL": eq,
                    "RelEqHL": rel, "UntappedFVG": unt, "UntappedTF": unt_tf if unt == "Yes" else "",
                    "VShape": vshape, "IntendedRR": rr, "MovedBE": be, "BETime": betime, "ResultR": res,
                    "Screenshot": ";".join(names), "Notes": notes}])
                msg = storage.save_log(kind, pd.concat([raw, new], ignore_index=True))
                st.success("Trade added. " + msg)
                st.rerun()

    # ---- editable table
    show_df = d[["#"] + INPUT_COLS + CALC_COLS].copy()
    show_df["Date"] = show_df["Date"].dt.date
    for c in ("Session", "Instrument", "Direction", "RejTF", "RejType", "LRLR", "DataHL", "EqualHL",
              "RelEqHL", "UntappedFVG", "UntappedTF", "VShape", "MovedBE"):
        show_df[c] = show_df[c].replace("", None)
    sel = lambda opts, lab: st.column_config.SelectboxColumn(lab, options=opts)
    cfg = {
        "#": st.column_config.NumberColumn("#", disabled=True, width="small"),
        "Date": st.column_config.DateColumn("Date"),
        "Session": sel(S["sessions"], "Session"),
        "Instrument": sel(S["instruments"], "Instrument"),
        "Direction": sel(["Long", "Short"], "Direction"),
        "RejTF": sel(list(S["tf_credit"]), "Rejection TF"),
        "RejType": sel(list(S["type_bonus"]), "Rejection type"),
        "LRLR": sel(YESNO, "LRLR?"), "DataHL": sel(YESNO, "Data H/L?"), "EqualHL": sel(YESNO, "Equal H/L?"),
        "RelEqHL": sel(YESNO, "Rel. equal H/L?"), "UntappedFVG": sel(YESNO, "Untapped FVG?"),
        "UntappedTF": sel(list(S["tf_credit"]), "Untapped FVG TF"), "VShape": sel(YESNO, "V-shape?"),
        "IntendedRR": st.column_config.NumberColumn("Intended RR", format="%.2f"),
        "MovedBE": sel(YESNO, "Moved to BE?"), "BETime": st.column_config.TextColumn("BE time (ET)"),
        "ResultR": st.column_config.NumberColumn("Final result (R)", format="%.2f"),
        "Screenshot": st.column_config.TextColumn("Screenshot files", disabled=True),
        "Notes": st.column_config.TextColumn("Notes", width="large"),
        "Valid": st.column_config.TextColumn("Valid setup?", disabled=True),
        "Pools": st.column_config.NumberColumn("Pools stacked", disabled=True),
        "Score": st.column_config.NumberColumn("Score (0-100)", format="%.1f", disabled=True),
        "Grade": st.column_config.TextColumn("Grade", disabled=True),
        "Outcome": st.column_config.TextColumn("Outcome", disabled=True),
    }
    edited = st.data_editor(show_df, column_config=cfg, num_rows="dynamic", hide_index=True,
                            use_container_width=True, key=f"editor_{kind}")
    c1, c2 = st.columns([1, 5])
    if c1.button("💾 Save changes", type="primary", key=f"save_{kind}"):
        out = edited[INPUT_COLS].copy()
        out["Screenshot"] = out["Screenshot"].fillna("")
        msg = storage.save_log(kind, out)
        st.success(msg)
        st.rerun()
    c2.caption("Tip: the # and calculated columns refresh after you save.")

    # ---- screenshots
    st.subheader("Screenshots")
    if d.empty:
        return
    n = st.selectbox("Trade #", d["#"].tolist(), key=f"shot_pick_{kind}")
    r = raw.iloc[n - 1]
    files = [f for f in str(r["Screenshot"]).split(";") if f]
    for f in files:
        p = storage.SHOTS / f
        if p.exists():
            st.image(_img(str(p)), caption=f, use_container_width=True)
        else:
            st.warning(f"{f} not found on disk.")
    if not files:
        st.caption("No screenshots attached to this trade.")
    ups = st.file_uploader("Attach screenshot(s) to this trade", type=["png", "jpg", "jpeg"],
                           accept_multiple_files=True, key=f"up_{kind}_{n}")
    if ups and st.button("Attach", key=f"attach_{kind}"):
        names = [storage.save_screenshot(kind, f.name, f.getvalue()) for f in ups]
        raw.loc[n - 1, "Screenshot"] = ";".join(files + names)
        st.success(storage.save_log(kind, raw))
        st.rerun()


# ------------------------------------------------------------------ settings
def settings_page():
    S = storage.load_settings()
    st.title("Grading Key & Settings")
    st.caption("Everything the score, grade and outcome depend on. Changing a value re-scores every trade.")

    st.subheader("Weights (points)")
    c = st.columns(4)
    S["weights"]["rejection"] = c[0].number_input("Rejection area", value=float(S["weights"]["rejection"]))
    S["weights"]["liquidity"] = c[1].number_input("Liquidity target", value=float(S["weights"]["liquidity"]))
    S["weights"]["vshape"] = c[2].number_input("V-shape entry", value=float(S["weights"]["vshape"]))
    total = sum(S["weights"].values())
    c[3].metric("Total (should be 100)", f"{total:g}")
    if abs(total - 100) > 1e-9:
        st.warning("Weights don't add up to 100, so scores won't top out at 100.")

    def kv_editor(title, key, k_label, v_label, fixed=True):
        st.subheader(title)
        df = pd.DataFrame({k_label: list(S[key]), v_label: list(S[key].values())})
        ed = st.data_editor(df, hide_index=True, use_container_width=True, key=f"set_{key}",
                            num_rows="fixed" if fixed else "dynamic", disabled=[k_label] if fixed else False)
        S[key] = {str(k): float(v) for k, v in zip(ed[k_label], ed[v_label]) if pd.notna(k) and str(k) != ""}

    a, b = st.columns(2)
    with a:
        kv_editor("Rejection FVG timeframe credit (× weight)", "tf_credit", "Timeframe", "Credit", fixed=False)
        kv_editor("Pool credit (× weight)", "pool_credit", "Pool", "Credit")
    with b:
        kv_editor("Rejection type bonus", "type_bonus", "Type", "Bonus", fixed=False)
        S["stack_bonus"] = st.number_input("Bonus per extra stacked pool", value=float(S["stack_bonus"]), step=0.05)
        S["be_band"] = st.number_input("Break-even band (± R)", value=float(S["be_band"]), step=0.05)

    st.subheader("Grades (keep ascending by minimum score)")
    g = pd.DataFrame(S["grades"], columns=["Minimum score", "Grade"])
    g = st.data_editor(g, hide_index=True, num_rows="dynamic", use_container_width=True, key="set_grades")
    S["grades"] = [[float(a), str(b)] for a, b in zip(g["Minimum score"], g["Grade"]) if pd.notna(a) and pd.notna(b)]

    a, b = st.columns(2)
    S["sessions"] = [x.strip() for x in a.text_area("Sessions (one per line)", "\n".join(S["sessions"])).splitlines() if x.strip()]
    S["instruments"] = [x.strip() for x in b.text_area("Instruments (one per line)", "\n".join(S["instruments"])).splitlines() if x.strip()]

    with st.expander("Validity rule & scoring assumptions"):
        st.markdown(
            "- A trade is **valid** only if LRLR is *Yes* and at least one liquidity pool is marked *Yes* at the target.\n"
            "- Score = weight × credit for rejection timeframe (+ type bonus, capped at 100%) + weight × best pool credit "
            "(+ stacking bonus, capped) + V-shape weight if *Yes*.\n"
            "- Untapped FVG timeframe is logged but doesn't change the score.\n"
            "- Break-even = final result within ± the band.")
    if st.button("💾 Save settings", type="primary"):
        st.success(storage.save_settings(S))
        st.rerun()


# ------------------------------------------------------------------ router
with st.sidebar:
    st.header("📈 IFVG Journal")
    page = st.radio("Go to", PAGES, label_visibility="collapsed")
    st.divider()
    st.caption("Cloud sync: " + ("✅ GitHub" if storage.github_enabled() else "⚠️ off (local disk only)"))

{"Dashboard": lambda: dashboard("live"), "Trade Log": lambda: log_page("live"),
 "Monthly Stats": monthly_page, "Trade History": history_page,
 "Backtest Dashboard": lambda: dashboard("backtest"), "Backtest Log": lambda: log_page("backtest"),
 "Settings": settings_page}[page]()
