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


def computed(kind):
    S = storage.load_settings()
    raw = storage.load_log(kind)
    return core.compute(raw, S), S, raw


def flash(res, prefix=""):
    """Remember a save result so it is still on screen after the page reruns."""
    st.session_state["flash"] = (res.level, prefix + res.msg)


def show_flash():
    f = st.session_state.pop("flash", None)
    if f:
        {"ok": st.success, "warn": st.warning, "error": st.error}[f[0]](f[1])


def grades_desc(S):
    return [g[1] for g in sorted(S["grades"], reverse=True)]


# ------------------------------------------------------------------ dashboard
def breakdown_table(t, label):
    rows = [[ui.esc(r["Group"]), f'{int(r["Trades"])}', f'{int(r["Wins"])}', ui.pct(r["Win rate (excl. BE)"]),
             ui.signed(r["Avg R"]), ui.signed(r["Total R"]), f'{int(r["Break-evens"])}']
            for _, r in t.iterrows()]
    ui.table([label, "Trades", "Wins", "Win rate", "Avg R", "Total R", "BE"], rows)


PERIODS = ["All time", "1 year", "6 months", "3 months", "Month"]
PERIOD_MONTHS = {"1 year": 12, "6 months": 6, "3 months": 3}


def period_picker(kind, d):
    """Choose the stretch of trades to look at. Returns (label, trades in that stretch, first month, number of months)."""
    key = f"period_{kind}"
    if hasattr(st, "segmented_control"):
        per = st.segmented_control("Period", PERIODS, default="All time", key=key, label_visibility="collapsed")
    else:
        per = st.radio("Period", PERIODS, horizontal=True, key=key, label_visibility="collapsed")
    per = per or "All time"
    t = d[d["Date"].notna()]
    first = t["Date"].min().replace(day=1)
    last_trade = t["Date"].max().replace(day=1)
    today = pd.Timestamp.today().normalize().replace(day=1)
    if per == "All time":
        n = (max(last_trade, today).year - first.year) * 12 + max(last_trade, today).month - first.month + 1
        return "All time", d, first, n
    if per == "Month":
        months = []
        m = last_trade
        while m >= first:
            months.append(m)
            m = m - pd.DateOffset(months=1)
        pick = st.selectbox("Month", months, format_func=lambda x: x.strftime("%B %Y"), key=f"month_{kind}",
                            label_visibility="collapsed")
        end = pick + pd.DateOffset(months=1)
        return pick.strftime("%B %Y"), d[(d["Date"] >= pick) & (d["Date"] < end)], pick, 1
    n = PERIOD_MONTHS[per]
    anchor = max(last_trade, today)
    start = anchor - pd.DateOffset(months=n - 1)
    end = anchor + pd.DateOffset(months=1)
    label = f"Last {n} months" if n < 12 else "Last 12 months"
    return f"{label} · {start.strftime('%b %Y')} – {anchor.strftime('%b %Y')}", d[(d["Date"] >= start) & (d["Date"] < end)], start, n


def dashboard(kind):
    d, S, raw = computed(kind)
    if d["ResultR"].notna().sum() == 0:
        st.info("No completed trades yet. Add one on the log page.")
        return
    title, sub, first, n = period_picker(kind, d)
    done = int(sub["ResultR"].notna().sum())
    tot = sub["ResultR"].sum()
    st.markdown(f'<div class="mhead" style="border-top:0;margin-top:.4rem;padding-top:0">{ui.esc(title)} '
                f'<span>{done} trade{"s" if done != 1 else ""}' + ("" if not done else f" · {tot:+.2f}R") + '</span></div>',
                unsafe_allow_html=True)
    dashboard_body(sub, S, local_x=(title != "All time"))
    if done == 0:
        return
    if n > 1:      # month-by-month split of the chosen stretch
        m = core.monthly(sub, first, months=n)
        m = m[(m["Month"] == "ALL TIME") | (m["Trades"] > 0)].copy()
        m["Month"] = m["Month"].replace({"ALL TIME": "PERIOD TOTAL"})
        left, right = st.columns([8, 4], gap="medium")
        with left:
            ui.section("Month by month")
            rows = []
            for _, r in m.iterrows():
                rows.append(([ui.esc(r["Month"]), f'{int(r["Trades"])}', f'{int(r["Wins"])}', f'{int(r["Losses"])}',
                              f'{int(r["Break-evens"])}', ui.pct(r["Win rate (excl. BE)"]),
                              ui.num(r["BE rate"] * 100, "{:.0f}%") if pd.notna(r["BE rate"]) else ui.num(None),
                              ui.signed(r["Total R"]), ui.signed(r["Avg R per trade"]), ui.num(r["Profit factor"]),
                              ui.num(r["Avg score"], "{:.1f}")], "tot" if r["Month"] == "PERIOD TOTAL" else ""))
            ui.table(["Month", "Trades", "W", "L", "BE", "Win rate", "BE rate", "Total R", "Avg R", "PF", "Score"], rows)
        with right:
            ui.section("Total R by month")
            ui.bar_chart(m[m["Month"] != "PERIOD TOTAL"], "Month", "Total R", height=260)
    if kind == "live":
        ui.section(f"Trades · {title}")
        log_view(sub, raw, selected=None, chart_link="log")


def dashboard_body(d, S, local_x=False):
    """The dashboard for any set of trades (all trades, or one month). local_x: number the chart by trade-of-the-month."""
    if d["ResultR"].notna().sum() == 0:
        st.info("No completed trades here yet. Add one on the log page.")
        return
    o = core.overall(d, S).set_index("Metric")
    A = lambda m: o.loc[m, "All trades"]
    pf = A("Profit factor")
    ui.kpis([
        ("Win rate", ui.pct(A("Win rate")), f'{int(A("Wins"))}W · {int(A("Losses"))}L (BE excluded)'),
        ("Break-even rate", f'<span class="neu">{A("Break-even rate"):.0%}</span>', f'{int(A("Break-evens"))} of {int(A("Total trades"))} trades'),
        ("Total R", ui.signed(A("Total R")), f'{int(A("Total trades"))} trades'),
        ("Expectancy", ui.signed(A("Expectancy (avg R per trade)")), "avg R per trade"),
        ("Profit factor", ui.ratio(pf), "gross won / lost"),
        ("Avg score", ui.num(A("Average trade score"), "{:.1f}"), "out of 100"),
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
        }
        rows = []
        for m, r in o.iterrows():
            f = fmt.get(m, ui.num)
            cells = [f'<span title="{ui.esc(r["Note"])}">{ui.esc(m)}</span>']
            cells.append(ui.num(None) if pd.isna(r["All trades"]) else f(r["All trades"]))
            rows.append((cells, "tot" if m in ("Win rate", "Break-even rate") else ""))
        ui.table(["Metric", "All trades"], rows)
    with right:
        h = core.history(d).reset_index(drop=True)
        h["n"] = np.arange(1, len(h) + 1)
        ui.section("Win rate & break-even rate · running")
        if local_x:
            ui.rate_chart(h, height=250, xcol="n", xtitle="Trade of the month (hover for trade #)")
        else:
            ui.rate_chart(h, height=250)
        ui.section("Total R by grade")
        g = core.breakdown(d, "Grade", grades_desc(S))
        ui.bar_chart(g, "Group", "Total R", height=120)

    ui.section("Breakdowns")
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
                 ui.pct(r["Running win rate (excl. BE)"]),
                 ui.num(r["Running BE rate"] * 100, "{:.0f}%"), ui.signed(r["Running avg R"]),
                 ui.signed(r["Drawdown from peak (R)"], good_pos=True)] for _, r in h.iterrows()]
        ui.table(["#", "Date", "Session", "Dir", "Grade", "Result", "R", "Cum R", "Win %", "BE %", "Avg R", "DD"], rows,
                 scroll=True, left=("Date", "Session", "Dir"))
    with right:
        ui.section("Win rate & break-even rate · running")
        ui.rate_chart(h, height=320)
        ui.section("Drawdown from peak (R)")
        ui.area_chart(h, "#", "Drawdown from peak (R)", height=150)


# ------------------------------------------------------------------ logs
def shot_files(cell):
    return [f for f in str(cell).split(";") if f]


def shot_badge(cell, n, link="here"):
    k = len(shot_files(cell))
    if k == 0:
        return '<span class="mut">–</span>'
    if link == "log":   # from another page: jump to the Trade Log with this trade selected
        return (f'<a class="pick" href="trade-log?trade={n}" target="_self" title="Open chart in Trade Log">'
                f'📷{k if k > 1 else ""}</a>')
    return (f'<a class="pick" href="?trade={n}" target="_self" title="Show chart for trade #{n}">'
            f'📷{k if k > 1 else ""}</a>')


@st.dialog("Trade chart", width="large")
def chart_dialog(files, title):
    st.caption(title)
    for f in files:
        st.image((storage.SHOTS / f).read_bytes(), use_container_width=True)


def trade_label(d, n):
    r = d[d["#"] == n].iloc[0]
    dt_ = r["Date"].strftime("%b %d") if pd.notna(r["Date"]) else ""
    res = "" if pd.isna(r["ResultR"]) else f' · {r["ResultR"]:+.2f}R'
    return f"#{n} · {dt_} · {r['Direction']}{res}"


def current_selection(kind, d, raw):
    """Trades that have charts, and which one is selected (dropdown > ?trade= link > most recent)."""
    have = [int(r["#"]) for i, r in d.iterrows() if shot_files(raw.loc[i, "Screenshot"])]
    sel = st.session_state.get(f"viewer_{kind}")
    if sel not in have:
        try:
            sel = int(st.query_params.get("trade"))
        except (TypeError, ValueError):
            sel = None
    if sel not in have:
        sel = have[-1] if have else None
    return have, sel


def chart_viewer(kind, d, raw, have, sel):
    ui.section("Chart")
    if not have:
        st.info("No charts attached yet. Turn on Edit mode to attach one.")
        return
    n = st.selectbox("Trade", have, index=have.index(sel), format_func=lambda x: trade_label(d, x),
                     key=f"viewer_{kind}", label_visibility="collapsed")
    shown = []
    for f in shot_files(raw.iloc[n - 1]["Screenshot"]):
        p = storage.SHOTS / f
        if p.exists():
            st.image(p.read_bytes(), use_container_width=True)
            shown.append(f)
        else:
            st.warning(f"{f} is missing from static/screenshots/.")
    if shown and st.button("🔍 Enlarge", key=f"enlarge_{kind}"):
        chart_dialog(shown, trade_label(d, n))


AI_PROMPT = """You are a disciplined ICT/IFVG futures trading coach reviewing one journal entry.
The trader's entry model is always a 1m (or 30s) IFVG. Their grading rules: rejection area (FVG timeframe), liquidity
target (data high/low > equal highs/lows > relative equal > untapped FVG, plus stacking), and V-shape entry (most important).
Every trade is graded; LRLR and break-even handling are logged but never disqualify a trade.

Trade data:
{facts}

Rule-based review already shown to the trader:
{rules}

Look at the attached chart(s). Reply in plain text with exactly three short sections:
WHAT YOU DID RIGHT, WHAT NEEDS WORK, POINTERS. Use at most 4 bullets each, focused on what is visible in the chart
(entry location relative to the FVG/IFVG, V-shape quality, where stops/targets sit versus liquidity, management).
If something cannot be judged from the chart, say so instead of guessing. This is journaling feedback, not financial advice."""


def ai_review(d, raw, n, card, files):
    import base64, requests
    cfg = st.secrets.get("anthropic")
    key = cfg.get("api_key") if cfg else None
    r = raw.iloc[n - 1]
    facts = "; ".join(f"{c}={r[c]}" for c in INPUT_COLS if c not in ("Screenshot",) and str(r[c]) not in ("", "nan"))
    rules = "\n".join(["Right: " + " | ".join(card["right"]), "Wrong: " + " | ".join(card["wrong"]),
                       "Pointers: " + " | ".join(card["tips"])])
    content = []
    for f in files[:3]:
        ext = f.rsplit(".", 1)[-1].lower()
        content.append({"type": "image", "source": {"type": "base64",
                        "media_type": "image/jpeg" if ext in ("jpg", "jpeg") else "image/png",
                        "data": base64.b64encode((storage.SHOTS / f).read_bytes()).decode()}})
    content.append({"type": "text", "text": AI_PROMPT.format(facts=facts, rules=rules)})
    resp = requests.post("https://api.anthropic.com/v1/messages", timeout=120,
                         headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                         json={"model": cfg.get("model", "claude-sonnet-5-5"), "max_tokens": 900,
                               "messages": [{"role": "user", "content": content}]})
    resp.raise_for_status()
    return "".join(b.get("text", "") for b in resp.json()["content"])


def review_panel(kind, d, raw, S, sel):
    ui.section(f"Trade review · #{sel}")
    card = core.coach(d, sel, S)
    ui.notes_box(raw.iloc[sel - 1]["Notes"])
    ui.review(card)
    files = shot_files(raw.iloc[sel - 1]["Screenshot"])
    cfg = st.secrets.get("anthropic")
    if not (cfg and cfg.get("api_key")):
        st.caption("Optional: add an Anthropic API key to Secrets to get an AI review of the chart itself.")
        return
    key = f"ai_{kind}_{sel}"
    if st.button("🤖 AI chart review", key=f"btn_{key}", disabled=not files):
        with st.spinner("Reviewing the chart..."):
            try:
                st.session_state[key] = ai_review(d, raw, sel, card, files)
            except Exception as e:
                st.session_state[key] = f"AI review failed: {e}"
    if st.session_state.get(key):
        st.markdown(st.session_state[key])


def log_view(d, raw, selected=None, chart_link="here"):
    rows = []
    for i, r in d.iterrows():
        notes = str(raw.loc[i, "Notes"] or "")
        rows.append(([f'{int(r["#"])}', r["Date"].strftime("%b %d") if pd.notna(r["Date"]) else "",
                     ui.esc(r["Instrument"]), ui.direction(r["Direction"]), ui.esc(r["Session"]),
                     ui.esc(r["RejTF"]), "✓" if str(r["VShape"]) == "Yes" else '<span class="mut">–</span>',
                     f'{int(r["Pools"])}', ui.num(r["Score"], "{:.0f}"), ui.grade_pill(r["Grade"]),
                     ui.outcome_pill(r["Outcome"]), ui.signed(r["ResultR"]), shot_badge(raw.loc[i, "Screenshot"], int(r["#"]), chart_link),
                     f'<div class="note">{ui.note_html(notes)}</div>'], "sel" if selected == int(r["#"]) else ""))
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
            names, shot_err = storage.save_screenshots(kind, [(f.name, f.getvalue()) for f in shots])
            new = pd.DataFrame([{
                "Date": date, "Session": session, "Instrument": inst, "Direction": direction,
                "RejTF": tf, "RejType": rtype, "LRLR": lrlr, "DataHL": data_hl, "EqualHL": eq,
                "RelEqHL": rel, "UntappedFVG": unt, "UntappedTF": unt_tf if unt == "Yes" else "",
                "VShape": vshape, "IntendedRR": rr, "MovedBE": be, "BETime": betime, "ResultR": res,
                "Screenshot": ";".join(names), "Notes": notes}])
            res = storage.save_log(kind, pd.concat([raw, new], ignore_index=True))
            if shot_err and res.level == "ok":
                res = storage.Result("error", f"Trade saved but a screenshot failed to back up to GitHub ({shot_err}).")
            flash(res, "Trade added. " if res.level == "ok" else "")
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
        "Pools": st.column_config.NumberColumn("Pools", disabled=True),
        "Score": st.column_config.NumberColumn("Score", format="%.1f", disabled=True),
        "Grade": st.column_config.TextColumn("Grade", disabled=True),
        "Outcome": st.column_config.TextColumn("Outcome", disabled=True),
    }
    edited = st.data_editor(show_df, column_config=cfg, num_rows="dynamic", hide_index=True,
                            use_container_width=True, key=f"editor_{kind}", height=380)
    same = edited[INPUT_COLS].fillna("").astype(str).equals(show_df[INPUT_COLS].fillna("").astype(str))
    if not same:
        st.warning("⚠️ You have unsaved changes. They are lost if the page reloads. Click **Save changes**.")
    if st.button("💾 Save changes", type="primary", key=f"save_{kind}"):
        out = edited[INPUT_COLS].copy()
        out["Screenshot"] = out["Screenshot"].fillna("")
        flash(storage.save_log(kind, out))
        st.rerun()

    ui.section("Attach screenshots to a trade")
    if d.empty:
        return
    c1, c2 = st.columns([1, 4])
    n = c1.selectbox("Trade #", d["#"].tolist(), key=f"shot_pick_{kind}")
    files = [f for f in str(raw.iloc[n - 1]["Screenshot"]).split(";") if f]
    c2.caption("Current: " + (", ".join(files) if files else "none"))
    ups = st.file_uploader("Add screenshot(s)", type=["png", "jpg", "jpeg"],
                           accept_multiple_files=True, key=f"up_{kind}_{n}")
    if ups and st.button("Attach", key=f"attach_{kind}"):
        names, shot_err = storage.save_screenshots(kind, [(f.name, f.getvalue()) for f in ups])
        raw.loc[n - 1, "Screenshot"] = ";".join(files + names)
        res = storage.save_log(kind, raw)
        if shot_err and res.level == "ok":
            res = storage.Result("error", f"Saved, but a screenshot failed to back up to GitHub ({shot_err}).")
        flash(res)
        st.rerun()


def log_page(kind):
    d, S, raw = computed(kind)
    c1, c2, c3 = st.columns([3, 2, 2])
    with c1:
        ui.section("Trade log · live" if kind == "live" else "Backtest log")
    c2.download_button("⬇️ Download backup", data=storage.make_backup_zip(), mime="application/zip",
                       file_name=f"ifvg_backup_{dt.date.today():%Y-%m-%d}.zip", key=f"bk_{kind}",
                       help="A zip of all your trades, backtests, settings and screenshots.")
    edit = c3.toggle("✏️ Edit mode", key=f"edit_{kind}", help="Edit cells, add or delete rows, attach screenshots.")
    if edit:
        log_editor(kind, d, S, raw)
        st.caption("Grey/auto columns refresh after saving. Turn off Edit mode for the colored view.")
    else:
        if d.empty:
            st.info("No trades yet. Add your first one below.")
        else:
            have, sel = current_selection(kind, d, raw)
            left, right = st.columns([7, 5], gap="medium")
            with left:
                log_view(d, raw, sel)
                st.caption("Tap a 📷 to load that trade's chart. The review below the chart updates with it.")
            with right:
                chart_viewer(kind, d, raw, have, sel)
                if sel:
                    review_panel(kind, d, raw, S, sel)
    with st.expander("➕ Add a trade"):
        add_form(kind, S, raw)


# ------------------------------------------------------------------ settings
def cloud_save_panel():
    ui.section("Cloud save & backup")
    if storage.github_enabled():
        c = storage._gh()
        st.markdown(f"✅ **Cloud save is ON** · repo `{c['repo']}` · branch `{storage._branch(c)}`"
                    + (" · ⚠️ **unsynced changes**" if storage.unsynced() else ""))
    elif storage.config_problem():
        st.error("Cloud save is OFF because of a mistake in Secrets: " + storage.config_problem())
    else:
        st.markdown("⚠️ **Cloud save is OFF.** Anything you enter is lost when the app restarts. "
                    "Add a `[github]` section to this app's Secrets (see the steps below), then reboot.")
    b1, b2, b3 = st.columns(3)
    if b1.button("🔍 Test connection", use_container_width=True):
        for ok, text in storage.check_connection():
            (st.success if ok else st.error)(text)
    if b2.button("☁️ Push everything to GitHub", use_container_width=True, disabled=not storage.github_enabled()):
        res = storage.push_all()
        (st.success if res.level == "ok" else st.error)(res.msg)
    b3.download_button("⬇️ Download backup", data=storage.make_backup_zip(), mime="application/zip",
                       file_name=f"ifvg_backup_{dt.date.today():%Y-%m-%d}.zip", use_container_width=True)
    with st.expander("Restore from a backup zip"):
        up = st.file_uploader("Backup zip", type=["zip"], key="restore_zip")
        if up and st.button("Restore this backup", type="primary"):
            flash(storage.restore_backup(up.getvalue()))
            st.rerun()
    with st.expander("How to turn on cloud save"):
        st.markdown(
            "1. GitHub → Settings → Developer settings → Fine-grained token. Limit it to this repo, **Contents: Read and write**.\n"
            "2. Streamlit Cloud → your app → Settings → Secrets, paste:\n"
            "```\n[github]\ntoken  = \"github_pat_...\"\nrepo   = \"your-user/your-repo\"\n"
            "branch = \"journal-data\"\nfolder = \"data\"\n```\n"
            "3. Reboot the app, come back here and press **Test connection**.\n\n"
            "Using a separate branch (`journal-data`) means saving never redeploys the app. "
            "It's created automatically the first time you save.")


def settings_page():
    S = storage.load_settings()
    cloud_save_panel()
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

    with st.expander("How trades are graded"):
        st.markdown(
            "- **Every trade is graded.** LRLR and break-even handling are logged for your own review but never make a trade invalid.\n"
            "- Score = weight × credit for rejection timeframe (+ type bonus, capped at 100%) + weight × best pool credit "
            "(+ stacking bonus, capped) + V-shape weight if *Yes*.\n"
            "- Untapped FVG timeframe is logged but doesn't change the score.\n"
            "- Break-even = final result within ± the band.")
    if st.button("💾 Save settings", type="primary"):
        flash(storage.save_settings(S))
        st.rerun()


# ------------------------------------------------------------------ router (native top navigation)
pages = [
    st.Page(lambda: dashboard("live"), title="Dashboard", icon="📊", url_path="dashboard", default=True),
    st.Page(lambda: log_page("live"), title="Trade Log", icon="📒", url_path="trade-log"),
    st.Page(history_page, title="History", icon="📈", url_path="history"),
    st.Page(lambda: dashboard("backtest"), title="Backtest", icon="🧪", url_path="backtest"),
    st.Page(lambda: log_page("backtest"), title="Backtest Log", icon="📓", url_path="backtest-log"),
    st.Page(settings_page, title="Settings", icon="⚙️", url_path="settings"),
]
nav = st.navigation(pages, position="top")
pull_problem = storage.sync_down()          # load the latest saved data from GitHub (at most once a minute)
show_flash()
if pull_problem:
    st.error(pull_problem.msg)
elif storage.config_problem():
    st.error("⚠️ **Cloud save is OFF because of a mistake in Secrets.** " + storage.config_problem() +
             " Fix it in Streamlit Cloud → your app → Settings → Secrets.")
elif not storage.github_enabled():
    st.warning("⚠️ **Cloud save is OFF.** Trades you enter now will be lost when this app restarts. "
               "Open **Settings → Cloud save & backup** to turn it on, or download a backup after each session.")
elif storage.unsynced():
    st.error("⚠️ Some changes haven't been backed up to GitHub. Open **Settings** and press **Push everything to GitHub**.")
nav.run()
st.caption("Cloud save: " + ("✅ on" if storage.github_enabled() and not storage.unsynced() else "⚠️ not backed up"))
