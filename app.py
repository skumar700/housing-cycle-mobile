"""
U.S. Housing Cycle Monitor
Run locally with:  streamlit run app.py
"""

from datetime import datetime

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import data_sources as ds

st.set_page_config(page_title="Housing Cycle Monitor", page_icon="🏠", layout="wide")

# ---------------------------------------------------------------------------
# Design tokens
# ---------------------------------------------------------------------------
# No blue or orange anywhere: they are too close to retailer brand colors.
TEAL, PLUM, GRAPHITE = "#0f766e", "#9b4d96", "#6f6e68"  # categorical series (color-blind safe)
NEG = "#c2413b"                                       # negative bars (teal <-> red pair)
INK, INK_2, INK_3 = "#0b0b0b", "#52514e", "#8a8984"   # text: primary, secondary, muted
GRID = "#ebeae6"
GOOD, WARN, BAD = "#0ca30c", "#d4a900", "#c2413b"     # status colors (always with icon + label)
FONT = "Inter, -apple-system, Segoe UI, sans-serif"

SIGNALS = {
    "tailwind": ("▲", "Tailwind", GOOD),
    "neutral": ("●", "Neutral", WARN),
    "headwind": ("▼", "Headwind", BAD),
}

st.markdown(
    f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
html, body, [class*="css"], .stMarkdown, .stTabs, button, input {{ font-family: {FONT}; }}
#MainMenu, footer, [data-testid="stDecoration"], [data-testid="stToolbar"] {{ display: none !important; }}
[data-testid="stHeader"] {{ background: transparent; height: 0; }}
.block-container {{ padding-top: 2.2rem; padding-bottom: 3rem; max-width: 1360px; }}

/* Header */
.hdr {{ display:flex; justify-content:space-between; align-items:flex-end; gap:16px; flex-wrap:wrap;
        border-bottom:1px solid {GRID}; padding-bottom:18px; margin-bottom:22px; }}
.hdr .eyebrow {{ font-size:12px; font-weight:600; letter-spacing:.08em; text-transform:uppercase; color:{TEAL}; }}
.hdr h1 {{ font-size:clamp(24px, 4vw + 8px, 34px); font-weight:700; letter-spacing:-.02em; margin:4px 0 0; padding:0; color:{INK}; }}
.hdr .src {{ font-size:13px; color:{INK_2}; margin-top:6px; }}
.hdr .asof {{ font-size:13px; color:{INK_2}; text-align:right; line-height:1.5; }}

/* Bottom-line panel */
.bl {{ display:grid; grid-template-columns: minmax(220px, 300px) 1fr; gap:28px; background:#fff;
       border:1px solid {GRID}; border-radius:16px; padding:26px 28px; margin-bottom:22px;
       box-shadow:0 1px 2px rgba(0,0,0,.04); }}
.bl .hero-label {{ font-size:13px; font-weight:600; color:{INK_2}; }}
.bl .hero {{ font-size:clamp(40px, 5vw + 20px, 56px); font-weight:700; letter-spacing:-.03em; line-height:1.05; color:{INK}; margin:6px 0 4px; }}
.bl .hero-sub {{ font-size:13px; color:{INK_2}; line-height:1.45; }}
.bl h3 {{ font-size:13px; font-weight:600; color:{INK_2}; margin:0 0 10px; padding:0; letter-spacing:.02em; }}
.bl ul {{ margin:0; padding-left:0; list-style:none; }}
.bl li {{ font-size:15px; color:{INK}; line-height:1.5; padding:7px 0; border-bottom:1px solid #f1f0ec; display:flex; gap:10px; }}
.bl li:last-child {{ border-bottom:none; }}
.bl li .ic {{ flex:0 0 auto; font-size:11px; padding-top:4px; }}
.tally {{ display:flex; gap:8px; flex-wrap:wrap; margin-top:14px; }}
@media (max-width: 760px) {{ .bl {{ grid-template-columns: 1fr; }} .hdr .asof {{ text-align:left; }} }}

/* KPI cards */
.kpis {{ display:grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap:14px; margin-bottom:26px; }}
.kpi {{ background:#fff; border:1px solid {GRID}; border-radius:14px; padding:16px 18px 12px;
        box-shadow:0 1px 2px rgba(0,0,0,.04); display:flex; flex-direction:column; gap:4px; }}
.kpi .lbl {{ font-size:13px; font-weight:500; color:{INK_2}; }}
.kpi .val {{ font-size:30px; font-weight:700; letter-spacing:-.02em; color:{INK}; line-height:1.15; }}
.kpi .dlt {{ font-size:12.5px; color:{INK_2}; }}
.kpi .dlt b {{ font-weight:600; }}
.kpi .foot {{ display:flex; justify-content:space-between; align-items:flex-end; margin-top:6px; }}
.chip {{ display:inline-flex; align-items:center; gap:6px; font-size:12px; font-weight:600; color:{INK};
         padding:3px 10px 3px 8px; border-radius:999px; background:#f3f2ee; white-space:nowrap; }}
.chip .dot {{ font-size:10px; }}

/* Chart panels */
div[class*="st-key-panel"] {{
    background:#fff !important; border-radius:16px !important; border:1px solid {GRID} !important;
    box-shadow:0 1px 2px rgba(0,0,0,.04); padding:20px 22px 14px; }}
.panel-kicker {{ font-size:12px; font-weight:600; letter-spacing:.06em; text-transform:uppercase; color:{INK_3}; }}
.panel-title {{ font-size:19px; font-weight:650; color:{INK}; line-height:1.3; margin:2px 0 4px; letter-spacing:-.01em; }}
.panel-sub {{ font-size:13px; color:{INK_2}; line-height:1.45; margin-bottom:4px; }}
.panel-note {{ font-size:12px; color:{INK_3}; line-height:1.4; margin-top:-4px; }}

/* Tab 2 summary + legend */
.sum {{ background:#fff; border:1px solid {GRID}; border-radius:16px; padding:22px 26px; margin-bottom:22px;
        box-shadow:0 1px 2px rgba(0,0,0,.04); }}
.sum h3 {{ font-size:13px; font-weight:600; color:{INK_2}; margin:0 0 8px; padding:0; letter-spacing:.02em; }}
.sum .lead {{ font-size:22px; font-weight:650; color:{INK}; line-height:1.3; letter-spacing:-.01em; margin-bottom:10px; }}
.sum p {{ font-size:15px; color:{INK}; line-height:1.55; margin:4px 0; }}
.co {{ display:inline-block; width:10px; height:10px; border-radius:3px; margin-right:6px; vertical-align:baseline; }}

.stTabs [data-baseweb="tab-list"] {{ gap:4px; border-bottom:1px solid {GRID}; }}
.stTabs [data-baseweb="tab"] {{ font-weight:600; font-size:14px; padding:10px 16px; white-space:nowrap; }}

/* Phones (portrait, about 360-430 px wide): same content, tighter layout so the bottom
   line fits on the first screen, two KPI tiles per row, and larger tap targets. */
@media (max-width: 640px) {{
  .block-container {{ padding-top: 1rem; padding-bottom: 2rem; }}
  .hdr {{ gap:8px; padding-bottom:12px; margin-bottom:14px; }}
  .hdr .src {{ font-size:12.5px; margin-top:4px; }}
  .hdr .asof {{ font-size:12px; line-height:1.45; }}
  .bl {{ gap:14px; padding:16px; margin-bottom:16px; }}
  .bl .hero {{ margin:2px 0; }}
  .bl .hero-sub {{ font-size:12.5px; }}
  .bl li {{ font-size:14.5px; padding:6px 0; }}
  .tally {{ margin-top:10px; }}
  .kpis {{ grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap:10px; margin-bottom:18px; }}
  .kpi {{ padding:12px 12px 10px; }}
  .kpi .lbl {{ font-size:12.5px; }}
  .kpi .val {{ font-size:24px; }}
  .kpi .dlt {{ font-size:12px; }}
  .kpi .foot {{ flex-wrap:wrap; gap:4px; }}
  .kpi .foot svg {{ width:72px; height:auto; }}
  .sum {{ padding:16px; margin-bottom:16px; }}
  .sum .lead {{ font-size:19px; }}
  .sum p {{ font-size:14.5px; }}
  div[class*="st-key-panel"] {{ padding:16px 14px 10px; }}
  .panel-title {{ font-size:17px; }}
  .stTabs [data-baseweb="tab"] {{ padding:10px 12px; }}
}}
/* Time-range buttons: at least 40 px tall wherever people tap instead of click. */
@media (max-width: 640px), (pointer: coarse) {{
  [data-testid="stButtonGroup"] button {{ min-height:40px; padding-left:14px; padding-right:14px; }}
}}
</style>
""",
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------------------
# Data (cached; live sources refresh every 12 hours)
# ---------------------------------------------------------------------------
# Live downloads are cached for 12 hours. If a source is slow or unreachable, the
# page falls back to the saved copy in data/snapshots/ instead of hanging, and the
# header says which source is showing saved data. (Errors are not cached, so the
# live download is retried on the next visit.)
@st.cache_data(ttl=12 * 3600, show_spinner="Loading interest rates…")
def _live_rates():
    return ds.interest_rates()


@st.cache_data(ttl=12 * 3600, show_spinner="Loading housing turnover…")
def _live_turnover():
    return ds.housing_turnover()


@st.cache_data(ttl=12 * 3600, show_spinner="Loading Home Depot financials…")
def _live_gross_margin():
    return ds.home_depot_gross_margin()


STALE_SOURCES: list[str] = []


def live_or_saved(name: str, label: str, live_fn) -> pd.DataFrame:
    try:
        return live_fn()
    except Exception:
        STALE_SOURCES.append(label)
        return ds.load_snapshot(name)


def load_rates():
    return live_or_saved("rates", "interest rates", _live_rates)


def load_turnover():
    return live_or_saved("turnover", "housing turnover", _live_turnover)


def load_gross_margin():
    return live_or_saved("gross_margin", "gross margin", _live_gross_margin)


def quarter_end(fy: int, q: int) -> pd.Timestamp:
    """Approximate end of a Home Depot fiscal quarter (fiscal year ends ~Feb 1)."""
    return pd.Timestamp(fy + 1, 2, 1) if q == 4 else pd.Timestamp(fy, 1 + 3 * q, 1)


@st.cache_data(ttl=3600)
def load_hd_quarterly():
    comps, big = ds.home_depot_comparable_sales(), ds.home_depot_big_ticket()
    for df in (comps, big):
        df["date"] = [quarter_end(y, q) for y, q in zip(df["fiscal_year"], df["quarter"])]
        df["short"] = "Q" + df["quarter"].astype(str) + " '" + (df["fiscal_year"] % 100).astype(str).str.zfill(2)
    return comps, big


@st.cache_data(ttl=3600)
def load_retail():
    df = ds.retail_metrics()
    df["date"] = [quarter_end(y, q) for y, q in zip(df["fiscal_year"], df["quarter"])]
    df["note"] = df["note"].fillna("")
    return df


@st.cache_data(ttl=3600)
def load_online():
    df = ds.online_growth()
    df["date"] = [quarter_end(y, q) for y, q in zip(df["fiscal_year"], df["quarter"])]
    df["note"] = df["note"].fillna("")
    return df


rates, turnover, gm = load_rates(), load_turnover(), load_gross_margin()
comps, big = load_hd_quarterly()
retail = load_retail()
online = load_online()
mortgage = rates[rates["series"] == "30-Year Mortgage Rate"].sort_values("date").reset_index(drop=True)
# Trailing-12-month gross margin smooths out Home Depot's strong seasonality.
gm["ttm_pct"] = gm["gross_profit"].rolling(4).sum() / gm["revenue"].rolling(4).sum() * 100


# ---------------------------------------------------------------------------
# Calculations for headlines
# ---------------------------------------------------------------------------
def year_ago(df: pd.DataFrame, col: str) -> float:
    last = df["date"].iloc[-1]
    return df.loc[df["date"] <= last - pd.DateOffset(years=1) + pd.DateOffset(days=6), col].iloc[-1]


def streak(values: pd.Series) -> int:
    """How many most-recent periods share the sign of the latest one."""
    sign = values.iloc[-1] >= 0
    n = 0
    for v in values.iloc[::-1]:
        if (v >= 0) != sign:
            break
        n += 1
    return n


def ordinal(n: int) -> str:
    return f"{n}{'th' if 11 <= n % 100 <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


m_now, m_prev = mortgage["value"].iloc[-1], year_ago(mortgage, "value")
t_now, t_prev = turnover["turnover_pct"].iloc[-1], year_ago(turnover, "turnover_pct")
g_now, g_prev = gm["gross_margin_pct"].iloc[-1], gm["gross_margin_pct"].iloc[-5]
big_valid = big.dropna(subset=["big_ticket_pct"]).reset_index(drop=True)
b_now, b_label = big_valid["big_ticket_pct"].iloc[-1], big_valid["label"].iloc[-1]
b_streak = streak(big_valid["big_ticket_pct"])
c_now, c_label = comps["comparable_sales_pct"].iloc[-1], comps["label"].iloc[-1]
c_streak = streak(comps["comparable_sales_pct"])

# Signal rules (simple, transparent thresholds)
sig = {
    "rate": "headwind" if m_now >= 6.5 else "tailwind" if m_now < 5.5 else "neutral",
    "turnover": "headwind" if t_now < 3.5 else "tailwind" if t_now >= 4.1 else "neutral",
    "big": "tailwind" if b_now > 0 else "headwind",
    "comps": "tailwind" if c_now >= 2 else "neutral" if c_now >= 0 else "headwind",
    "gm": "tailwind" if g_now - g_prev > 0.1 else "headwind" if g_now - g_prev < -0.3 else "neutral",
}


# ---------------------------------------------------------------------------
# HTML building blocks
# ---------------------------------------------------------------------------
def chip(kind: str) -> str:
    icon, label, color = SIGNALS[kind]
    return f'<span class="chip"><span class="dot" style="color:{color}">{icon}</span>{label}</span>'


def sparkline(values, w=96, h=30) -> str:
    v = list(values)[-12:]
    lo, hi = min(v), max(v)
    span = (hi - lo) or 1
    pts = [(i * (w - 6) / (len(v) - 1) + 3, h - 4 - (x - lo) / span * (h - 8)) for i, x in enumerate(v)]
    path = " ".join(f"{'M' if i == 0 else 'L'}{x:.1f},{y:.1f}" for i, (x, y) in enumerate(pts))
    lx, ly = pts[-1]
    return (f'<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" aria-hidden="true">'
            f'<path d="{path}" fill="none" stroke="{INK_3}" stroke-width="1.5" stroke-linejoin="round"/>'
            f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="3.5" fill="{TEAL}" stroke="#fff" stroke-width="1.5"/></svg>')


def delta_html(change: float, up_is_good: bool, unit: str, suffix: str) -> str:
    good = (change > 0) == up_is_good
    color = INK_2 if abs(change) < 0.005 else (GOOD if good else BAD)
    arrow = "▲" if change > 0 else "▼" if change < 0 else "■"
    return f'<span style="color:{color}">{arrow}</span> <b>{change:+.2f}{unit}</b> {suffix}'


def kpi(label, value, delta, signal, spark_values) -> str:
    return (f'<div class="kpi"><div class="lbl">{label}</div><div class="val">{value}</div>'
            f'<div class="dlt">{delta}</div>'
            f'<div class="foot">{chip(signal)}{sparkline(spark_values)}</div></div>')


# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------
st.markdown(
    f"""<div class="hdr">
  <div><div class="eyebrow">Executive briefing</div><h1>U.S. Housing Cycle Monitor</h1>
  <div class="src">Built from public filings and earnings calls. Not an official company document.</div></div>
  <div class="asof">Updated {datetime.now():%B %d, %Y}<br>
  Rates through {mortgage['date'].iloc[-1]:%b %d} · Turnover through {turnover['date'].iloc[-1]:%b %Y} · Home Depot through {c_label}</div>
</div>""",
    unsafe_allow_html=True,
)
if STALE_SOURCES:
    st.info(f"Live data for {', '.join(STALE_SOURCES)} is temporarily unavailable — showing the most recent saved "
            "copy. It will refresh automatically on a later visit.", icon="ℹ️")

tab_dash, tab_retail, tab_data, tab_method = st.tabs(
    ["Dashboard", "HD & Lowe's", "Data", "Method"])

with tab_dash:
    # ---- Bottom line -------------------------------------------------------
    counts = {k: list(sig.values()).count(k) for k in SIGNALS}
    tally = "".join(
        f'<span class="chip"><span class="dot" style="color:{SIGNALS[k][2]}">{SIGNALS[k][0]}</span>'
        f'{counts[k]} {SIGNALS[k][1].lower()}{"s" if counts[k] != 1 else ""}</span>'
        for k in SIGNALS if counts[k]
    )

    def bullet(kind, text):
        icon, _, color = SIGNALS[kind]
        return f'<li><span class="ic" style="color:{color}">{icon}</span><span>{text}</span></li>'

    rate_dir = "up" if m_now > m_prev else "down"
    bullets = [
        bullet(sig["rate"], f"<b>Financing remains expensive.</b> The 30-year mortgage rate is {m_now:.2f}%, "
                            f"{rate_dir} {abs(m_now - m_prev):.2f} pts from a year ago."),
        bullet(sig["turnover"], f"<b>Homeowners are locked in.</b> Only {t_now:.1f}% of homes are changing hands, "
                                f"{4.4 - t_now:.1f} pts below the 50-year average of 4.4%."),
        bullet(sig["big"], f"<b>Big projects are {'stabilizing' if b_now > 0 else 'still contracting'}.</b> "
                           f"Home Depot's $1,000+ transactions were {b_now:+.1f}% in {b_label} — "
                           f"the {ordinal(b_streak)} straight {'positive' if b_now > 0 else 'negative'} quarter."),
        bullet(sig["comps"], f"<b>Same-store sales are {'growing' if c_now > 0 else 'shrinking'}"
                             f"{' modestly' if 0 < c_now < 2 else ''}.</b> Comparable sales were {c_now:+.1f}% in {c_label}."),
        bullet(sig["gm"], f"<b>Profitability is {'improving' if g_now > g_prev else 'under pressure'}.</b> "
                          f"Gross margin of {g_now:.1f}% is {g_now - g_prev:+.2f} pts versus a year ago."),
    ]
    st.markdown(
        f"""<div class="bl">
  <div>
    <div class="hero-label">Housing turnover</div>
    <div class="hero">{t_now:.1f}%</div>
    <div class="hero-sub">of U.S. homes sold (annualized), {turnover['date'].iloc[-1]:%B %Y}.<br>
    50-year average: 4.4%. The key driver of home-improvement demand, per Home Depot.</div>
    <div class="tally">{tally}</div>
  </div>
  <div><h3>THE BOTTOM LINE</h3><ul>{''.join(bullets)}</ul></div>
</div>""",
        unsafe_allow_html=True,
    )

    # ---- KPI cards ---------------------------------------------------------
    mortgage_monthly = mortgage.set_index("date")["value"].resample("ME").mean()
    cards = [
        kpi("30-yr mortgage rate", f"{m_now:.2f}%", delta_html(m_now - m_prev, False, " pts", "vs. year ago"),
            sig["rate"], mortgage_monthly),
        kpi("Housing turnover", f"{t_now:.2f}%", delta_html(t_now - t_prev, True, " pts", "vs. year ago"),
            sig["turnover"], turnover["turnover_pct"]),
        kpi("HD big-ticket transactions", f"{b_now:+.1f}%",
            f"{b_label} · {ordinal(b_streak)} {'positive' if b_now > 0 else 'negative'} qtr in a row",
            sig["big"], big_valid["big_ticket_pct"]),
        kpi("HD comparable sales", f"{c_now:+.1f}%",
            f"{c_label} · {ordinal(c_streak)} {'positive' if c_now >= 0 else 'negative'} qtr in a row",
            sig["comps"], comps["comparable_sales_pct"]),
        kpi("HD gross margin", f"{g_now:.1f}%", delta_html(g_now - g_prev, True, " pts", "vs. year ago"),
            sig["gm"], gm["ttm_pct"].dropna()),
    ]
    st.markdown(f'<div class="kpis">{"".join(cards)}</div>', unsafe_allow_html=True)

    # ---- Time range ---------------------------------------------------------
    st.markdown('<div class="panel-kicker">Trends over time</div>', unsafe_allow_html=True)
    choice = st.segmented_control("Time range", ["1Y", "3Y", "5Y", "Since 2015"], default="Since 2015",
                                  label_visibility="collapsed", key="range")
    years_back = {"1Y": 1, "3Y": 3, "5Y": 5}.get(choice or "Since 2015")
    start = (pd.Timestamp.today() - pd.DateOffset(years=years_back)) if years_back else pd.Timestamp(2015, 1, 1)

    def in_range(df):
        return df[df["date"] >= start]

    # ---- Chart helpers -----------------------------------------------------
    # One height that reads well on phones and desktops (Streamlit can't see the screen width).
    # dragmode=False: on touch screens a swipe scrolls the page instead of zooming/panning the chart.
    def base_layout(fig, y_suffix="%", height=280, y_range=None):
        fig.update_layout(
            height=height, margin=dict(l=4, r=44, t=8, b=4),
            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
            font=dict(family=FONT, size=12, color=INK_2),
            hoverlabel=dict(bgcolor="#fff", bordercolor=GRID, font=dict(family=FONT, size=13, color=INK)),
            showlegend=False, bargap=0.25, dragmode=False,
        )
        fig.update_yaxes(ticksuffix=y_suffix, gridcolor=GRID, zeroline=True, zerolinecolor="#c9c8c2",
                         zerolinewidth=1, tickfont=dict(color=INK_3), range=y_range)
        fig.update_xaxes(showgrid=False, showline=True, linecolor="#c9c8c2", tickfont=dict(color=INK_3))
        return fig

    def end_label(fig, x, y, text, color=INK):
        fig.add_annotation(x=x, y=y, text=f"<b>{text}</b>", showarrow=False, xanchor="left", xshift=8,
                           font=dict(size=12, color=color, family=FONT))

    def bars(df, col):
        colors = [TEAL if v >= 0 else NEG for v in df[col].fillna(0)]
        fig = go.Figure(go.Bar(x=df["date"], y=df[col], marker=dict(color=colors, cornerradius=4),
                               customdata=df["label"], hovertemplate="<b>%{customdata}</b><br>%{y:+.1f}%<extra></extra>"))
        last = df.dropna(subset=[col]).iloc[-1]
        end_label(fig, last["date"], last[col], f"{last[col]:+.1f}%")
        return base_layout(fig)

    # No toolbar, no scroll-wheel/pinch zoom, no double-tap reset: tapping a point still shows its tooltip.
    plot_cfg = {"displayModeBar": False, "scrollZoom": False, "doubleClick": False, "responsive": True}

    # Legends sit below the plot so they never collide with the title area on narrow screens.
    LEGEND_BELOW = dict(orientation="h", y=-0.2, yanchor="top", x=0, font=dict(size=12, color=INK_2))

    def panel(kicker, title, sub):
        st.markdown(f'<div class="panel-kicker">{kicker}</div><div class="panel-title">{title}</div>'
                    f'<div class="panel-sub">{sub}</div>', unsafe_allow_html=True)

    # ---- Row 1 --------------------------------------------------------------
    r1a, r1b = st.columns(2, gap="medium")
    with r1a, st.container(key="panel1"):
        panel("1 · Interest rates",
              f"Mortgage rates are {m_now:.2f}% — {'well above' if m_now > 6 else 'near'} the level that unlocks moving",
              "Weekly 30-year fixed mortgage rate, with the 10-year Treasury and Fed Funds rate for context.")
        fig = go.Figure()
        for name, color, width in [("30-Year Mortgage Rate", TEAL, 2.5), ("10-Year Treasury", PLUM, 2),
                                   ("Fed Funds Rate", GRAPHITE, 2)]:
            s = in_range(rates[rates["series"] == name])
            fig.add_trace(go.Scatter(x=s["date"], y=s["value"], name=name, mode="lines",
                                     line=dict(color=color, width=width),
                                     hovertemplate=f"{name}: %{{y:.2f}}%<extra></extra>"))
            end_label(fig, s["date"].iloc[-1], s["value"].iloc[-1], f"{s['value'].iloc[-1]:.2f}%", color=INK)
        last_date = rates["date"].max()
        fig.update_xaxes(range=[max(start, rates["date"].min()), last_date + pd.DateOffset(days=20)])
        base_layout(fig).update_layout(hovermode="x unified", showlegend=True,
                                       legend=LEGEND_BELOW)
        st.plotly_chart(fig, use_container_width=True, config=plot_cfg)

    with r1b, st.container(key="panel2"):
        # Compare with Home Depot's "40-year lows" remark (made at about 2.9%) only while turnover is near or below it.
        near_low = t_now < 3.05
        low_text = ", about the level" if t_now >= 2.75 else ", below the 2.9%"
        panel("2 · Housing turnover",
              f"Only {t_now:.1f}% of homes are changing hands"
              + (f"{low_text} Home Depot called a 40-year low in 2025" if near_low else ""),
              "Single-family existing + new home sales (annualized) ÷ total U.S. housing stock — Home Depot's definition.")
        t = turnover
        fig = go.Figure(go.Scatter(x=t["date"], y=t["turnover_pct"], mode="lines+markers",
                                   line=dict(color=TEAL, width=2.5), marker=dict(size=8, line=dict(color="#fff", width=2)),
                                   hovertemplate="%{x|%b %Y}: <b>%{y:.2f}%</b><extra></extra>"))
        fig.add_hline(y=4.4, line_dash="dot", line_color=INK_3, line_width=1)
        fig.add_annotation(x=t["date"].iloc[0], y=4.4, text="50-yr average 4.4%", showarrow=False,
                           xanchor="left", yanchor="bottom", font=dict(size=12, color=INK_2))
        end_label(fig, t["date"].iloc[-1], t["turnover_pct"].iloc[-1], f"{t_now:.2f}%")
        base_layout(fig, y_range=[2, 5])
        st.plotly_chart(fig, use_container_width=True, config=plot_cfg)
        st.markdown(f'<div class="panel-note">Latest 12 months shown: NAR licensing limits free '
                    f'existing-home-sales history. History grows with each refresh.</div>', unsafe_allow_html=True)
        if near_low:
            st.markdown('<div class="panel-note" style="margin-top:4px">Source: Ted Decker, then CEO, Home Depot '
                        'Q3 FY2025 earnings call, Nov 18, 2025: “The housing activity is truly at 40-year lows as a '
                        'percentage of housing stock. I think we\'re at 2.9% turnover.”</div>', unsafe_allow_html=True)

    # ---- Row 2 --------------------------------------------------------------
    r2a, r2b = st.columns(2, gap="medium")
    with r2a, st.container(key="panel3"):
        panel("3 · Big-ticket demand",
              f"{'Yes' if b_now > 0 else 'No'} — $1,000+ transactions {'up' if b_now > 0 else 'down'} "
              f"{abs(b_now):.1f}%, {ordinal(b_streak)} {'positive' if b_now > 0 else 'negative'} quarter in a row",
              "Change vs. a year ago in Home Depot comparable transactions over $1,000 (over $900 before mid-2018).")
        st.plotly_chart(bars(in_range(big), "big_ticket_pct"), use_container_width=True, config=plot_cfg)

    with r2b, st.container(key="panel4"):
        panel("4 · Comparable sales",
              f"Comps {'growing' if c_now > 0 else 'declining'}: {c_now:+.1f}% in {c_label}",
              "Same-store sales growth vs. the same quarter a year ago, from Home Depot's earnings releases.")
        st.plotly_chart(bars(in_range(comps), "comparable_sales_pct"), use_container_width=True, config=plot_cfg)

    # ---- Row 3 --------------------------------------------------------------
    r3a, r3b = st.columns(2, gap="medium")
    with r3a, st.container(key="panel5"):
        g = in_range(gm)
        ttm_now = gm["ttm_pct"].iloc[-1]
        ttm_prev = gm["ttm_pct"].iloc[-5]
        panel("5 · Gross margin",
              f"Gross margin at {g_now:.1f}% this quarter; {ttm_now:.1f}% over the last 12 months",
              "Home Depot gross profit ÷ net sales. The line is the trailing 12 months (smooths seasonality); "
              "dots are individual quarters.")
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=g["date"], y=g["gross_margin_pct"], mode="markers", name="Quarter",
                                 marker=dict(size=7, color="#a7d5cf", line=dict(color="#fff", width=1)),
                                 hovertemplate="Quarter: %{y:.1f}%<extra></extra>"))
        fig.add_trace(go.Scatter(x=g["date"], y=g["ttm_pct"], mode="lines", name="Trailing 12 months",
                                 line=dict(color=TEAL, width=2.5), connectgaps=True,
                                 hovertemplate="Trailing 12 months: <b>%{y:.2f}%</b><extra></extra>"))
        end_label(fig, g["date"].iloc[-1], ttm_now, f"{ttm_now:.1f}%")
        lo, hi = g["gross_margin_pct"].min(), g["gross_margin_pct"].max()
        base_layout(fig, y_range=[lo - 0.4, hi + 0.4]).update_layout(
            hovermode="x unified", showlegend=True,
            legend=LEGEND_BELOW)
        st.plotly_chart(fig, use_container_width=True, config=plot_cfg)
        st.markdown(f'<div class="panel-note">Trailing-12-month margin {ttm_now - ttm_prev:+.2f} pts vs. a year ago.</div>',
                    unsafe_allow_html=True)

    with r3b, st.container(key="panel6"):
        panel("How to read this", "The housing → Home Depot chain",
              "Each metric is one link in the chain management describes on earnings calls.")
        st.markdown(
            f"""
<div style="font-size:14px; line-height:1.65; color:{INK}">
<p><b>1. Rates set affordability.</b> As of December 2025, over 70% of outstanding mortgages carried rates
below 5%, with an average effective rate of 4.3%, so owners who move would trade a cheap loan for an expensive one.
<br><span style="color:{INK_3}; font-size:12px">Source: Richard McPhail, then CFO, Home Depot investor conference,
Dec 9, 2025.</span></p>
<p><b>2. Turnover follows.</b> Fewer moves means fewer kitchens, floors and roofs being redone around a sale.</p>
<p><b>3. Big tickets show it first.</b> $1,000+ purchases are the larger projects most sensitive to
turnover and financing.</p>
<p><b>4. Comps and margin show the result</b> in Home Depot's sales growth and profitability.</p>
<p style="color:{INK_2}; font-size:13px">Signals: ▲ Tailwind · ● Neutral · ▼ Headwind, using simple
thresholds described on the Methodology tab.</p>
</div>""",
            unsafe_allow_html=True,
        )

# ---------------------------------------------------------------------------
# Tab 2: Home Depot & Lowe's
# ---------------------------------------------------------------------------
# Quarters left off the transaction/ticket charts: a 14th week, or Lowe's sale of
# its Canadian stores, distorts the year-over-year change. (Comps adjust for these.)
DISTORTED = ("14-week", "Canadian")
CO_COLOR = {"Home Depot": TEAL, "Lowe's": PLUM}


def co_dot(company: str) -> str:
    return f'<span class="co" style="background:{CO_COLOR[company]}"></span>'


def latest(company: str, col: str) -> pd.Series:
    df = retail[(retail["company"] == company) & retail[col].notna()]
    return df.iloc[-1]


with tab_retail:
    hd_c, lo_c = latest("Home Depot", "comp_pct"), latest("Lowe's", "comp_pct")
    hd_t, lo_t = latest("Home Depot", "transactions_pct"), latest("Lowe's", "transactions_pct")
    hd_on = online[online["company"] == "Home Depot"]
    hd_o = hd_on.iloc[-1]                                          # latest growth
    hd_share = hd_on.dropna(subset=["online_share_pct"]).iloc[-1]  # latest share (Q1-Q3 only)
    lo_o = online[online["company"] == "Lowe's"].iloc[-1]

    def driver(r) -> str:
        """Plain-English read of whether growth came from more visits or bigger tickets."""
        t, k = r["transactions_pct"], r["ticket_pct"]
        if t < 0 < k:
            return f"fewer visits ({t:+.1f}%) but bigger tickets ({k:+.1f}%)"
        if t > 0 and k > 0:
            return f"more visits ({t:+.1f}%) and bigger tickets ({k:+.1f}%)"
        if t > 0 > k:
            return f"more visits ({t:+.1f}%) but smaller tickets ({k:+.1f}%)"
        return f"fewer visits ({t:+.1f}%) and smaller tickets ({k:+.1f}%)"

    lead = ("Both are growing on bigger tickets, not more customers."
            if hd_t["transactions_pct"] < 0 < hd_t["ticket_pct"] and lo_t["transactions_pct"] < 0 < lo_t["ticket_pct"]
            else "Growth sources differ between the two retailers.")
    st.markdown(
        f"""<div class="sum"><h3>THE BOTTOM LINE</h3>
<div class="lead">{lead}</div>
<p>{co_dot("Home Depot")}<b>Home Depot</b> comps {hd_c['comp_pct']:+.1f}% in {hd_c['label']}: {driver(hd_t)}.</p>
<p>{co_dot("Lowe's")}<b>Lowe's</b> comps {lo_c['comp_pct']:+.1f}% in {lo_c['label']}; latest traffic data
({lo_t['label']}): {driver(lo_t)}.</p>
<p><b>Online is the growth engine for both:</b> Home Depot online sales {hd_o['online_growth_pct']:+.1f}%
({hd_share['online_share_pct']:.1f}% of its sales), in {hd_o['label']}; Lowe's {lo_o['online_growth_pct']:+.1f}% in {lo_o['label']}.</p>
<p style="color:{INK_2}; font-size:13px; margin-top:10px">Part of the ticket growth is price increases.
Home Depot said about half of its Q3 FY2026 ticket gain was price; the rest was customers buying more or pricier items.</p>
</div>""",
        unsafe_allow_html=True,
    )

    # ---- Tiles: Home Depot value large, Lowe's underneath -----------------
    LO_DOT = co_dot("Lowe's")

    def vs_tile(label, hd_val, hd_text, lo_text, spark):
        lo = f' · {LO_DOT}{lo_text}' if lo_text else ""
        return (f'<div class="kpi"><div class="lbl">{label}</div><div class="val">{hd_val}</div>'
                f'<div class="dlt">{co_dot("Home Depot")}{hd_text}{lo}</div>'
                f'<div class="foot"><span></span>{sparkline(spark)}</div></div>')

    hd_rows = retail[retail["company"] == "Home Depot"]
    hd_k, lo_k = latest("Home Depot", "avg_ticket"), latest("Lowe's", "avg_ticket")
    tiles = [
        vs_tile("Comparable sales", f"{hd_c['comp_pct']:+.1f}%", f"Home Depot {hd_c['label']}",
                f"Lowe's {lo_c['comp_pct']:+.1f}%",
                hd_rows["comp_pct"]),
        vs_tile("Customer transactions (YoY)", f"{hd_t['transactions_pct']:+.1f}%", "Home Depot",
                f"Lowe's {lo_t['transactions_pct']:+.1f}% ({lo_t['label'].split()[0]})",
                hd_rows[~hd_rows["note"].str.contains("14-week")]["transactions_pct"]),
        vs_tile("Average ticket", f"${hd_k['avg_ticket']:.2f}", f"Home Depot, {hd_k['ticket_pct']:+.1f}% YoY",
                f"Lowe's ${lo_k['avg_ticket']:.2f} ({lo_k['label'].split()[0]})", hd_rows["avg_ticket"]),
        vs_tile("Online sales growth", f"{hd_o['online_growth_pct']:+.1f}%", f"Home Depot {hd_o['label']}",
                f"Lowe's {lo_o['online_growth_pct']:+.1f}%", hd_on[hd_on["fiscal_year"] >= 2022]["online_growth_pct"]),
        vs_tile("Big-ticket ($1,000+) transactions", f"{b_now:+.1f}%", f"Home Depot {b_label}", "",
                big_valid["big_ticket_pct"]),
    ]
    st.markdown(f'<div class="kpis">{"".join(tiles)}</div>', unsafe_allow_html=True)

    # ---- Time range (own control; default 3 years so recent quarters are readable) ----
    st.markdown('<div class="panel-kicker">Trends over time</div>', unsafe_allow_html=True)
    choice2 = st.segmented_control("Time range", ["3Y", "5Y", "Since 2015"], default="3Y",
                                   label_visibility="collapsed", key="range2")
    yb2 = {"3Y": 3, "5Y": 5}.get(choice2 or "3Y")
    start2 = (pd.Timestamp.today() - pd.DateOffset(years=yb2)) if yb2 else pd.Timestamp(2015, 1, 1)

    def two_lines(col, drop_distorted=False):
        fig = go.Figure()
        for co in ("Home Depot", "Lowe's"):
            d = retail[(retail["company"] == co) & (retail["date"] >= start2)].copy()
            if drop_distorted:
                d.loc[d["note"].str.contains("|".join(DISTORTED)), col] = None
            d = d.dropna(subset=[col]) if not drop_distorted else d
            fig.add_trace(go.Scatter(
                x=d["date"], y=d[col], name=co, mode="lines+markers", connectgaps=False,
                line=dict(color=CO_COLOR[co], width=2.5), marker=dict(size=6, line=dict(color="#fff", width=1)),
                customdata=d[["label", "note"]],
                hovertemplate=f"<b>{co}</b> %{{customdata[0]}}: %{{y:+.1f}}%<br><i>%{{customdata[1]}}</i><extra></extra>"))
            last = d.dropna(subset=[col]).iloc[-1]
            end_label(fig, last["date"], last[col], f"{last[col]:+.1f}%", color=CO_COLOR[co])
        return base_layout(fig).update_layout(
            showlegend=True, legend=LEGEND_BELOW)

    gap_note = ('<div class="panel-note">Gaps: quarters distorted by a 14th week or by Lowe\'s sale of its '
                'Canadian stores (2023) are left out. Tap or hover a point for notes.</div>')

    q1, q2 = st.columns(2, gap="medium")
    with q1, st.container(key="panel7"):
        panel("1 · Comparable sales", "Same-store sales: Home Depot vs. Lowe's",
              "Year-over-year change in sales at stores open more than a year, from each company's earnings release.")
        st.plotly_chart(two_lines("comp_pct"), use_container_width=True, config=plot_cfg, key="c7")
    with q2, st.container(key="panel8"):
        panel("2 · Big-ticket demand", f"$1,000+ transactions {b_now:+.1f}% in {b_label}",
              "Home Depot only. Management has pointed to this as the clearest sign of larger projects returning.")
        st.plotly_chart(bars(big[big["date"] >= start2], "big_ticket_pct"), use_container_width=True,
                        config=plot_cfg, key="c8")

    q3, q4 = st.columns(2, gap="medium")
    with q3, st.container(key="panel9"):
        panel("3 · Customer transactions", "Are more customers coming through the doors?",
              "Year-over-year change in the number of customer transactions (retail stores only).")
        st.plotly_chart(two_lines("transactions_pct", drop_distorted=True), use_container_width=True,
                        config=plot_cfg, key="c9")
        st.markdown(gap_note, unsafe_allow_html=True)
    with q4, st.container(key="panel10"):
        panel("4 · Average ticket", "Are customers spending more per visit?",
              "Year-over-year change in average dollars per transaction (retail stores only).")
        st.plotly_chart(two_lines("ticket_pct"), use_container_width=True, config=plot_cfg, key="c10")
        st.markdown("<div class='panel-note'>Lowe's fourth quarters are calculated from its annual report "
                    "(full year minus the first nine months).</div>", unsafe_allow_html=True)

    q5, q6 = st.columns(2, gap="medium")
    with q5, st.container(key="panel11"):
        panel("5 · Online sales", "Online sales growth: Home Depot vs. Lowe's",
              "Year-over-year growth in sales placed through websites and apps (including buy online, pick up in store).")
        fig = go.Figure()
        for co in ("Home Depot", "Lowe's"):
            d = online[(online["company"] == co) & (online["date"] >= start2)]
            fig.add_trace(go.Scatter(
                x=d["date"], y=d["online_growth_pct"], name=co, mode="lines+markers",
                line=dict(color=CO_COLOR[co], width=2.5), marker=dict(size=6, line=dict(color="#fff", width=1)),
                customdata=d[["label", "note"]],
                hovertemplate=f"<b>{co}</b> %{{customdata[0]}}: %{{y:+.1f}}%<br><i>%{{customdata[1]}}</i><extra></extra>"))
            end_label(fig, d["date"].iloc[-1], d["online_growth_pct"].iloc[-1],
                      f"{d['online_growth_pct'].iloc[-1]:+.1f}%", color=CO_COLOR[co])
        base_layout(fig).update_layout(showlegend=True,
                                       legend=LEGEND_BELOW)
        st.plotly_chart(fig, use_container_width=True, config=plot_cfg, key="c11")
        st.markdown("<div class='panel-note'>Collected from 10-Q filings, earnings releases and call transcripts. "
                    "Some quarters were stated as approximate or as online comparable sales; tap or hover for notes. "
                    "2020 growth ran 80–135% (use 5Y or Since 2015 to see it).</div>", unsafe_allow_html=True)
    with q6, st.container(key="panel12"):
        sh = hd_on.dropna(subset=["online_share_pct"])
        sh = sh[sh["date"] >= start2]
        panel("6 · Online share", f"Online is {hd_share['online_share_pct']:.1f}% of Home Depot's sales — about 1 in 6 dollars",
              "Home Depot online sales as a share of total net sales, from its 10-Q filings (Q1–Q3 only; "
              "Lowe's does not report this each quarter).")
        fig = go.Figure(go.Scatter(x=sh["date"], y=sh["online_share_pct"], mode="lines+markers",
                                   line=dict(color=TEAL, width=2.5), marker=dict(size=7, line=dict(color="#fff", width=1.5)),
                                   customdata=sh["label"], hovertemplate="%{customdata}: <b>%{y:.1f}%</b><extra></extra>"))
        end_label(fig, sh["date"].iloc[-1], sh["online_share_pct"].iloc[-1], f"{sh['online_share_pct'].iloc[-1]:.1f}%")
        base_layout(fig, y_range=[sh["online_share_pct"].min() - 1, sh["online_share_pct"].max() + 1])
        st.plotly_chart(fig, use_container_width=True, config=plot_cfg, key="c12")

# ---------------------------------------------------------------------------
# Appendix tabs
# ---------------------------------------------------------------------------
with tab_data:
    st.markdown("#### Underlying data")
    st.caption("Every number on the dashboard, newest first. Big-ticket rows link to the transcript they came from.")
    d1, d2, d3, d4, d5, d6, d7 = st.tabs(["Rates", "Turnover", "Big-ticket", "Comparable sales", "Gross margin",
                                          "Home Depot & Lowe's", "Online sales"])
    # Tables scroll sideways on phones, so the most important columns come first.
    with d1:
        st.dataframe(rates.pivot_table(index="date", columns="series", values="value").sort_index(ascending=False)[
                         ["30-Year Mortgage Rate", "10-Year Treasury", "Fed Funds Rate"]],
                     use_container_width=True,
                     column_config={c: st.column_config.NumberColumn(format="%.2f%%") for c in rates["series"].unique()})
    with d2:
        st.dataframe(turnover.sort_values("date", ascending=False)[
                         ["date", "turnover_pct", "existing_sf_sales", "new_sf_sales", "housing_stock"]],
                     hide_index=True, use_container_width=True,
                     column_config={
                         "date": st.column_config.DateColumn("Month", format="MMM YYYY"),
                         "new_sf_sales": st.column_config.NumberColumn("New SF sales (SAAR)", format="%,.0f"),
                         "existing_sf_sales": st.column_config.NumberColumn("Existing SF sales (SAAR)", format="%,.0f"),
                         "housing_stock": st.column_config.NumberColumn("Housing stock", format="%,.0f"),
                         "turnover_pct": st.column_config.NumberColumn("Turnover", format="%.2f%%")})
    with d3:
        st.dataframe(big[["label", "big_ticket_pct", "threshold", "note", "source"]].iloc[::-1], hide_index=True,
                     use_container_width=True,
                     column_config={"label": "Quarter",
                                    "big_ticket_pct": st.column_config.NumberColumn("Big-ticket YoY", format="%+.1f%%"),
                                    "threshold": "Threshold", "note": "Note",
                                    "source": st.column_config.LinkColumn("Source", display_text="Transcript")})
    with d4:
        st.dataframe(comps[["label", "comparable_sales_pct", "filed"]].iloc[::-1], hide_index=True,
                     use_container_width=True,
                     column_config={"label": "Quarter",
                                    "comparable_sales_pct": st.column_config.NumberColumn("Comparable sales", format="%+.1f%%"),
                                    "filed": st.column_config.DateColumn("Reported", format="MMM D, YYYY")})
    with d5:
        st.dataframe(gm[["date", "gross_margin_pct", "revenue", "gross_profit"]].sort_values("date", ascending=False),
                     hide_index=True, use_container_width=True,
                     column_config={"date": st.column_config.DateColumn("Quarter ended", format="MMM D, YYYY"),
                                    "revenue": st.column_config.NumberColumn("Net sales ($)", format="%,.0f"),
                                    "gross_profit": st.column_config.NumberColumn("Gross profit ($)", format="%,.0f"),
                                    "gross_margin_pct": st.column_config.NumberColumn("Gross margin", format="%.1f%%")})

    with d6:
        st.dataframe(
            retail.sort_values(["fiscal_year", "quarter", "company"], ascending=[False, False, True])[
                ["label", "company", "comp_pct", "transactions_pct", "ticket_pct", "transactions_m", "avg_ticket",
                 "note", "filed"]],
            hide_index=True, use_container_width=True,
            column_config={"company": "Company", "label": "Quarter",
                           "comp_pct": st.column_config.NumberColumn("Comps", format="%+.1f%%"),
                           "transactions_m": st.column_config.NumberColumn("Transactions (M)", format="%.1f"),
                           "transactions_pct": st.column_config.NumberColumn("Transactions YoY", format="%+.1f%%"),
                           "avg_ticket": st.column_config.NumberColumn("Avg ticket", format="$%.2f"),
                           "ticket_pct": st.column_config.NumberColumn("Ticket YoY", format="%+.1f%%"),
                           "note": "Note", "filed": st.column_config.DateColumn("Earnings date", format="MMM D, YYYY")})

    with d7:
        st.dataframe(online.sort_values(["fiscal_year", "quarter", "company"], ascending=[False, False, True])[
                         ["label", "company", "online_growth_pct", "online_share_pct", "note", "source"]],
                     hide_index=True, use_container_width=True,
                     column_config={"company": "Company", "label": "Quarter",
                                    "online_growth_pct": st.column_config.NumberColumn("Online growth YoY", format="%+.1f%%"),
                                    "online_share_pct": st.column_config.NumberColumn("Share of sales", format="%.1f%%"),
                                    "note": "Note", "source": st.column_config.LinkColumn("Source", display_text="Source")})

with tab_method:
    st.markdown(
        """
#### Sources and definitions

| Metric | Definition | Source | Refresh |
|---|---|---|---|
| Interest rates | 30-yr fixed mortgage (weekly), 10-yr Treasury and Fed Funds (monthly avg.) | FRED: Freddie Mac, Federal Reserve | Automatic |
| Housing turnover | (SF existing + SF new home sales, SAAR) ÷ total housing stock | FRED: NAR, Census Bureau | Automatic |
| Big-ticket transactions | YoY change in comparable transactions over $1,000 (over $900 before Q2 2018) | Home Depot earnings-call transcripts | Quarterly, manual |
| Comparable sales | YoY same-store sales growth | Home Depot earnings releases (SEC 8-K) | Quarterly, script |
| Gross margin | Gross profit ÷ net sales; Q4 = full year − Q1–Q3 | SEC EDGAR financial data | Automatic |
| Customer transactions, average ticket (Home Depot) | YoY change in total customer transactions and average ticket, retail stores only (excludes SRS and HD Supply) | Home Depot earnings releases (SEC 8-K) | Quarterly, script |
| Comparable sales (Lowe's) | YoY same-store sales growth | Lowe's earnings releases (SEC 8-K) | Quarterly, script |
| Online sales growth | YoY growth in sales placed online (websites and apps); Home Depot also reports online share of net sales | Home Depot 10-Q (Q1–Q3) and Q4 call transcripts; Lowe's earnings releases and call transcripts | Quarterly, manual |
| Customer transactions, average ticket (Lowe's) | Same, from the "Other Metrics" table; Q4 = full year − first nine months | Lowe's 10-Q and 10-K | Quarterly, script (10-Q arrives 2–5 weeks after earnings) |

The turnover definition comes from Home Depot's December 2025 Investor & Analyst Conference (slide 63),
which reported 2.9% turnover against a 50-year average of 4.4%.

#### Signal thresholds

| Metric | ▲ Tailwind | ● Neutral | ▼ Headwind |
|---|---|---|---|
| 30-yr mortgage rate | below 5.5% | 5.5% – 6.5% | 6.5% or higher |
| Housing turnover | 4.1% or higher (long-term avg.) | 3.5% – 4.1% | below 3.5% |
| Big-ticket transactions | positive | — | negative |
| Comparable sales | 2% or higher | 0% – 2% | negative |
| Gross margin (YoY change) | up more than 0.1 pts | between −0.3 and +0.1 pts | down more than 0.3 pts |

#### Caveats
- NAR licensing limits free single-family existing-home-sales data to the latest 12 months, so turnover history is short.
- Home Depot reported Q4 2019 big-ticket only as "up double digits" (no bar shown); 2020–2021 values were stated as approximate.
- Home Depot fiscal quarters end about a month after calendar quarters. Lowe's quarters end within a few days of Home Depot's, so the two line up.
- Transactions and ticket use *total* (not comparable-store) figures, the only ones both companies have reported since 2015. They track comparable figures closely.
- Online growth wording varies by quarter: some figures are "approximately", Lowe's sometimes reports online *comparable* sales, and Home Depot's FY2024 Q4 excludes the 14th week. Each row's note says which.
- Lowe's reports transactions in whole millions, so its YoY change is accurate to about ±0.5 pts.
- In Q1 FY2025 Lowe's stopped counting order changes as separate transactions and restated the prior year, so YoY changes stay like-for-like.
- Left off the transaction and ticket charts: 14-week quarters and the quarters compared against them (Home Depot Q4 FY2018–19 and FY2024–25; Lowe's Q4 FY2017–18 and FY2022–23), and Lowe's FY2023 after the sale of its Canadian stores.
"""
    )
