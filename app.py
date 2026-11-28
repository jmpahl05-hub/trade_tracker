"""IFVG Trade Journal - Streamlit app (live trades, backtests, stats, settings)."""
import datetime as dt
import numpy as np
import pandas as pd
import streamlit as st

import core
import storage
import ui
from core import INPUT_COLS, CALC_COLS, POOL_COLS

st.set_page_config(page_title="IFVG Journal", page_icon="📈", layout="wide",
                   initial_sidebar_state="collapsed")
ui.inject()

YESNO = ["Yes", "No"]
PAGES = ["Dashboard", "Trade Log", "Monthly", "History", "Backtest", "Backtest Log", "Settings"]
SHOT_URL = "/app/static/screenshots/"


def computed(kind):
    S = storage.load_settings()
    raw = storage.load_log(kind)
    return core.compute(raw, S), S, raw


def grades_desc(S):
    return [g[1] for g in sorted(S["grades"], reverse=True)]


# ------------------------------------------------------------------ dashboard
def breakdown_table(t, label):
    rows = [[ui.esc(r["Group"]), f'{int(r["Trades"])}', f'{int(r["Wins"])}', ui.pct(r["Win rate (excl. BE)"]),
             ui.signed(r["Avg R"]), ui.signed(r["Total R"]), f'{int(r["Break-evens"])}']
            for _, r in t.iterrows()]
    ui.table([label, "Trades", "Wins", "Win rate", "Avg R", "Total R", "BE"], rows)


def dashboard(kind):
    d, S, _ = computed(kind)
    if d["ResultR"].notna().sum() == 0:
        st.info("No completed trades yet. Add one on the log page.")
        return
    o = core.overall(d, S).set_index("Metric")
    A = lambda m: o.loc[m, "All trades"]
    V = lambda m: o.loc[m, "Valid setups only"]
    pf = A("Profit factor")
    ui.kpis([
        ("Total R", ui.signed(A("Total R")), f'{int(A("Total trades"))} trades'),
        ("Win rate", ui.pct(A("Win rate")), f'{int(A("Wins"))}W · {int(A("Losses"))}L · {int(A("Break-evens"))}BE'),
        ("Expectancy", ui.signed(A("Expectancy (avg R per trade)")), "avg R per trade"),
        ("Profit factor", ui.ratio(pf), "gross won / lost"),
        ("Avg R:R", ui.num(A("Realized reward : risk")), f'intended {A("Average intended RR"):.2f}'),
        ("Avg score", ui.num(A("Average trade score"), "{:.1f}"), "valid setups, /100"),
    ])

    left, right = st.columns([5, 7], gap="medium")
    with left:
        ui.section("Overall performance")
        fmt = {
            "Total trades": lambda v: f"{int(v)}", "Wins": lambda v: f"{int(v)}", "Losses": lambda v: f"{int(v)}",
            "Break-evens": lambda v: f"{int(v)}", "Break-even rate": lambda v: ui.num(v * 100, "{:.0f}%"),
            "Win rate": ui.pct, "Average win (R)": ui.signed, "Average loss (R)": ui.signed,
            "Realized reward : risk": ui.num, "Average intended RR": ui.num,
            "Expectancy (avg R per trade)": ui.signed, "Total R": ui.signed,
            "Profit factor": lambda v: ui.num(v), "Average trade score": lambda v: ui.num(v, "{:.1f}"),
            "Invalid trades (rule breaks)": lambda v: f"{int(v)}", "R from invalid trades": ui.signed,
        }
        rows = []
        for m, r in o.iterrows():
            f = fmt.get(m, ui.num)
            cells = [f'<span title="{ui.esc(r["Note"])}">{ui.esc(m)}</span>']
            for c in ("All trades", "Valid setups only"):
                cells.append(ui.num(None) if pd.isna(r[c]) else f(r[c]))
            rows.append((cells, "tot" if m in ("Total R", "Win rate") else ""))
        ui.table(["Metric", "All", "Valid only"], rows)
    with right:
        h = core.history(d)
        ui.section("Cumulative R")
        ui.line_chart(h, "#", "Cumulative R", height=170)
        ui.section("Total R by grade (valid setups)")
        g = core.breakdown(d, "Grade", grades_desc(S))
        ui.bar_chart(g, "Group", "Total R", height=150)

    ui.section("Breakdowns · valid setups only")
    tabs = st.tabs(["Grade", "Timeframe", "Type", "Pool", "Stacked", "Session", "BE mgmt", "V-shape"])
    specs = [("Grade", "Grade", grades_desc(S)), ("Timeframe", "RejTF", list(S["tf_credit"])),
             ("Type", "RejType", list(S["type_bonus"])), ("Pool", POOL_COLS, list(POOL_COLS.values())),
             ("Pools", "Pools", [1, 2, 3, 4]), ("Session", "Session", S["sessions"]),
             ("Moved to BE", "MovedBE", YESNO), ("V-shape", "VShape", YESNO)]
    for tab, (lab, key, labels) in zip(tabs, specs):
        with tab:
            breakdown_table(core.breakdown(d, key, labels), lab)
    st.caption("Small samples are noisy. Treat these splits as meaningful only after a few dozen trades per bucket.")


# ------------------------------------------------------------------ monthly / history
def monthly_page():
    d, S, _ = computed("live")
    t = d[d["ResultR"].notna()]
    if t.empty:
        st.info("No completed trades yet.")
        return
    first = t["Date"].min().replace(day=1)
    last = max(t["Date"].max(), pd.Timestamp.today()).replace(day=1)
    n = (last.year - first.year) * 12 + last.month - first.month + 1
    m = core.monthly(d, first, months=n)
    m = m[(m["Month"] == "ALL TIME") | (m["Trades"] > 0)]
    left, right = st.columns([8, 4], gap="medium")
    with left:
        ui.section("Monthly stats · live trades only")
        rows = []
        for _, r in m.iterrows():
            rows.append(([ui.esc(r["Month"]), f'{int(r["Trades"])}', f'{int(r["Wins"])}', f'{int(r["Losses"])}',
                          f'{int(r["Break-evens"])}', ui.pct(r["Win rate (excl. BE)"]), ui.signed(r["Total R"]),
                          ui.signed(r["Avg R per trade"]), ui.num(r["Profit factor"]),
                          ui.num(r["Avg score"], "{:.1f}"), f'{int(r["Invalid trades"])}',
                          ui.signed(r["Cumulative R"])], "tot" if r["Month"] == "ALL TIME" else ""))
        ui.table(["Month", "Trades", "W", "L", "BE", "Win rate", "Total R", "Avg R", "PF", "Score", "Invalid", "Cum R"], rows)
        st.caption("Win rate leaves break-evens out. Backtests are never included.")
    with right:
        ui.section("Total R by month")
        mm = m[m["Month"] != "ALL TIME"]
        ui.bar_chart(mm, "Month", "Total R", height=260)


def history_page():
    d, S, _ = computed("live")
    h = core.history(d)
    if h.empty:
        st.info("No completed trades yet.")
        return
    left, right = st.columns([7, 5], gap="medium")
    with left:
        ui.section("Trade history · live trades only")
        rows = [[f'{int(r["#"])}', r["Date"].strftime("%Y-%m-%d") if pd.notna(r["Date"]) else "",
                 ui.esc(r["Session"]), ui.direction(r["Direction"]), ui.grade_pill(r["Grade"]),
                 ui.outcome_pill(r["Outcome"]), ui.signed(r["ResultR"]), ui.signed(r["Cumulative R"]),
                 ui.pct(r["Running win rate (excl. BE)"]), ui.signed(r["Running avg R"]),
                 ui.signed(r["Drawdown from peak (R)"], good_pos=True)] for _, r in h.iterrows()]
        ui.table(["#", "Date", "Session", "Dir", "Grade", "Result", "R", "Cum R", "Win %", "Avg R", "DD"], rows,
                 scroll=True, left=("Date", "Session", "Dir"))
    with right:
        ui.section("Cumulative R")
        ui.line_chart(h, "#", "Cumulative R", height=190)
        ui.section("Drawdown from peak (R)")
        ui.area_chart(h, "#", "Drawdown from peak (R)", height=170)


# ------------------------------------------------------------------ logs
def shot_links(files):
    fs = [f for f in str(files).split(";") if f]
    if not fs:
        return '<span class="mut">–</span>'
    return "".join(f'<a class="shot" href="{SHOT_URL}{ui.esc(f)}" target="_blank" rel="noopener">📷{i + 1 if len(fs) > 1 else ""}</a>'
                   for i, f in enumerate(fs))


def log_view(d, raw):
    rows = []
    for i, r in d.iterrows():
        notes = str(raw.loc[i, "Notes"] or "")
        rows.append([f'{int(r["#"])}', r["Date"].strftime("%b %d") if pd.notna(r["Date"]) else "",
                     ui.esc(r["Instrument"]), ui.direction(r["Direction"]), ui.esc(r["Session"]),
                     ui.esc(r["RejTF"]), "✓" if str(r["VShape"]) == "Yes" else '<span class="mut">–</span>',
                     f'{int(r["Pools"])}', ui.num(r["Score"], "{:.0f}"), ui.grade_pill(r["Grade"]),
                     ui.outcome_pill(r["Outcome"]), ui.signed(r["ResultR"]), shot_links(raw.loc[i, "Screenshot"]),
                     f'<span title="{ui.esc(notes)}">{ui.esc(notes[:70])}{"…" if len(notes) > 70 else ""}</span>'])
    ui.table(["#", "Date", "Inst", "Dir", "Session", "TF", "V", "Pools", "Score", "Grade", "Result", "R", "Chart", "Notes"],
             rows, scroll=True, left=("Date", "Inst", "Dir", "Session", "TF", "Notes"))


def add_form(kind, S, raw):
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
        rel = c3.selectbox("Relative equal H/L at target?", YESNO, index=1)
        unt = c4.selectbox("Untapped FVG at target?", YESNO, index=1)
        c1, c2, c3, c4 = st.columns(4)
        unt_tf = c1.selectbox("Untapped FVG timeframe", [""] + list(S["tf_credit"]))
        rr = c2.number_input("Intended RR", min_value=0.0, value=2.0, step=0.1)
        be = c3.selectbox("Moved to BE?", YESNO, index=1)
        betime = c4.text_input("BE time (ET, HH:MM)")
        res = st.number_input("Final result (R)", value=0.0, step=0.25)
        notes = st.text_area("Notes", height=70)
        shots = st.file_uploader("Screenshots", type=["png", "jpg", "jpeg"], accept_multiple_files=True)
        if st.form_submit_button("Add trade", type="primary"):
            names = [storage.save_screenshot(kind, f.name, f.getvalue()) for f in shots]
            new = pd.DataFrame([{
                "Date": date, "Session": session, "Instrument": inst, "Direction": direction,
                "RejTF": tf, "RejType": rtype, "LRLR": lrlr, "DataHL": data_hl, "EqualHL": eq,
                "RelEqHL": rel, "UntappedFVG": unt, "UntappedTF": unt_tf if unt == "Yes" else "",
                "VShape": vshape, "IntendedRR": rr, "MovedBE": be, "BETime": betime, "ResultR": res,
                "Screenshot": ";".join(names), "Notes": notes}])
            st.success("Trade added. " + storage.save_log(kind, pd.concat([raw, new], ignore_index=True)))
            st.rerun()


def log_editor(kind, d, S, raw):
    show_df = d[["#"] + INPUT_COLS + CALC_COLS].copy()
    show_df["Date"] = show_df["Date"].dt.date
    for c in ("Session", "Instrument", "Direction", "RejTF", "RejType", "LRLR", "DataHL", "EqualHL",
              "RelEqHL", "UntappedFVG", "UntappedTF", "VShape", "MovedBE"):
        show_df[c] = show_df[c].replace("", None)
    sel = lambda opts, lab: st.column_config.SelectboxColumn(lab, options=opts)
    cfg = {
        "#": st.column_config.NumberColumn("#", disabled=True, width="small"),
        "Date": st.column_config.DateColumn("Date"),
        "Session": sel(S["sessions"], "Session"), "Instrument": sel(S["instruments"], "Instrument"),
        "Direction": sel(["Long", "Short"], "Direction"),
        "RejTF": sel(list(S["tf_credit"]), "Rejection TF"), "RejType": sel(list(S["type_bonus"]), "Rejection type"),
        "LRLR": sel(YESNO, "LRLR?"), "DataHL": sel(YESNO, "Data H/L?"), "EqualHL": sel(YESNO, "Equal H/L?"),
        "RelEqHL": sel(YESNO, "Rel. equal H/L?"), "UntappedFVG": sel(YESNO, "Untapped FVG?"),
        "UntappedTF": sel(list(S["tf_credit"]), "Untapped FVG TF"), "VShape": sel(YESNO, "V-shape?"),
        "IntendedRR": st.column_config.NumberColumn("Intended RR", format="%.2f"),
        "MovedBE": sel(YESNO, "Moved to BE?"), "BETime": st.column_config.TextColumn("BE time (ET)"),
        "ResultR": st.column_config.NumberColumn("Final result (R)", format="%.2f"),
        "Screenshot": st.column_config.TextColumn("Screenshot files", disabled=True),
        "Notes": st.column_config.TextColumn("Notes", width="large"),
        "Valid": st.column_config.TextColumn("Valid?", disabled=True),
        "Pools": st.column_config.NumberColumn("Pools", disabled=True),
        "Score": st.column_config.NumberColumn("Score", format="%.1f", disabled=True),
        "Grade": st.column_config.TextColumn("Grade", disabled=True),
        "Outcome": st.column_config.TextColumn("Outcome", disabled=True),
    }
    edited = st.data_editor(show_df, column_config=cfg, num_rows="dynamic", hide_index=True,
                            use_container_width=True, key=f"editor_{kind}", height=380)
    if st.button("💾 Save changes", type="primary", key=f"save_{kind}"):
        out = edited[INPUT_COLS].copy()
        out["Screenshot"] = out["Screenshot"].fillna("")
        st.success(storage.save_log(kind, out))
        st.rerun()

    ui.section("Attach screenshots to a trade")
    if d.empty:
        return
    c1, c2 = st.columns([1, 4])
    n = c1.selectbox("Trade #", d["#"].tolist(), key=f"shot_pick_{kind}")
    files = [f for f in str(raw.iloc[n - 1]["Screenshot"]).split(";") if f]
    c2.markdown("Current: " + shot_links(";".join(files)), unsafe_allow_html=True)
    ups = st.file_uploader("Add screenshot(s)", type=["png", "jpg", "jpeg"],
                           accept_multiple_files=True, key=f"up_{kind}_{n}")
    if ups and st.button("Attach", key=f"attach_{kind}"):
        names = [storage.save_screenshot(kind, f.name, f.getvalue()) for f in ups]
        raw.loc[n - 1, "Screenshot"] = ";".join(files + names)
        st.success(storage.save_log(kind, raw))
        st.rerun()


def log_page(kind):
    d, S, raw = computed(kind)
    c1, c2, c3 = st.columns([3, 2, 2])
    with c1:
        ui.section("Trade log · live" if kind == "live" else "Backtest log")
    edit = c3.toggle("✏️ Edit mode", key=f"edit_{kind}", help="Edit cells, add or delete rows, attach screenshots.")
    if edit:
        log_editor(kind, d, S, raw)
        st.caption("Grey/auto columns refresh after saving. Turn off Edit mode for the colored view.")
    else:
        if d.empty:
            st.info("No trades yet. Add your first one below.")
        else:
            log_view(d, raw)
            st.caption("Tap 📷 to open the chart in a new tab.")
    with st.expander("➕ Add a trade"):
        add_form(kind, S, raw)


# ------------------------------------------------------------------ settings
def settings_page():
    S = storage.load_settings()
    ui.section("Grading key & settings · changing a value re-scores every trade")
    c = st.columns(4)
    S["weights"]["rejection"] = c[0].number_input("Rejection area pts", value=float(S["weights"]["rejection"]))
    S["weights"]["liquidity"] = c[1].number_input("Liquidity target pts", value=float(S["weights"]["liquidity"]))
    S["weights"]["vshape"] = c[2].number_input("V-shape pts", value=float(S["weights"]["vshape"]))
    total = sum(S["weights"].values())
    c[3].metric("Total (should be 100)", f"{total:g}")
    if abs(total - 100) > 1e-9:
        st.warning("Weights don't add up to 100, so scores won't top out at 100.")

    def kv_editor(title, key, k_label, v_label, fixed=True):
        ui.section(title)
        df = pd.DataFrame({k_label: list(S[key]), v_label: list(S[key].values())})
        ed = st.data_editor(df, hide_index=True, use_container_width=True, key=f"set_{key}",
                            num_rows="fixed" if fixed else "dynamic", disabled=[k_label] if fixed else False)
        S[key] = {str(k): float(v) for k, v in zip(ed[k_label], ed[v_label]) if pd.notna(k) and str(k) != ""}

    a, b = st.columns(2, gap="medium")
    with a:
        kv_editor("Rejection FVG timeframe credit (× weight)", "tf_credit", "Timeframe", "Credit", fixed=False)
        kv_editor("Pool credit (× weight)", "pool_credit", "Pool", "Credit")
    with b:
        kv_editor("Rejection type bonus", "type_bonus", "Type", "Bonus", fixed=False)
        ui.section("Other")
        S["stack_bonus"] = st.number_input("Bonus per extra stacked pool", value=float(S["stack_bonus"]), step=0.05)
        S["be_band"] = st.number_input("Break-even band (± R)", value=float(S["be_band"]), step=0.05)

    ui.section("Grades (keep ascending by minimum score)")
    g = pd.DataFrame(S["grades"], columns=["Minimum score", "Grade"])
    g = st.data_editor(g, hide_index=True, num_rows="dynamic", use_container_width=True, key="set_grades")
    S["grades"] = [[float(x), str(y)] for x, y in zip(g["Minimum score"], g["Grade"]) if pd.notna(x) and pd.notna(y)]

    a, b = st.columns(2, gap="medium")
    S["sessions"] = [x.strip() for x in a.text_area("Sessions (one per line)", "\n".join(S["sessions"]), height=110).splitlines() if x.strip()]
    S["instruments"] = [x.strip() for x in b.text_area("Instruments (one per line)", "\n".join(S["instruments"]), height=110).splitlines() if x.strip()]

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


# ------------------------------------------------------------------ router (top navigation)
hc1, hc2, hc3 = st.columns([1.3, 7, 1.7], vertical_alignment="center")
hc1.markdown('<div class="brand">📈 IFVG <span>Journal</span></div>', unsafe_allow_html=True)
with hc2:
    if "page" not in st.session_state:
        st.session_state["page"] = PAGES[0]
    if hasattr(st, "pills"):
        _p = st.pills("Navigation", PAGES, selection_mode="single", default=st.session_state["page"],
                      label_visibility="collapsed", key="nav_pills")
        if _p:  # clicking the active pill deselects it; keep the current page in that case
            st.session_state["page"] = _p
    else:
        st.session_state["page"] = st.radio("Navigation", PAGES, horizontal=True, label_visibility="collapsed",
                                            index=PAGES.index(st.session_state["page"]))
    page = st.session_state["page"]
hc3.markdown(f'<div class="sync">Sync: {"✅ GitHub" if storage.github_enabled() else "⚠️ local only"}</div>',
             unsafe_allow_html=True)

{"Dashboard": lambda: dashboard("live"), "Trade Log": lambda: log_page("live"),
 "Monthly": monthly_page, "History": history_page,
 "Backtest": lambda: dashboard("backtest"), "Backtest Log": lambda: log_page("backtest"),
 "Settings": settings_page}[page]()
