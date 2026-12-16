"""Look & feel: CSS, HTML tables, KPI cards, charts."""
import html
import numpy as np
import pandas as pd
import altair as alt
import streamlit as st

GREEN, RED, AMBER, BLUE, MUTED = "#22c55e", "#ef4444", "#f59e0b", "#3b82f6", "#8b9bb4"

CSS = """
<style>
#MainMenu, footer, [data-testid="stSidebar"], [data-testid="collapsedControl"],
[data-testid="stSidebarCollapsedControl"] {display:none !important;}
.block-container {padding:5.6rem 1.2rem 1rem 1.2rem; max-width:1500px;}
/* top ribbon (the bar with the page links, running up to Share) */
header[data-testid="stHeader"], [data-testid="stHeader"] {height:4.4rem !important; min-height:4.4rem !important;
  background:#0f172a !important; border-bottom:1px solid #1f2a44;}
[data-testid="stHeader"] a, [data-testid="stHeader"] button, [data-testid="stTopNavLink"],
[data-testid="stHeader"] [data-testid="stNavigation"] * {font-size:1.12rem !important; font-weight:600;}
[data-testid="stHeader"] a, [data-testid="stTopNavLink"] {padding-top:.7rem !important; padding-bottom:.7rem !important;
  padding-left:1rem !important; padding-right:1rem !important;}
[data-testid="stHeader"] svg {width:1.25rem; height:1.25rem;}
h1,h2,h3 {letter-spacing:.2px;}
.brand {font-weight:700; font-size:1.15rem; color:#e2e8f0; white-space:nowrap; padding-top:.35rem;}
.brand span {color:#3b82f6;}
.sync {font-size:.72rem; color:#8b9bb4; text-align:right; padding-top:.55rem; white-space:nowrap;}
.sec {font-size:.72rem; font-weight:700; text-transform:uppercase; letter-spacing:1px; color:#8b9bb4;
  margin:.55rem 0 .3rem 0;}
/* KPI cards */
.kpis {display:grid; grid-template-columns:repeat(6,1fr); gap:.6rem; margin:.5rem 0 .2rem 0;}
.kpi {background:#131c2e; border:1px solid #1f2a44; border-radius:10px; padding:.55rem .8rem;}
.kpi .l {font-size:.68rem; color:#8b9bb4; text-transform:uppercase; letter-spacing:.8px;}
.kpi .v {font-size:1.45rem; font-weight:700; line-height:1.25;}
.kpi .s {font-size:.68rem; color:#8b9bb4;}
/* tables */
.tw {overflow-x:auto; border:1px solid #1f2a44; border-radius:10px; background:#101828;}
.tw.scroll {max-height:calc(100vh - 190px); min-height:430px; overflow-y:auto;}
table.t {width:100%; border-collapse:collapse; font-size:.8rem; white-space:nowrap;}
table.t th {position:sticky; top:0; background:#182238; color:#8b9bb4; font-weight:600; font-size:.68rem;
  text-transform:uppercase; letter-spacing:.6px; padding:.4rem .6rem; text-align:right; border-bottom:1px solid #1f2a44;}
table.t td {padding:.28rem .6rem; text-align:right; border-bottom:1px solid #16203a;}
table.t th:first-child, table.t td:first-child {text-align:left;}
table.t tr:hover td {background:#16203a;}
table.t tr.tot td {font-weight:700; background:#142036;}
table.t td.l, table.t th.l {text-align:left;}
.note {white-space:normal; min-width:300px; max-width:540px; line-height:1.4; color:#cbd5e5; text-align:left; padding:.1rem 0;}
.nbox {background:#101828; border:1px solid #1f2a44; border-radius:10px; padding:.5rem .8rem; margin-bottom:.5rem;
  font-size:.82rem; line-height:1.45; color:#cbd5e5;}
.nbox .nt {font-size:.7rem; font-weight:700; text-transform:uppercase; letter-spacing:.8px; color:#8b9bb4; margin-bottom:.2rem;}
.mhead {font-size:1.25rem; font-weight:700; margin:1.2rem 0 .2rem 0; padding-top:.8rem; border-top:1px solid #1f2a44;}
.mhead span {color:#8b9bb4; font-weight:500; font-size:.95rem;}
.pos {color:#22c55e; font-weight:600;} .neg {color:#ef4444; font-weight:600;} .neu {color:#f59e0b; font-weight:600;}
.mut {color:#8b9bb4;}
.pill {display:inline-block; padding:.05rem .5rem; border-radius:999px; font-size:.72rem; font-weight:700;}
.p-win {background:rgba(34,197,94,.16); color:#22c55e;} .p-loss {background:rgba(239,68,68,.16); color:#ef4444;}
.p-be {background:rgba(245,158,11,.16); color:#f59e0b;} .p-nv {background:rgba(139,155,180,.16); color:#8b9bb4;}
.p-a {background:rgba(34,197,94,.16); color:#22c55e;} .p-b {background:rgba(59,130,246,.18); color:#60a5fa;}
.p-c {background:rgba(245,158,11,.16); color:#f59e0b;} .p-d {background:rgba(239,68,68,.16); color:#ef4444;}
.rv {background:#101828; border:1px solid #1f2a44; border-radius:10px; padding:.6rem .8rem;}
.rv-h {display:flex; align-items:center; gap:.9rem; margin-bottom:.4rem;}
.rv-s {font-size:1.35rem; font-weight:700;}
.bar-row {display:flex; align-items:center; gap:.5rem; margin:.15rem 0; font-size:.74rem;}
.bar-l {width:105px; color:#8b9bb4;} .bar-v {width:62px; text-align:right; color:#8b9bb4;}
.bar {flex:1; height:7px; background:#1f2a44; border-radius:4px; overflow:hidden;} .bar > div {height:100%;}
.rv-b {margin-top:.5rem; padding:.35rem .6rem; border-radius:8px; border-left:3px solid;}
.rv-b ul {margin:.15rem 0 0 1rem; padding:0; font-size:.8rem; line-height:1.35;} .rv-b li {margin:.15rem 0;}
.rv-t {font-size:.72rem; font-weight:700; text-transform:uppercase; letter-spacing:.7px;}
.rv-b.ok {background:rgba(34,197,94,.08); border-color:#22c55e;} .rv-b.ok .rv-t {color:#22c55e;}
.rv-b.bad {background:rgba(239,68,68,.08); border-color:#ef4444;} .rv-b.bad .rv-t {color:#ef4444;}
.rv-b.tip {background:rgba(59,130,246,.09); border-color:#3b82f6;} .rv-b.tip .rv-t {color:#60a5fa;}
table.t tr.sel td {background:#1b2a4a;}
a.mlink {color:#60a5fa; text-decoration:none; font-weight:600;} a.mlink:hover {text-decoration:underline;}
a.pick {text-decoration:none; font-size:1rem;} a.pick:hover {filter:brightness(1.4);}
a.shot {color:#60a5fa; text-decoration:none; font-weight:600; margin-right:.4rem;}
a.shot:hover {text-decoration:underline;}
@media (max-width: 900px) {
  .kpis {grid-template-columns:repeat(3,1fr);}
  .block-container {padding:5.4rem .6rem 1rem .6rem;}
  [data-testid="stHeader"] a, [data-testid="stTopNavLink"] {font-size:1rem !important; padding-left:.6rem !important; padding-right:.6rem !important;}
  .kpi .v {font-size:1.2rem;}
  table.t {font-size:.74rem;}
}
</style>
"""


def inject():
    st.markdown(CSS, unsafe_allow_html=True)


def esc(x):
    return html.escape("" if x is None or (isinstance(x, float) and np.isnan(x)) else str(x))


def signed(v, fmt="{:+.2f}", good_pos=True):
    if v is None or pd.isna(v):
        return '<span class="mut">–</span>'
    cls = "neu" if v == 0 else ("pos" if (v > 0) == good_pos else "neg")
    return f'<span class="{cls}">{fmt.format(v)}</span>'


def num(v, fmt="{:.2f}"):
    return '<span class="mut">–</span>' if v is None or pd.isna(v) else fmt.format(v)


def pct(v, good=0.5):
    if v is None or pd.isna(v):
        return '<span class="mut">–</span>'
    return f'<span class="{"pos" if v >= good else "neg"}">{v:.0%}</span>'


def ratio(v, good=1.0, fmt="{:.2f}"):
    if v is None or pd.isna(v):
        return '<span class="mut">–</span>'
    return f'<span class="{"pos" if v >= good else "neg"}">{fmt.format(v)}</span>'


def outcome_pill(o):
    cls = {"Win": "p-win", "Loss": "p-loss", "BE": "p-be"}.get(o)
    return f'<span class="pill {cls}">{esc(o)}</span>' if cls else '<span class="mut">–</span>'


def grade_pill(g):
    if not g:
        return '<span class="mut">–</span>'
    cls = "p-nv" if g == "N/V" else {"A": "p-a", "B": "p-b", "C": "p-c"}.get(g[0], "p-d")
    return f'<span class="pill {cls}">{esc(g)}</span>'


def direction(d):
    if d == "Long":
        return '<span class="pos">▲ Long</span>'
    if d == "Short":
        return '<span class="neg">▼ Short</span>'
    return '<span class="mut">–</span>'


def table(headers, rows, scroll=False, left=()):
    """headers: list[str]; rows: list[list[html-string]]; left: header names to left-align."""
    th = "".join(f'<th class="{"l" if h in left else ""}">{esc(h)}</th>' for h in headers)
    tr = ""
    for r in rows:
        cls = ""
        if isinstance(r, tuple):
            r, cls = r
        tds = "".join(f'<td class="{"l" if h in left else ""}">{c}</td>' for h, c in zip(headers, r))
        tr += f'<tr class="{cls}">{tds}</tr>'
    st.markdown(f'<div class="tw{" scroll" if scroll else ""}"><table class="t"><thead><tr>{th}</tr></thead>'
                f'<tbody>{tr}</tbody></table></div>', unsafe_allow_html=True)


def section(txt):
    st.markdown(f'<div class="sec">{esc(txt)}</div>', unsafe_allow_html=True)


def kpis(items):
    """items: list of (label, value_html, sub)."""
    cards = "".join(f'<div class="kpi"><div class="l">{esc(l)}</div><div class="v">{v}</div>'
                    f'<div class="s">{esc(s)}</div></div>' for l, v, s in items)
    st.markdown(f'<div class="kpis">{cards}</div>', unsafe_allow_html=True)


# ------------------------------------------------------------------ charts
def line_chart(df, x, y, height=190, color=GREEN):
    df = pd.DataFrame({"x": pd.to_numeric(df[x]), "y": pd.to_numeric(df[y])}); x, y = "x", "y"
    base = alt.Chart(df).encode(x=alt.X(f"{x}:Q", title=None, axis=alt.Axis(tickMinStep=1)),
                                y=alt.Y(f"{y}:Q", title=None))
    zero = alt.Chart(pd.DataFrame({"z": [0]})).mark_rule(color=MUTED, strokeDash=[4, 4]).encode(y="z:Q")
    chart = zero + base.mark_line(color=color, strokeWidth=2.5, point=alt.OverlayMarkDef(color=color, size=40))
    st.altair_chart(chart.properties(height=height), use_container_width=True)


def area_chart(df, x, y, height=190, color=RED):
    df = pd.DataFrame({"x": pd.to_numeric(df[x]), "y": pd.to_numeric(df[y])}); x, y = "x", "y"
    chart = alt.Chart(df).mark_area(color=color, opacity=.45, line={"color": color}).encode(
        x=alt.X(f"{x}:Q", title=None, axis=alt.Axis(tickMinStep=1)), y=alt.Y(f"{y}:Q", title=None))
    st.altair_chart(chart.properties(height=height), use_container_width=True)


def bar_chart(df, x, y, height=190):
    d = pd.DataFrame({"label": df[x].astype(str), "value": pd.to_numeric(df[y], errors="coerce").fillna(0)})
    chart = alt.Chart(d).mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3).encode(
        x=alt.X("label:N", sort=None, title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("value:Q", title=None),
        color=alt.condition(alt.datum.value >= 0, alt.value(GREEN), alt.value(RED)),
        tooltip=["label", "value"])
    st.altair_chart(chart.properties(height=height), use_container_width=True)


def review(card):
    """Render the coach() result."""
    gp = grade_pill(card["grade"])
    score = "n/a" if pd.isna(card["score"]) else f'{card["score"]:.1f}<span class="mut"> / 100</span>'
    head = (f'<div class="rv-h"><div>{gp}</div><div class="rv-s">{score}</div><div>{outcome_pill(card["outcome"])}</div>'
            f'<div>{signed(card["R"])}<span class="mut"> R</span></div></div>')
    bars = ""
    if card["scored"]:
        for name, got, mx in card["parts"]:
            pctw = 0 if not mx else max(0, min(100, got / mx * 100))
            col = GREEN if pctw >= 75 else (AMBER if pctw >= 40 else RED)
            bars += (f'<div class="bar-row"><span class="bar-l">{esc(name)}</span><div class="bar"><div style="width:{pctw:.0f}%;background:{col}"></div></div>'
                     f'<span class="bar-v">{got:.1f}/{mx:g}</span></div>')
    else:
        bars = '<div class="mut" style="font-size:.78rem;margin:.3rem 0">Not enough detail to score yet. Fill in the rejection timeframe, rejection type and V-shape.</div>'

    def block(title, cls, items):
        if not items:
            return ""
        li = "".join(f"<li>{esc(t)}</li>" for t in items)
        return f'<div class="rv-b {cls}"><div class="rv-t">{title}</div><ul>{li}</ul></div>'

    body = (block("✅ What you did right", "ok", card["right"]) + block("⚠️ What needs work", "bad", card["wrong"]) +
            block("💡 Pointers", "tip", card["tips"]))
    st.markdown(f'<div class="rv">{head}{bars}{body}</div>', unsafe_allow_html=True)


def rate_chart(h, height=280, xcol="#", xtitle=None):
    """Running win rate (excl. BE) and break-even rate. Each point is labelled with its percentage
    (every point up to 20 trades, then roughly 12 evenly spaced ones plus the last); hover/tap for details."""
    names = ["Win rate (excl. BE)", "Break-even rate"]
    df = pd.DataFrame({"x": pd.to_numeric(h[xcol]).values, "trade": pd.to_numeric(h["#"]).values,
                       names[0]: h["Running win rate (excl. BE)"].values, names[1]: h["Running BE rate"].values})
    long = df.melt(["x", "trade"], var_name="series", value_name="value").dropna()
    xs = sorted(df["x"].unique())
    step = 1 if len(xs) <= 20 else int(np.ceil(len(xs) / 12))
    label_xs = set(xs[::step]) | {xs[-1]}
    lab = long[long["x"].isin(label_xs)]

    xenc = alt.X("x:Q", title=xtitle, axis=alt.Axis(tickMinStep=1, grid=False),
                 scale=alt.Scale(nice=False, padding=14))
    yenc = alt.Y("value:Q", title=None, axis=alt.Axis(format="%", values=[0, 0.25, 0.5, 0.75, 1]),
                 scale=alt.Scale(domain=[0, 1.12], nice=False))
    cenc = alt.Color("series:N", scale=alt.Scale(domain=names, range=[GREEN, AMBER]),
                     legend=alt.Legend(orient="top", title=None))
    nolegend = alt.Color("series:N", scale=alt.Scale(domain=names, range=[GREEN, AMBER]), legend=None)

    ref = alt.Chart(pd.DataFrame({"y": [0.5]})).mark_rule(color=MUTED, strokeDash=[4, 4], opacity=0.5).encode(y="y:Q")
    line = alt.Chart(long).mark_line(strokeWidth=2.5).encode(x=xenc, y=yenc, color=cenc)
    pts = alt.Chart(long).mark_point(filled=True, size=70).encode(
        x=xenc, y=yenc, color=nolegend,
        tooltip=[alt.Tooltip("trade:Q", title="Trade #"), alt.Tooltip("series:N", title="Series"),
                 alt.Tooltip("value:Q", title="Rate", format=".0%")])
    win_lab = alt.Chart(lab[lab["series"] == names[0]]).mark_text(dy=-12, fontSize=11, fontWeight="bold").encode(
        x=xenc, y=yenc, color=nolegend, text=alt.Text("value:Q", format=".0%"))
    be_lab = alt.Chart(lab[lab["series"] == names[1]]).mark_text(dy=14, fontSize=11, fontWeight="bold").encode(
        x=xenc, y=yenc, color=nolegend, text=alt.Text("value:Q", format=".0%"))
    chart = alt.layer(ref, line, pts, win_lab, be_lab).properties(height=height)
    st.altair_chart(chart, use_container_width=True)


def note_html(text):
    """Escape a note for use inside an HTML block, keeping line breaks (blank lines would break the block)."""
    t = esc(str(text or "").strip())
    return t.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "<br>")


def notes_box(text):
    if str(text or "").strip():
        st.markdown(f'<div class="nbox"><div class="nt">📝 Your notes</div>{note_html(text)}</div>', unsafe_allow_html=True)
