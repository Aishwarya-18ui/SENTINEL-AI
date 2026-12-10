"""SENTINEL AI — Autonomous IT Incident Triage & Runbook Execution Command Center."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
import sys
import time

import altair as alt
import pandas as pd
import streamlit as st

FRONTEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = FRONTEND_DIR.parent
for p in (str(FRONTEND_DIR), str(PROJECT_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from agent.tools import TOOL_REGISTRY
from components.incident_table import render_incident_table
from components.metrics import render_metrics
from components.sidebar import THEMES, render_top_nav
from services.analytics import (
    build_incident_context_and_options,
    compute_incident_trend,
    filter_incidents,
)
from services.client import BackendAPIError, SentinelClient
from services.process_monitor import (
    get_host_telemetry,
    get_running_processes,
    get_sqlite_process_stats,
)


# ---------------------------------------------------------
# PAGE CONFIGURATION
# ---------------------------------------------------------

st.set_page_config(
    page_title="SENTINEL AI | Operations Command Center",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="collapsed",
)


# ---------------------------------------------------------
# SESSION STATE & CLIENT
# ---------------------------------------------------------

def initialize_state() -> None:
    defaults = {
        "incidents": [
            {
                "ID": "INC-4589",
                "Title": "Payment API 5xx regression after v2.14.0 deploy",
                "Service": "payment-api",
                "Category": "Deployment",
                "Priority": "Critical",
                "Status": "OPEN",
                "Runbook": "RB-009",
                "Created": "Sample (09:45 AM)",
                "Description": "5xx error rate spiked to 18.7% immediately after v2.14.0 release.",
                "RootCause": "Bad deployment regression in payment-api v2.14.0",
                "is_sample": True,
            },
            {
                "ID": "INC-4588",
                "Title": "PostgreSQL connection pool exhaustion",
                "Service": "postgres-primary",
                "Category": "Database",
                "Priority": "Critical",
                "Status": "OPEN",
                "Runbook": "RB-002",
                "Created": "Sample (10:15 AM)",
                "Description": "FATAL: sorry, too many clients already (198/200 active).",
                "RootCause": "Idle-in-transaction connections saturating pool",
                "is_sample": True,
            },
            {
                "ID": "INC-4587",
                "Title": "Redis Out-of-Memory eviction storm",
                "Service": "redis-cache",
                "Category": "Cache",
                "Priority": "High",
                "Status": "OPEN",
                "Runbook": "RB-001",
                "Created": "Sample (10:30 AM)",
                "Description": "OOM command not allowed when used memory > 'maxmemory' (96.4%).",
                "RootCause": "Expired keys accumulating faster than active sweep",
                "is_sample": True,
            },
        ],
        "logs": [
            {
                "time": "10:30 AM",
                "type": "Detection",
                "message": "Redis OOM alert ingested for redis-cache (memory_pct=96.4%).",
            },
            {
                "time": "10:15 AM",
                "type": "Detection",
                "message": "PostgreSQL pool saturation detected (198/200 connections).",
            },
            {
                "time": "09:45 AM",
                "type": "Detection",
                "message": "Payment API 5xx spike detected after v2.14.0 rollout.",
            },
        ],
        "counter": 4590,
        "last_exec_result": None,
        "last_pipeline_trace": [],
        "last_approval_feedback": None,
        "nav_page": "Command Center",
        "selected_infra_service": None,
        "last_health_check": None,
        "agent_tool_filter": "ALL",
        "audit_event_filter": "ALL",
        "theme_choice": "Deep Ocean",
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


initialize_state()
client = SentinelClient(st.session_state)
pending_approvals = client.get_pending_approvals()


# ---------------------------------------------------------
# THEME & GLOBAL CSS (INJECTED BEFORE TOP NAV)
# ---------------------------------------------------------

theme_name = st.session_state.get("theme_choice", "Deep Ocean")
if theme_name not in THEMES:
    theme_name = "Deep Ocean"
C = THEMES[theme_name]
alt.theme.enable("none")


# ---------------------------------------------------------
# GLOBAL CSS
# ---------------------------------------------------------

st.markdown(
    f"""
    <!-- theme:{theme_name} -->
    <style>
    @import url('https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=Inter:wght@400;500;600;700&family=Outfit:wght@500;600;700;800&display=swap');

    :root {{
        --bg: {C["bg"]};
        --sidebar: {C["sidebar"]};
        --card: {C["card"]};
        --card2: {C["card2"]};
        --text: {C["text"]};
        --muted: {C["muted"]};
        --border: {C["border"]};
        --accent: {C["accent"]};
        --accent-soft: {C["accent_soft"]};
        --success: {C["success"]};
        --warning: {C["warning"]};
        --danger: {C["danger"]};
    }}

    html, body, [class*="css"] {{
        font-family: 'Inter', sans-serif;
    }}

    .stApp,
    [data-testid="stAppViewContainer"],
    [data-testid="stMain"] {{
        background: {C["bg"]} !important;
        color: {C["text"]} !important;
    }}

    [data-testid="stVerticalBlockBorderWrapper"] {{
        background: {C["card"]} !important;
        border: 1px solid {C["border"]} !important;
        border-radius: 14px !important;
        box-shadow: 0 2px 8px rgba(15, 23, 42, 0.06);
    }}

    .block-container {{
        padding-top: 1.25rem;
        padding-bottom: 2.5rem;
        max-width: 1380px;
    }}

    [data-testid="stHeader"] {{
        background: transparent;
        height: 0.5rem;
    }}

    [data-testid="stSidebar"], [data-testid="collapsedControl"] {{
        display: none !important;
    }}

    .top-brand-area {{
        display: flex;
        align-items: center;
        gap: 12px;
        padding: 2px 0;
    }}

    .top-status-pill {{
        display: inline-flex;
        align-items: center;
        justify-content: center;
        gap: 6px;
        padding: 4px 10px;
        border-radius: 999px;
        border: 1px solid var(--border);
        background: transparent;
        font-size: 10.5px;
        font-weight: 600;
        width: fit-content;
        margin-left: auto;
        white-space: nowrap;
    }}

    .brand-area {{
        display: flex;
        align-items: center;
        gap: 12px;
        padding: 12px 4px 22px;
    }}

    .brand-mark {{
        width: 42px;
        height: 42px;
        border-radius: 12px;
        display: flex;
        align-items: center;
        justify-content: center;
        background: var(--accent-soft);
        color: var(--accent);
        font-family: 'Outfit', sans-serif;
        font-size: 22px;
        font-weight: 800;
        border: 1px solid var(--border);
        flex-shrink: 0;
    }}

    .brand-name {{
        font-family: 'Outfit', sans-serif;
        font-size: 18px;
        font-weight: 800;
        letter-spacing: .6px;
        color: var(--text);
        line-height: 1.1;
    }}

    .brand-caption {{
        font-size: 9px;
        font-weight: 600;
        letter-spacing: 1.3px;
        color: var(--muted);
        margin-top: 3px;
    }}

    .sidebar-label {{
        font-size: 10px;
        font-weight: 700;
        letter-spacing: 1.3px;
        color: var(--muted);
        margin: 18px 0 8px 4px;
    }}

    .sidebar-bottom {{
        border-top: 1px solid var(--border);
        margin-top: 28px;
        padding-top: 16px;
    }}

    .online-indicator {{
        color: var(--success);
        font-size: 11px;
        font-weight: 600;
        display: flex;
        align-items: center;
        gap: 8px;
    }}

    .online-dot {{
        height: 8px;
        width: 8px;
        border-radius: 50%;
        background: var(--success);
        display: inline-block;
        flex-shrink: 0;
    }}

    .sidebar-version {{
        color: var(--muted);
        font-size: 9px;
        letter-spacing: 1px;
        margin-top: 10px;
    }}

    h1, h2, h3, h4 {{
        font-family: 'Outfit', sans-serif !important;
        color: var(--text) !important;
        font-weight: 700 !important;
        letter-spacing: -.3px;
    }}

    .page-eyebrow {{
        color: var(--accent);
        font-size: 10px;
        font-weight: 700;
        letter-spacing: 1.7px;
        margin-bottom: 6px;
        text-transform: uppercase;
    }}

    .page-title {{
        font-family: 'Outfit', sans-serif;
        font-size: 32px;
        font-weight: 700;
        letter-spacing: -.8px;
        color: var(--text);
        line-height: 1.15;
        margin-bottom: 6px;
    }}

    .page-subtitle {{
        color: var(--muted);
        font-size: 13px;
        margin-bottom: 22px;
    }}

    .section-heading {{
        font-family: 'Outfit', sans-serif;
        font-size: 17px;
        font-weight: 650;
        color: var(--text);
        margin: 22px 0 10px;
    }}

    .section-caption {{
        color: var(--muted);
        font-size: 12px;
        margin-top: -6px;
        margin-bottom: 12px;
    }}

    [data-testid="stMetric"] {{
        background: var(--card);
        border: 1px solid var(--border);
        border-radius: 14px;
        padding: 16px 18px;
        box-shadow: 0 4px 14px rgba(0,0,0,.05);
        transition: transform .18s ease, border-color .18s ease;
    }}

    [data-testid="stMetric"]:hover {{
        transform: translateY(-2px);
        border-color: var(--accent);
    }}

    [data-testid="stMetricLabel"] {{
        color: var(--muted) !important;
        font-size: 11px !important;
        font-weight: 650 !important;
        letter-spacing: .6px;
    }}

    [data-testid="stMetricValue"] {{
        color: var(--text) !important;
        font-family: 'Outfit', sans-serif !important;
        font-size: 28px !important;
        font-weight: 700 !important;
        font-variant-numeric: tabular-nums;
    }}

    [data-testid="stMetricDelta"] {{
        font-size: 11px !important;
        color: var(--muted) !important;
    }}

    .announcement {{
        background: var(--accent-soft);
        border: 1px solid var(--border);
        border-left: 4px solid var(--accent);
        border-radius: 12px;
        padding: 13px 16px;
        color: var(--text);
        font-size: 13px;
        margin: 18px 0 20px;
    }}

    .content-card {{
        background: var(--card);
        border: 1px solid var(--border);
        border-radius: 14px;
        padding: 15px 16px;
        margin-bottom: 10px;
        transition: transform .18s ease, border-color .18s ease;
    }}

    .content-card:hover {{
        transform: translateY(-2px);
        border-color: var(--accent);
    }}

    .infra-card {{
        background: var(--card);
        border: 1px solid var(--border);
        border-radius: 13px;
        padding: 13px 14px;
        min-height: 104px;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
        margin-bottom: 10px;
        transition: border-color .18s ease, transform .18s ease;
    }}

    .infra-card:hover {{
        border-color: var(--accent);
        transform: translateY(-2px);
    }}

    .infra-service {{
        font-family: 'DM Mono', monospace;
        font-size: 12px;
        font-weight: 500;
        color: var(--text);
        word-break: break-word;
    }}

    .infra-metric {{
        font-size: 11px;
        color: var(--muted);
        margin-top: 4px;
    }}

    .badge {{
        display: inline-block;
        padding: 2px 8px;
        border-radius: 999px;
        font-size: 10px;
        font-weight: 700;
        letter-spacing: .5px;
        text-transform: uppercase;
        width: fit-content;
    }}

    .badge-healthy {{
        background: rgba(83, 198, 160, 0.16);
        color: var(--success);
        border: 1px solid var(--success);
    }}

    .badge-degraded {{
        background: rgba(232, 184, 109, 0.16);
        color: var(--warning);
        border: 1px solid var(--warning);
    }}

    .badge-critical {{
        background: rgba(228, 127, 136, 0.18);
        color: var(--danger);
        border: 1px solid var(--danger);
    }}

    .badge-info {{
        background: var(--accent-soft);
        color: var(--accent);
        border: 1px solid var(--accent);
    }}

    .card-title {{
        font-family: 'Outfit', sans-serif;
        font-size: 14px;
        font-weight: 650;
        color: var(--text);
        margin-top: 2px;
    }}

    .incident-id {{
        font-family: 'DM Mono', monospace;
        color: var(--accent);
        font-size: 11px;
        font-weight: 500;
    }}

    .event-time {{
        font-family: 'DM Mono', monospace;
        color: var(--muted);
        font-size: 10px;
        margin-top: 4px;
    }}

    .stButton > button {{
        border-radius: 10px;
        font-weight: 650;
        min-height: 38px;
        transition: all .22s cubic-bezier(.4, 0, .2, 1);
    }}

    .stButton > button[kind="primary"] {{
        background: var(--accent) !important;
        color: {C["button_text"]} !important;
        border: 1px solid var(--accent) !important;
        box-shadow: 0 4px 14px var(--accent-soft);
    }}

    .stButton > button[kind="primary"] p,
    .stButton > button[kind="primary"] span {{
        color: {C["button_text"]} !important;
    }}

    .stButton > button[kind="secondary"] {{
        background: var(--card2) !important;
        color: var(--text) !important;
        border: 1px solid var(--border) !important;
    }}

    .stButton > button[kind="secondary"] p,
    .stButton > button[kind="secondary"] span {{
        color: var(--text) !important;
    }}

    .stButton > button:hover {{
        transform: translateY(-1px);
        border-color: var(--accent) !important;
        box-shadow: 0 0 0 3px var(--accent-soft);
    }}

    input, textarea, [data-baseweb="select"] > div {{
        background: var(--card) !important;
        color: var(--text) !important;
        border-color: var(--border) !important;
        border-radius: 9px !important;
    }}

    input::placeholder, textarea::placeholder {{
        color: var(--muted) !important;
        opacity: 0.9 !important;
    }}

    [data-baseweb="select"] span,
    [data-baseweb="select"] input,
    [data-baseweb="select"] svg {{
        color: var(--text) !important;
        fill: var(--text) !important;
    }}

    [data-baseweb="popover"],
    [data-baseweb="menu"],
    [role="listbox"],
    [role="option"] {{
        background: var(--card) !important;
        color: var(--text) !important;
    }}

    [role="option"]:hover,
    [aria-selected="true"][role="option"] {{
        background: var(--accent-soft) !important;
        color: var(--text) !important;
    }}

    input:focus, textarea:focus {{
        border-color: var(--accent) !important;
        box-shadow: 0 0 0 2px var(--accent-soft) !important;
    }}

    .stMarkdown, .stMarkdown p, .stMarkdown li,
    [data-testid="stWidgetLabel"] p,
    [data-testid="stExpander"] summary,
    [data-testid="stExpander"] summary p {{
        color: var(--text) !important;
    }}

    [data-testid="stCaptionContainer"],
    [data-testid="stCaptionContainer"] p {{
        color: var(--muted) !important;
    }}

    code {{
        background: var(--card2) !important;
        color: var(--text) !important;
        border: 1px solid var(--border);
        border-radius: 5px;
        padding: 1px 5px;
    }}

    [data-testid="stCode"], [data-testid="stCode"] pre {{
        background: var(--card2) !important;
        color: var(--text) !important;
        border: 1px solid var(--border) !important;
        border-radius: 9px !important;
    }}

    [data-testid="stAlert"] p, [data-testid="stAlert"] div {{
        color: var(--text) !important;
    }}

    [data-testid="stDataFrame"] {{
        border: 1px solid var(--border);
        border-radius: 12px;
        overflow: hidden;
    }}

    [data-testid="stExpander"] {{
        background: var(--card) !important;
        border: 1px solid var(--border) !important;
        border-radius: 12px !important;
        overflow: hidden;
    }}

    [data-testid="stExpander"] details,
    [data-testid="stExpander"] summary,
    [data-testid="stExpander"] summary:focus,
    [data-testid="stExpander"] summary:focus-visible,
    [data-testid="stExpander"] details[open] > summary {{
        background: var(--card) !important;
        color: var(--text) !important;
    }}

    [data-testid="stExpander"] summary:hover,
    [data-testid="stExpander"] details[open] > summary:hover {{
        background: var(--card2) !important;
        color: var(--text) !important;
    }}

    [data-testid="stExpander"] svg {{
        fill: var(--text) !important;
        color: var(--text) !important;
    }}

    [data-testid="stForm"] {{
        background: var(--card);
        border: 1px solid var(--border);
        border-radius: 13px;
        padding: 16px;
    }}

    [data-testid="stRadio"] label, [data-testid="stCheckbox"] label {{
        color: var(--text) !important;
    }}

    hr {{
        border-color: var(--border);
    }}

    footer, #MainMenu {{
        visibility: hidden;
    }}
    </style>
    """,
    unsafe_allow_html=True,
)


def _handle_top_reset() -> None:
    try:
        client.reset_demo()
        st.toast("Infrastructure & approval state reset to incident baseline.")
        st.rerun()
    except BackendAPIError as exc:
        st.error(str(exc))


page, theme_name, C = render_top_nav(
    backend_online=client.backend_online,
    pending_count=len(pending_approvals),
    on_reset=_handle_top_reset,
)


# ---------------------------------------------------------
# SHARED UI HELPERS
# ---------------------------------------------------------

def header(eyebrow: str, title: str, subtitle: str) -> None:
    st.markdown(
        f"""
        <div class="page-eyebrow">{eyebrow}</div>
        <div class="page-title">{title}</div>
        <div class="page-subtitle">{subtitle}</div>
        """,
        unsafe_allow_html=True,
    )


def section(title: str, caption: str | None = None) -> None:
    st.markdown(f'<div class="section-heading">{title}</div>', unsafe_allow_html=True)
    if caption:
        st.markdown(f'<div class="section-caption">{caption}</div>', unsafe_allow_html=True)


def render_pipeline_trace(trace: list[dict] | None) -> None:
    """Render step-by-step live execution trace showing where each pipeline stage ran."""
    if not trace:
        st.info("Trigger an incident or run a tool to see the live step-by-step execution trace.")
        return
    total_ms = round(sum(float(step.get("Duration (ms)", 0.0)) for step in trace), 2)
    runtime = trace[0].get("Runtime", "Local Python Runtime")
    pid = trace[0].get("PID", "—")
    st.caption(
        f"Runtime: **{runtime}** · Process PID: `{pid}` · Total measured execution: **{total_ms} ms**"
    )
    st.dataframe(pd.DataFrame(trace), width="stretch", hide_index=True)


def _run_incident_with_live_status(
    title: str,
    description: str,
    service: str | None,
    severity: str,
    auto_execute: bool,
) -> dict:
    """Stream each pipeline stage live in an st.status box while executing."""
    with st.status("Executing SENTINEL-AI Pipeline in real time...", expanded=True) as live_status:
        def _on_step(step: dict) -> None:
            st.markdown(
                f"**{step['Stage']}** · `{step['Module']}` · "
                f"PID `{step['PID']}` · **{step['Duration (ms)']} ms** → `{step['Status']}`  \n"
                f"<span style='color:var(--muted); font-size:12px;'>{step['Output']}</span>",
                unsafe_allow_html=True,
            )
            time.sleep(0.25)

        outcome = client.create_and_triage_incident(
            title=title,
            description=description,
            service=service,
            severity=severity,
            auto_execute=auto_execute,
            on_step=_on_step,
        )
        live_status.update(
            label=f"Pipeline complete for {outcome['ticket']['ID']} ({outcome['ticket']['Status']})",
            state="complete",
        )
    return outcome


def status_badge(status: str) -> str:
    upper = str(status).upper()
    if upper in {"HEALTHY", "RESOLVED", "EXECUTED", "APPROVED", "LOW"}:
        cls = "badge-healthy"
    elif upper in {"DEGRADED", "AWAITING_APPROVAL", "PENDING", "MEDIUM", "INVESTIGATING"}:
        cls = "badge-degraded"
    elif upper in {"CRITICAL", "CRASHLOOP", "REJECTED", "FAILED", "HIGH", "ESCALATED"}:
        cls = "badge-critical"
    else:
        cls = "badge-info"
    return f'<span class="badge {cls}">{upper}</span>'


def primary_service_metric(metrics: dict) -> str:
    if "memory_pct" in metrics:
        return f"Memory: {metrics['memory_pct']}%"
    if "disk_used_pct" in metrics:
        return f"Disk: {metrics['disk_used_pct']}%"
    if "connections_active" in metrics:
        return f"Conns: {metrics['connections_active']}/{metrics.get('connections_max', 200)}"
    if "error_rate_5xx" in metrics:
        return f"5xx: {metrics['error_rate_5xx']}%"
    if "cert_days_remaining" in metrics:
        return f"Cert: {metrics['cert_days_remaining']}d left"
    if "consumer_lag" in metrics:
        return f"Lag: {metrics['consumer_lag']} msgs"
    if "p99_latency_ms" in metrics:
        return f"p99: {metrics['p99_latency_ms']}ms"
    if "dns_error_rate" in metrics:
        return f"DNS err: {metrics['dns_error_rate']}%"
    return f"CPU: {metrics.get('cpu_pct', 'n/a')}%"


def style_chart(chart: alt.Chart) -> alt.Chart:
    return (
        chart.configure(background="transparent")
        .configure_view(strokeWidth=0)
        .configure_title(color=C["text"], fontSize=13)
        .configure_axis(
            labelColor=C["text"],
            titleColor=C["text"],
            gridColor=C["border"],
            domainColor=C["border"],
            tickColor=C["border"],
            labelFontSize=11,
            titleFontSize=11,
        )
        .configure_legend(
            labelColor=C["text"],
            titleColor=C["text"],
            labelFontSize=11,
        )
    )


# ---------------------------------------------------------
# CHARTS (BALANCED 2x2 GRID)
# ---------------------------------------------------------

def render_trend_chart(incidents: list[dict]) -> None:
    rows = compute_incident_trend(incidents)
    if not rows:
        st.info("No timestamped incident history yet. Create or trigger an incident to plot real trends.")
        return

    df = pd.DataFrame(rows)
    days = list(dict.fromkeys(r["Day"] for r in rows))

    chart = (
        alt.Chart(df)
        .mark_area(line={"size": 2.2}, opacity=0.18, point=True)
        .encode(
            x=alt.X("Day:N", sort=days, title=None),
            y=alt.Y("Count:Q", title=None, axis=alt.Axis(tickMinStep=1, format="d")),
            color=alt.Color(
                "Type:N",
                scale=alt.Scale(domain=["Opened", "Resolved"], range=[C["accent"], C["success"]]),
                legend=alt.Legend(orient="top", title=None),
            ),
            tooltip=["Day", "Type", "Count"],
        )
        .properties(height=230)
    )
    st.altair_chart(style_chart(chart), width="stretch")


def render_priority_donut(incidents: list[dict]) -> None:
    order = ["Critical", "High", "Medium", "Low"]
    counts = pd.DataFrame(
        [{"Severity": s, "Count": sum(1 for i in incidents if i["Priority"] == s)} for s in order]
    )
    counts = counts[counts["Count"] > 0]
    if counts.empty:
        st.info("No severity data available.")
        return

    chart = (
        alt.Chart(counts)
        .mark_arc(innerRadius=54, outerRadius=86, cornerRadius=4)
        .encode(
            theta=alt.Theta("Count:Q"),
            color=alt.Color(
                "Severity:N",
                scale=alt.Scale(
                    domain=order,
                    range=[C["danger"], C["warning"], C["accent"], C["success"]],
                ),
                legend=alt.Legend(orient="right", title=None),
            ),
            tooltip=["Severity", "Count"],
        )
        .properties(height=230)
    )
    st.altair_chart(style_chart(chart), width="stretch")


def render_category_bar(incidents: list[dict]) -> None:
    df = pd.DataFrame(incidents)
    if df.empty or "Category" not in df.columns:
        st.info("No category data available.")
        return

    grouped = df.groupby("Category").size().reset_index(name="Count")
    chart = (
        alt.Chart(grouped)
        .mark_bar(cornerRadiusTopRight=6, cornerRadiusBottomRight=6, size=20)
        .encode(
            x=alt.X("Count:Q", title=None, axis=alt.Axis(tickMinStep=1, format="d")),
            y=alt.Y("Category:N", sort="-x", title=None),
            color=alt.value(C["accent"]),
            tooltip=["Category", "Count"],
        )
        .properties(height=230)
    )
    st.altair_chart(style_chart(chart), width="stretch")


def render_status_donut(incidents: list[dict]) -> None:
    df = pd.DataFrame(incidents)
    if df.empty or "Status" not in df.columns:
        st.info("No status data available.")
        return

    grouped = df.groupby("Status").size().reset_index(name="Count")
    chart = (
        alt.Chart(grouped)
        .mark_arc(innerRadius=54, outerRadius=86, cornerRadius=4, stroke=C["card"], strokeWidth=2)
        .encode(
            theta=alt.Theta("Count:Q"),
            color=alt.Color(
                "Status:N",
                scale=alt.Scale(
                    domain=[
                        "OPEN",
                        "IN_PROGRESS",
                        "AWAITING_APPROVAL",
                        "RESOLVED",
                        "REJECTED",
                        "FAILED",
                        "INVESTIGATING",
                        "ESCALATED",
                    ],
                    range=[
                        "#3B82F6",  # OPEN - Vivid Blue
                        "#8B5CF6",  # IN_PROGRESS - Violet
                        "#F59E0B",  # AWAITING_APPROVAL - Amber
                        "#10B981",  # RESOLVED - Emerald
                        "#EF4444",  # REJECTED - Crimson
                        "#991B1B",  # FAILED - Dark Red
                        "#06B6D4",  # INVESTIGATING - Cyan
                        "#EC4899",  # ESCALATED - Magenta
                    ],
                ),
                legend=alt.Legend(orient="right", title=None),
            ),
            tooltip=["Status", "Count"],
        )
        .properties(height=230)
    )
    st.altair_chart(style_chart(chart), width="stretch")


# ---------------------------------------------------------
# PAGES
# ---------------------------------------------------------

def show_command_center() -> None:
    header(
        "OPERATIONS / OVERVIEW",
        "SENTINEL AI Command Center",
        "Real-time incident triage, RAG runbook matching, and autonomous remediation status.",
    )

    if client.last_error:
        st.error(client.last_error)

    incidents = client.get_tickets()
    infra = client.get_infra()
    healthy_services = sum(1 for s in infra.values() if s.get("status") == "HEALTHY")
    resolved_count = sum(1 for item in incidents if item["Status"] == "RESOLVED")
    awaiting_count = len(pending_approvals)

    render_metrics(
        [
            {"label": "TOTAL INCIDENTS", "value": len(incidents), "delta": "Tracked tickets"},
            {"label": "AWAITING APPROVAL", "value": awaiting_count, "delta": "High-risk gate"},
            {"label": "RESOLVED", "value": resolved_count, "delta": "Verified recovery"},
            {
                "label": "HEALTHY SERVICES",
                "value": f"{healthy_services}/{len(infra)}",
                "delta": "INFRA_STATE",
            },
        ]
    )

    k1, k2, k3, k4 = st.columns(4, gap="medium")
    with k1:
        if st.button("View All Incidents →", key="kpi_all_inc", width="stretch"):
            st.session_state["filter_status"] = "All"
            st.session_state["nav_page"] = "Incidents"
            st.rerun()
    with k2:
        if st.button("Review Approvals →", key="kpi_approvals", width="stretch"):
            st.session_state["nav_page"] = "Audit & Approvals"
            st.rerun()
    with k3:
        if st.button("Filter Resolved →", key="kpi_resolved", width="stretch"):
            st.session_state["filter_status"] = "RESOLVED"
            st.session_state["nav_page"] = "Incidents"
            st.rerun()
    with k4:
        if st.button("Inspect Tools & Health →", key="kpi_tools", width="stretch"):
            st.session_state["nav_page"] = "Agent Monitor"
            st.rerun()

    host_stats = get_host_telemetry()
    db_stats = get_sqlite_process_stats()
    runtime_label = (
        f"FastAPI Backend ({client.base_url})"
        if client.backend_online
        else f"Local Python Runtime (PID {host_stats['current_pid']})"
    )
    db_summary = (
        f"SQLite {db_stats['size_kb']} KB ({sum(db_stats['tables'].values())} rows)"
        if db_stats["exists"]
        else "In-Memory Session Store"
    )

    st.markdown(
        f"""
        <div class="announcement">
            <strong>● Live Autonomous SRE Pipeline — Running on {runtime_label} · {db_summary}</strong><br/>
            <span style="color:var(--muted); font-size:12px;">
                <strong>1.</strong> Alert Ingested &nbsp;→&nbsp;
                <strong>2.</strong> AI Triage &amp; Hybrid RAG ({len(client.get_runbooks())} Runbooks) &nbsp;→&nbsp;
                <strong>3.</strong> Risk Gate (LOW/MED auto-run · HIGH/UNKNOWN pause) &nbsp;→&nbsp;
                <strong>4.</strong> SafeExecutor &amp; Metric Verification &nbsp;→&nbsp;
                <strong>5.</strong> Immutable Audit Log
                &nbsp;|&nbsp; Host RAM: {host_stats['memory_pct']}% · Disk: {host_stats['disk_pct']}%
            </span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with st.expander("How SENTINEL AI works (30-second walkthrough)", expanded=False):
        st.markdown(
            """
            1. **Auto-Remediation (`LOW`/`MEDIUM` Risk):** Open **Incidents** and click **Redis OOM (LOW)**.
               RAG matches `RB-001`, `SafeExecutor` purges expired keys, and `verify_remediation()` confirms `redis-cache` is `HEALTHY`.
            2. **Human-in-the-Loop Gate (`HIGH` Risk):** Click **Payment Rollback (HIGH)**.
               RAG matches `RB-009` (`rollback_deployment`), which pauses at `AWAITING_APPROVAL` with a SHA-256 `plan_hash`.
            3. **Approve & Verify:** Open **Audit & Approvals**, inspect the exact parameters & `plan_hash`, and click **Approve & Execute** to recover `payment-api` and record the immutable audit event.
            """
        )

    # Balanced 2x2 Analytics Grid
    r1_left, r1_right = st.columns([1.35, 1], gap="medium")
    with r1_left:
        with st.container(border=True):
            section("Incident activity", "Real incident counts grouped by stored ISO timestamp")
            render_trend_chart(incidents)
    with r1_right:
        with st.container(border=True):
            section("Severity distribution", "Active ticket breakdown by severity")
            render_priority_donut(incidents)

    r2_left, r2_right = st.columns(2, gap="medium")
    with r2_left:
        with st.container(border=True):
            section("Incidents by category", "Distribution across infrastructure domains")
            render_category_bar(incidents)
    with r2_right:
        with st.container(border=True):
            section("Ticket status", "Current lifecycle stage across all tickets")
            render_status_donut(incidents)

    # Live Infrastructure Health Grid (10 services in 2 neat rows of 5)
    with st.container(border=True):
        section("Live infrastructure telemetry", "Click Inspect on any service card to view live metrics or trigger diagnostics.")
        service_items = list(infra.items())
        for row_start in range(0, len(service_items), 5):
            cols = st.columns(5, gap="small")
            for col, (svc_name, metrics) in zip(cols, service_items[row_start : row_start + 5]):
                with col:
                    st.markdown(
                        f"""
                        <div class="infra-card">
                            <div>
                                <div class="infra-service">{svc_name}</div>
                                <div class="infra-metric">{primary_service_metric(metrics)}</div>
                            </div>
                            <div style="margin-top:8px;">{status_badge(metrics.get("status", "UNKNOWN"))}</div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                    if st.button("Inspect", key=f"inspect_svc_{svc_name}", width="stretch"):
                        st.session_state["selected_infra_service"] = svc_name
                        st.rerun()

    selected_svc = st.session_state.get("selected_infra_service")
    if selected_svc and selected_svc in infra:
        svc_metrics = infra[selected_svc]
        with st.container(border=True):
            s_top1, s_top2 = st.columns([4, 1])
            s_top1.markdown(
                f"### Service Inspector: `{selected_svc}` &nbsp; {status_badge(svc_metrics.get('status', 'UNKNOWN'))}",
                unsafe_allow_html=True,
            )
            if s_top2.button("Close", key="close_svc_inspector", width="stretch"):
                st.session_state["selected_infra_service"] = None
                st.rerun()

            if svc_metrics.get("error_message"):
                st.error(svc_metrics["error_message"])
            st.json(svc_metrics)

            sa, sb = st.columns(2, gap="small")
            with sa:
                if st.button(f"Run Health Check ({selected_svc})", key="svc_health_btn", width="stretch"):
                    try:
                        res = client.run_tool("check_service_health", {"service": selected_svc})
                        st.session_state.last_exec_result = res
                        st.session_state.last_pipeline_trace = res.get("pipeline_trace", [])
                        st.session_state["last_health_check"] = res
                    except BackendAPIError as exc:
                        st.error(str(exc))
            with sb:
                if st.button(f"Triage & Remediate ({selected_svc})", key="svc_triage_btn", width="stretch"):
                    try:
                        err_desc = svc_metrics.get("error_message") or f"Service degradation on {selected_svc}"
                        out = client.create_and_triage_incident(
                            title=f"{selected_svc} incident",
                            description=err_desc,
                            service=selected_svc,
                            severity="HIGH",
                            auto_execute=True,
                        )
                        st.session_state.last_exec_result = out.get("execution")
                        st.session_state.last_pipeline_trace = out.get("trace", [])
                        st.session_state["nav_page"] = "Incidents"
                        st.rerun()
                    except BackendAPIError as exc:
                        st.error(str(exc))

            hc = st.session_state.get("last_health_check")
            if hc and (hc.get("params") or {}).get("service") == selected_svc:
                tr = hc.get("tool_result") or {}
                snap = tr.get("metrics") or svc_metrics
                hc_status = snap.get("status", "UNKNOWN")
                if hc_status == "HEALTHY":
                    st.success(f"**Diagnostic Result:** {tr.get('message', 'Service is HEALTHY.')}")
                else:
                    st.warning(
                        f"**Diagnostic Result:** {tr.get('message', f'{selected_svc} is {hc_status}.')} "
                        f"Click **Triage & Remediate ({selected_svc})** to match a runbook and fix it."
                    )
                if snap.get("recent_logs"):
                    st.markdown("**Recent Pod / Service Logs:**")
                    st.code("\n".join(snap["recent_logs"]), language="text")

    bottom_left, bottom_right = st.columns([1.4, 1], gap="medium")
    with bottom_left:
        with st.container(border=True):
            section("Live incident queue", "Click any row to inspect & remediate that ticket.")
            clicked_cc = render_incident_table(incidents[:6], key="cc_incident_table")
            if clicked_cc:
                st.session_state["selected_ticket_id"] = clicked_cc
                st.session_state["nav_page"] = "Incidents"
                st.rerun()
    with bottom_right:
        with st.container(border=True):
            section("Recent agent activity", "Latest triage, execution, and approval events.")
            if st.session_state.logs:
                for log in st.session_state.logs[:4]:
                    st.markdown(
                        f"""
                        <div class="content-card">
                            <div class="incident-id">{log["type"]}</div>
                            <div class="card-title">{log["message"]}</div>
                            <div class="event-time">{log["time"]}</div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
            else:
                st.info("No recent agent activity.")


def _clear_incident_filters() -> None:
    st.session_state["filter_search"] = ""
    st.session_state["filter_status"] = "All"
    st.session_state["filter_severity"] = "All"


def show_incidents() -> None:
    header(
        "OPERATIONS / INCIDENTS",
        "Incident Triage & Execution",
        "Trigger demo alerts or submit custom incidents to run RAG runbook matching and safe remediation.",
    )

    # One-click realistic incident presets
    section("Quick-trigger demo alerts", "Simulate real production alerts end-to-end with one click.")
    presets = [
        (
            "Redis OOM (LOW)",
            "Redis OOM command not allowed",
            "OOM command not allowed when used memory > 'maxmemory' on redis-cache",
            "redis-cache",
            "HIGH",
        ),
        (
            "Postgres Pool (MEDIUM)",
            "PostgreSQL connection pool exhausted",
            "FATAL: sorry, too many clients already on postgres-primary",
            "postgres-primary",
            "CRITICAL",
        ),
        (
            "Payment Rollback (HIGH)",
            "Payment API 5xx regression v2.14.0",
            "5xx error rate spiked to 18.7% immediately after v2.14.0 deployment",
            "payment-api",
            "CRITICAL",
        ),
        (
            "CoreDNS Failure (LOW)",
            "Internal DNS resolution failure",
            "Temporary failure in name resolution EAI_AGAIN and NXDOMAIN in coredns",
            "coredns",
            "HIGH",
        ),
    ]
    p_cols = st.columns(len(presets), gap="small")
    for col, (label, title, desc, svc, sev) in zip(p_cols, presets):
        with col:
            if st.button(label, width="stretch", key=f"preset_{svc}"):
                try:
                    outcome = _run_incident_with_live_status(
                        title=title,
                        description=desc,
                        service=svc,
                        severity=sev,
                        auto_execute=True,
                    )
                    st.session_state.last_exec_result = outcome.get("execution")
                    st.session_state.last_pipeline_trace = outcome.get("trace", [])
                    st.session_state["selected_ticket_id"] = outcome["ticket"]["ID"]
                    st.rerun()
                except BackendAPIError as exc:
                    st.error(str(exc))

    if st.session_state.get("last_exec_result"):
        exec_res = st.session_state.last_exec_result
        status = exec_res.get("status", "EXECUTED")
        verification = exec_res.get("verification") or {}
        if status == "EXECUTED":
            st.success(
                f"**Auto-remediated via `{exec_res.get('tool')}`** "
                f"(Risk: `{exec_res.get('risk_level', 'LOW')}`) — "
                f"Post-remediation verification passed: `{verification.get('verified', True)}`"
            )
            if verification.get("checks_passed"):
                st.caption("Verified checks: " + " · ".join(verification["checks_passed"]))
        elif status == "AWAITING_APPROVAL":
            apr = exec_res.get("approval") or {}
            st.warning(
                f"**Human-in-the-Loop Gate Triggered:** `{exec_res.get('tool')}` paused at "
                f"`AWAITING_APPROVAL` (`{apr.get('approval_id')}`, `plan_hash={apr.get('plan_hash', 'n/a')}`). "
                f"Review and approve or reject it in **Audit & Approvals**."
            )
        elif status == "REJECTED":
            st.error(
                f"**Action Rejected:** `{exec_res.get('tool')}` was blocked by operator review. "
                f"No infrastructure changes were applied."
            )

    if st.session_state.get("last_pipeline_trace"):
        with st.expander("Where the process ran (Live Pipeline Execution Trace)", expanded=True):
            render_pipeline_trace(st.session_state.get("last_pipeline_trace"))

    with st.expander("＋  Submit a custom incident"):
        with st.form("create_incident_form", clear_on_submit=True):
            title = st.text_input("Incident title", placeholder="e.g., Kafka consumer lag spike")
            description = st.text_area(
                "Alert / error payload",
                placeholder="Paste alert logs or error message for RAG runbook matching...",
            )
            c1, c2, c3 = st.columns(3)
            with c1:
                infra_services = ["Auto-detect via RAG"] + sorted(client.get_infra().keys())
                svc_choice = st.selectbox("Target service", infra_services)
            with c2:
                severity = st.selectbox("Severity", ["CRITICAL", "HIGH", "MEDIUM", "LOW"], index=1)
            with c3:
                auto_exec = st.checkbox("Auto-execute matched runbook", value=True)

            if st.form_submit_button("Ingest & Triage Incident", width="stretch"):
                if not title.strip():
                    st.error("Please enter an incident title.")
                else:
                    try:
                        outcome = _run_incident_with_live_status(
                            title=title.strip(),
                            description=description.strip() or title.strip(),
                            service=None if svc_choice == "Auto-detect via RAG" else svc_choice,
                            severity=severity,
                            auto_execute=auto_exec,
                        )
                        st.session_state.last_exec_result = outcome.get("execution")
                        st.session_state.last_pipeline_trace = outcome.get("trace", [])
                        st.session_state["selected_ticket_id"] = outcome["ticket"]["ID"]
                        st.rerun()
                    except BackendAPIError as exc:
                        st.error(str(exc))

    with st.container(border=True):
        section("Filter incidents")
        f1, f2, f3, f4 = st.columns([2.0, 1.2, 1.2, 0.8], gap="medium", vertical_alignment="bottom")
        with f1:
            search = st.text_input(
                "Search",
                placeholder="Ticket ID, title, service, runbook, or description",
                key="filter_search",
            )
        with f2:
            status_filter = st.selectbox(
                "Status",
                [
                    "All",
                    "OPEN",
                    "IN_PROGRESS",
                    "AWAITING_APPROVAL",
                    "RESOLVED",
                    "REJECTED",
                    "FAILED",
                    "INVESTIGATING",
                    "ESCALATED",
                ],
                key="filter_status",
            )
        with f3:
            priority_filter = st.selectbox(
                "Severity",
                ["All", "Critical", "High", "Medium", "Low"],
                key="filter_severity",
            )
        with f4:
            st.button(
                "Clear Filters",
                key="clear_inc_filters",
                width="stretch",
                type="secondary",
                on_click=_clear_incident_filters,
            )

    tickets = client.get_tickets()
    filtered = filter_incidents(
        tickets,
        search=search,
        status=status_filter,
        severity=priority_filter,
    )

    section(f"Incident queue · {len(filtered)}", "Click any row to load it into the inspector below.")
    clicked_inc = render_incident_table(filtered, key="inc_queue_table")
    if clicked_inc:
        st.session_state["selected_ticket_id"] = clicked_inc

    if filtered:
        section("Inspect & remediate ticket")
        choices = {f'{item["ID"]} — {item["Title"]} ({item["Service"]})': item for item in filtered}
        choice_keys = list(choices.keys())
        target_tid = st.session_state.get("selected_ticket_id")
        default_idx = 0
        if target_tid:
            for idx, label in enumerate(choice_keys):
                if choices[label]["ID"] == target_tid:
                    default_idx = idx
                    break
        selected_label = st.selectbox("Select ticket", choice_keys, index=default_idx)
        selected = choices[selected_label]

        with st.container(border=True):
            top_a, top_b = st.columns([3, 1])
            with top_a:
                st.markdown(f'<div class="incident-id">{selected["ID"]}</div>', unsafe_allow_html=True)
                st.subheader(selected["Title"])
            with top_b:
                st.markdown(status_badge(selected["Status"]), unsafe_allow_html=True)

            m1, m2, m3, m4 = st.columns(4)
            m1.markdown(f"**Service:** `{selected['Service']}`")
            m2.markdown(f"**Severity:** {selected['Priority']}")
            m3.markdown(f"**Category:** {selected['Category']}")
            m4.markdown(f"**Runbook:** `{selected['Runbook']}`")

            st.write(selected.get("Description") or "No description provided.")

            if selected["Status"] == "AWAITING_APPROVAL":
                st.warning("This ticket is paused at `AWAITING_APPROVAL`. Open **Audit & Approvals** to approve or reject the pending action.")
            elif selected["Status"] == "REJECTED":
                st.error("Remediation was **REJECTED** by an operator. Infrastructure state was left unchanged; manual SRE intervention required.")
            elif selected["Status"] == "RESOLVED":
                st.success("Incident resolved and verified healthy against `INFRA_STATE`.")

            if selected.get("Runbook") and selected["Runbook"] != "—":
                rb = client.get_runbook(selected["Runbook"])
            else:
                rb = None

            infra_map = client.get_infra()
            svc_state = infra_map.get(selected["Service"])
            ctx = build_incident_context_and_options(
                ticket=selected,
                runbook=rb,
                service_state=svc_state,
                tool_registry=TOOL_REGISTRY,
            )

            ctx_left, ctx_right = st.columns([1.15, 1], gap="medium")
            with ctx_left:
                st.markdown("#### Error Context & Telemetry")
                st.markdown(f"**Root Cause:** {ctx['root_cause']}")
                if ctx["telemetry"]:
                    tel = ctx["telemetry"]
                    st.markdown(
                        f"**Live Service Telemetry (`{ctx['service']}`):** "
                        f"{status_badge(tel.get('status', 'UNKNOWN'))} &nbsp; `{primary_service_metric(tel)}`",
                        unsafe_allow_html=True,
                    )
                    if tel.get("error_message"):
                        st.code(tel["error_message"], language="text")
                if ctx["symptoms"]:
                    st.markdown("**Matching Symptoms:**")
                    for sym in ctx["symptoms"]:
                        st.markdown(f"- {sym}")
                if ctx["verification_criteria"]:
                    with st.expander("Recovery & verification criteria", expanded=False):
                        st.markdown(ctx["verification_criteria"])

            with ctx_right:
                st.markdown("#### Possible Remediation Approaches")
                if ctx["options"]:
                    for opt in ctx["options"]:
                        with st.container(border=True):
                            o1, o2 = st.columns([3, 1])
                            o1.markdown(f"**`{opt['tool_name']}`** · *{opt['tier_label']}*")
                            o2.markdown(status_badge(opt["risk_level"]), unsafe_allow_html=True)
                            st.caption(f"{opt['description']}  |  Params: `{opt['params']}`")
                            if st.button(
                                f"Run {opt['tool_name']}",
                                key=f"opt_{selected['ID']}_{opt['tool_name']}",
                                width="stretch",
                            ):
                                try:
                                    res = client.run_tool(
                                        opt["tool_name"],
                                        opt["params"],
                                        ticket_id=selected["ID"],
                                    )
                                    st.session_state.last_exec_result = res
                                    if not client._use_backend() and opt["is_remediation"]:
                                        for item in st.session_state.incidents:
                                            if item.get("ID") == selected["ID"]:
                                                item["Status"] = (
                                                    "RESOLVED"
                                                    if res["status"] == "EXECUTED"
                                                    else res["status"]
                                                )
                                    st.rerun()
                                except BackendAPIError as exc:
                                    st.error(str(exc))
                else:
                    st.info("No automated approaches mapped for this ticket yet.")


_TOOL_DEFAULT_SERVICE = {
    "flush_redis_expired_keys": "redis-cache",
    "scale_redis_memory": "redis-cache",
    "reset_db_connection_pool": "postgres-primary",
    "restart_service": "api-gateway",
    "check_pod_logs": "checkout-service",
    "restart_k8s_pod": "checkout-service",
    "renew_ssl_certificate": "ingress-tls",
    "clear_temp_logs": "log-storage-node",
    "prune_disk_archives": "log-storage-node",
    "rebalance_kafka_consumers": "kafka-orders-consumer",
    "scale_service_replicas": "auth-service",
    "rollback_deployment": "payment-api",
    "flush_dns_cache": "coredns",
}


def show_agent_monitor() -> None:
    header(
        "AUTOMATION / AGENTS",
        "Agent & Live Process Monitor",
        "Inspect live pipeline execution traces, real host OS processes, SQLite state, and SafeExecutor tools.",
    )

    infra = client.get_infra()
    tools = client.get_tools()
    healthy = sum(1 for s in infra.values() if s.get("status") == "HEALTHY")
    high_risk_count = sum(1 for t in tools if t.get("risk_level") == "HIGH")
    host_stats = get_host_telemetry()

    render_metrics(
        [
            {"label": "PYTHON RUNTIME PID", "value": host_stats["current_pid"], "delta": host_stats["os"]},
            {"label": "HOST RAM USED", "value": f"{host_stats['memory_pct']}%", "delta": f"{host_stats['memory_used_gb']}/{host_stats['memory_total_gb']} GB"},
            {"label": "MONITORED SERVICES", "value": len(infra), "delta": f"{healthy} healthy · {high_risk_count} HIGH-risk tools"},
            {"label": "ACTIVITY EVENTS", "value": len(st.session_state.logs), "delta": "Live trace & session log"},
        ]
    )

    tab_trace, tab_host, tab_tools = st.tabs(
        ["Live Process Trace", "Live Host & OS Processes", "SafeExecutor & Tools"]
    )

    with tab_trace:
        section(
            "Where the pipeline process executed",
            "Real measured execution stages across AI Engine, RAG Retriever, SafeExecutor, Verifier, and Persistence.",
        )
        with st.container(border=True):
            render_pipeline_trace(st.session_state.get("last_pipeline_trace"))

        section("Live session event stream", "Chronological log of triage, execution, and approval events.")
        with st.container(border=True):
            logs = st.session_state.get("logs", [])
            if logs:
                st.dataframe(pd.DataFrame(logs), width="stretch", hide_index=True)
            else:
                st.info("No events recorded yet.")

    with tab_host:
        h_top1, h_top2 = st.columns([4, 1], vertical_alignment="bottom")
        with h_top1:
            section(
                "Real host machine & database telemetry",
                f"Captured at {host_stats['captured_at']} on {host_stats['hostname']} (non-simulated OS metrics).",
            )
        with h_top2:
            if st.button("Refresh OS State", key="refresh_os_proc", width="stretch"):
                st.rerun()

        db_stats = get_sqlite_process_stats()
        m1, m2, m3 = st.columns(3, gap="medium")
        with m1:
            with st.container(border=True):
                st.markdown("**Runtime & Host**")
                st.write(f"Hostname: `{host_stats['hostname']}`")
                st.write(f"OS: `{host_stats['os']}`")
                st.write(f"Python: `{host_stats['python_version']}` · PID: `{host_stats['current_pid']}`")
                st.write(f"CPU Cores: `{host_stats['cpu_cores']}`")
        with m2:
            with st.container(border=True):
                st.markdown("**Real Memory & Disk**")
                st.write(
                    f"Physical RAM: `{host_stats['memory_used_gb']} GB` / `{host_stats['memory_total_gb']} GB` "
                    f"(`{host_stats['memory_pct']}%`)"
                )
                st.write(
                    f"Workspace Disk: `{host_stats['disk_used_gb']} GB` / `{host_stats['disk_total_gb']} GB` "
                    f"(`{host_stats['disk_pct']}%`)"
                )
                st.write(
                    f"Backend API: `{'ONLINE (' + client.base_url + ')' if client.backend_online else 'Standalone Mode'}`"
                )
        with m3:
            with st.container(border=True):
                st.markdown("**SQLite Persistence State**")
                if db_stats["exists"]:
                    st.write(f"DB File: `{Path(db_stats['path']).name}` (`{db_stats['size_kb']} KB`)")
                    tbl_summary = ", ".join(
                        f"{k}: {v}" for k, v in db_stats["tables"].items()
                    )
                    st.write(f"Row counts: `{tbl_summary}`")
                else:
                    st.write("DB File: Not initialized yet (using in-memory session state).")

        section("Active OS processes on this machine", "Live snapshot from OS process table (`tasklist` / `ps`).")
        proc_rows = get_running_processes(limit=15)
        st.dataframe(pd.DataFrame(proc_rows), width="stretch", hide_index=True)

    with tab_tools:
        tool_filter = st.session_state.get("agent_tool_filter", "ALL")
        if tool_filter == "REMEDIATION":
            visible_tools = [t for t in tools if t.get("is_remediation")]
        elif tool_filter == "HIGH":
            visible_tools = [t for t in tools if t.get("risk_level") == "HIGH"]
        else:
            visible_tools = list(tools)

        am1, am2, am3, am4 = st.columns(4, gap="medium")
        with am1:
            if st.button("Inspect Infra Grid →", key="am_kpi_infra", width="stretch", type="secondary"):
                st.session_state["nav_page"] = "Command Center"
                st.rerun()
        with am2:
            rem_active = tool_filter == "REMEDIATION"
            if st.button(
                "Show All Tools" if rem_active else "Filter Remediation Only",
                key="am_kpi_all_tools",
                width="stretch",
                type="primary" if rem_active else "secondary",
            ):
                st.session_state["agent_tool_filter"] = "ALL" if rem_active else "REMEDIATION"
                st.rerun()
        with am3:
            if st.button(
                "Filter HIGH-Risk Tools",
                key="am_kpi_high_tools",
                width="stretch",
                type="primary" if tool_filter == "HIGH" else "secondary",
            ):
                st.session_state["agent_tool_filter"] = "ALL" if tool_filter == "HIGH" else "HIGH"
                st.rerun()
        with am4:
            if st.button("View Audit Trail →", key="am_kpi_audit", width="stretch", type="secondary"):
                st.session_state["nav_page"] = "Audit & Approvals"
                st.rerun()

        if tool_filter == "HIGH":
            st.info(f"Filtered to **HIGH-risk gated tools** (`{len(visible_tools)}` of `{len(tools)}`). Click again to show all.")
        elif tool_filter == "REMEDIATION":
            st.info(f"Filtered to **Remediation tools** (`{len(visible_tools)}` of `{len(tools)}`). Click **Show All Tools** to include diagnostics.")

        left, right = st.columns([1.2, 1], gap="medium")
        with left:
            section("Interactive tool runner", "Execute any registered tool through SafeExecutor.")
            with st.container(border=True):
                tool_names = [t["name"] for t in visible_tools] or [t["name"] for t in tools]
                preferred_tool = st.session_state.get("selected_agent_tool")
                tool_idx = tool_names.index(preferred_tool) if preferred_tool in tool_names else 0
                selected_tool = st.selectbox("Select tool", tool_names, index=tool_idx)
                st.session_state["selected_agent_tool"] = selected_tool
                tool_meta = next(t for t in tools if t["name"] == selected_tool)
                st.caption(
                    f"{tool_meta['description']}  |  Risk: **{tool_meta['risk_level']}**"
                )
                sorted_svcs = sorted(infra.keys())
                default_svc = _TOOL_DEFAULT_SERVICE.get(selected_tool, sorted_svcs[0])
                default_idx = sorted_svcs.index(default_svc) if default_svc in sorted_svcs else 0
                target_service = st.selectbox("Target service", sorted_svcs, index=default_idx, key="runner_svc")
                if st.button("Execute Tool via SafeExecutor", width="stretch", type="primary"):
                    try:
                        res = client.run_tool(selected_tool, {"service": target_service})
                        st.session_state.last_exec_result = res
                        st.session_state.last_pipeline_trace = res.get("pipeline_trace", [])
                        if res["status"] == "EXECUTED":
                            st.success(f"Executed `{selected_tool}` on `{target_service}`.")
                        elif res["status"] == "AWAITING_APPROVAL":
                            st.warning(
                                f"Paused for approval: `{(res.get('approval') or {}).get('approval_id')}`"
                            )
                        else:
                            st.error(res.get("error", "Execution failed"))
                    except BackendAPIError as exc:
                        st.error(str(exc))

        with right:
            section("Last execution output", "Structured payload, verification & step log.")
            with st.container(border=True):
                last_res = st.session_state.get("last_exec_result")
                if last_res:
                    st.markdown(
                        f"**Tool:** `{last_res.get('tool')}` &nbsp;|&nbsp; "
                        f"**Status:** {status_badge(last_res.get('status', 'UNKNOWN'))}",
                        unsafe_allow_html=True,
                    )
                    ver = last_res.get("verification") or {}
                    if ver.get("checks_passed"):
                        st.success("Verified: " + " · ".join(ver["checks_passed"]))
                    if ver.get("checks_failed"):
                        st.error("Failed checks: " + " · ".join(ver["checks_failed"]))
                    with st.expander("Inspect raw execution JSON", expanded=False):
                        st.json(last_res)
                else:
                    st.info("Run a tool or trigger an incident to inspect execution telemetry.")

        section(
            f"Registered tools (`TOOL_REGISTRY` · {len(visible_tools)})",
            f"Active filter: {tool_filter} · Click any row to load that tool into the runner above.",
        )
        tools_df = pd.DataFrame(
            [
                {
                    "Tool": t["name"],
                    "Risk": t["risk_level"],
                    "Type": "Remediation" if t.get("is_remediation") else "Diagnostic",
                    "Description": t["description"],
                }
                for t in visible_tools
            ]
        )
        tool_evt = st.dataframe(
            tools_df,
            key="agent_tools_table",
            width="stretch",
            hide_index=True,
            on_select="rerun",
            selection_mode="single-row",
        )
        sel_rows = getattr(getattr(tool_evt, "selection", None), "rows", None) or []
        if sel_rows and 0 <= sel_rows[0] < len(tools_df):
            picked_tool = str(tools_df.iloc[sel_rows[0]]["Tool"])
            if picked_tool != st.session_state.get("selected_agent_tool"):
                st.session_state["selected_agent_tool"] = picked_tool
                st.rerun()


def show_runbooks() -> None:
    header(
        "KNOWLEDGE / RAG ENGINE",
        "SRE Runbook Library",
        "Hybrid TF-IDF + metadata retrieval across all 10 structured Markdown runbooks.",
    )

    query = st.text_input(
        "Semantic / keyword RAG search",
        placeholder="e.g. OOM command not allowed on redis, CrashLoopBackOff, 502 bad gateway, NXDOMAIN",
    )

    results = client.get_runbooks(query=query, top_k=10)
    st.caption(
        f"Showing {len(results)} runbook(s)"
        + (f" ranked by RAG relevance for '{query}'" if query.strip() else " from rag/runbooks/")
    )

    for rb in results:
        score_str = f" · Score: {rb['score']:.3f}" if "score" in rb else ""
        title_line = (
            f"{rb['id']} — {rb['title']}  ·  {rb['service']}  ·  "
            f"Risk: {rb['risk_level']}{score_str}"
        )
        with st.expander(title_line):
            c1, c2, c3 = st.columns(3)
            c1.markdown(f"**Category:** `{rb['category']}`")
            c2.markdown(f"**Default Severity:** `{rb['severity_default']}`")
            c3.markdown(f"**Recommended Tools:** `{', '.join(rb.get('recommended_tools', []))}`")

            if rb.get("symptoms"):
                st.markdown("**Matching Symptoms**")
                for sym in rb["symptoms"]:
                    st.markdown(f"- {sym}")

            st.markdown("---")
            st.markdown(rb.get("content", ""))


def show_audit_approvals() -> None:
    header(
        "GOVERNANCE / CONTROL",
        "Human-in-the-Loop Approvals & Audit Log",
        "Review HIGH-risk remediation requests before execution and inspect the immutable audit trail.",
    )

    pending = client.get_pending_approvals()
    audit_entries = client.get_audit_entries()
    approved_count = sum(1 for e in audit_entries if e.get("event") == "APPROVAL_GRANTED")
    rejected_count = sum(1 for e in audit_entries if e.get("event") == "APPROVAL_REJECTED")

    feedback = st.session_state.get("last_approval_feedback")
    if feedback:
        if feedback["type"] == "success":
            st.success(feedback["message"])
        else:
            st.warning(feedback["message"])
        st.session_state.last_approval_feedback = None

    render_metrics(
        [
            {"label": "PENDING APPROVALS", "value": len(pending), "delta": "HIGH-risk queue"},
            {"label": "APPROVED", "value": approved_count, "delta": "Executed safely"},
            {"label": "REJECTED", "value": rejected_count, "delta": "Blocked actions"},
            {"label": "AUDIT EVENTS", "value": len(audit_entries), "delta": "Immutable log"},
        ]
    )

    audit_filter = st.session_state.get("audit_event_filter", "ALL")
    au1, au2, au3, au4 = st.columns(4, gap="medium")
    with au1:
        if st.button(
            "Filter Requested",
            key="au_kpi_req",
            width="stretch",
            type="primary" if audit_filter == "APPROVAL_REQUESTED" else "secondary",
        ):
            st.session_state["audit_event_filter"] = "APPROVAL_REQUESTED"
            st.rerun()
    with au2:
        if st.button(
            "Filter Approved",
            key="au_kpi_app",
            width="stretch",
            type="primary" if audit_filter == "APPROVAL_GRANTED" else "secondary",
        ):
            st.session_state["audit_event_filter"] = "APPROVAL_GRANTED"
            st.rerun()
    with au3:
        if st.button(
            "Filter Rejected",
            key="au_kpi_rej",
            width="stretch",
            type="primary" if audit_filter == "APPROVAL_REJECTED" else "secondary",
        ):
            st.session_state["audit_event_filter"] = "APPROVAL_REJECTED"
            st.rerun()
    with au4:
        if st.button(
            "Show All Events",
            key="au_kpi_all",
            width="stretch",
            type="primary" if audit_filter == "ALL" else "secondary",
        ):
            st.session_state["audit_event_filter"] = "ALL"
            st.rerun()

    section("Pending HIGH-risk approvals")
    if pending:
        for req in pending:
            aid = req["approval_id"]
            with st.container(border=True):
                c1, c2 = st.columns([3, 1])
                with c1:
                    st.markdown(f'<div class="incident-id">{aid} · Ticket {req["ticket_id"]}</div>', unsafe_allow_html=True)
                    params = req.get("params") or {}
                    target_svc = params.get("service", "n/a")
                    st.markdown(
                        f"**Tool:** `{req['tool_name']}` &nbsp;|&nbsp; **Service:** `{target_svc}` "
                        f"&nbsp;|&nbsp; **Risk:** `{req.get('risk_level', 'HIGH')}`"
                    )
                    st.markdown(f"**Parameters:** `{params}`")
                    if req.get("plan_hash"):
                        st.markdown(f"**Plan Snapshot Hash:** `{req['plan_hash']}`")
                    st.caption(
                        req.get("reason", "Action awaiting human review before execution.")
                        + " Approval is SHA-256 bound to these exact parameters; any change or replay is blocked."
                    )
                with c2:
                    st.markdown(status_badge(req.get("status", "PENDING")), unsafe_allow_html=True)

                n_col1, n_col2 = st.columns([1, 2], gap="small")
                with n_col1:
                    reviewer_name = st.text_input(
                        "Reviewer", value="sre-oncall", key=f"rev_{aid}"
                    )
                with n_col2:
                    decision_note = st.text_input(
                        "Decision note / reason",
                        value="",
                        placeholder="Optional operator justification for audit log...",
                        key=f"note_{aid}",
                    )

                b1, b2 = st.columns(2, gap="small")
                with b1:
                    if st.button(f"Approve & Execute ({aid})", key=f"approve_{aid}", width="stretch", type="primary"):
                        try:
                            res = client.approve_and_execute(
                                aid,
                                reviewer=reviewer_name.strip() or "sre-oncall",
                                comment=decision_note.strip() or "Approved in UI",
                            )
                            st.session_state.last_exec_result = res
                            st.session_state.last_approval_feedback = {
                                "type": "success",
                                "message": (
                                    f"**Approved & Executed ({aid}):** `{req['tool_name']}` ran on "
                                    f"`{target_svc}` (status=`{res.get('status')}`). "
                                    f"Post-remediation verification confirmed recovery and logged to the Audit Trail."
                                ),
                            }
                            st.rerun()
                        except BackendAPIError as exc:
                            st.error(str(exc))
                with b2:
                    if st.button(f"Reject ({aid})", key=f"reject_{aid}", width="stretch", type="secondary"):
                        try:
                            reason_text = decision_note.strip() or "Rejected by operator in UI"
                            client.reject(
                                aid,
                                reviewer=reviewer_name.strip() or "sre-oncall",
                                reason=reason_text,
                            )
                            st.session_state.last_exec_result = {
                                "status": "REJECTED",
                                "tool": req["tool_name"],
                                "params": params,
                                "approval": {**req, "status": "REJECTED"},
                            }
                            st.session_state.last_approval_feedback = {
                                "type": "warning",
                                "message": (
                                    f"**Blocked & Escalated ({aid}):** `{req['tool_name']}` was **REJECTED** by "
                                    f"`{reviewer_name.strip() or 'sre-oncall'}` ({reason_text}). "
                                    f"Service `{target_svc}` was NOT modified and ticket `{req['ticket_id']}` is marked `REJECTED`."
                                ),
                            }
                            st.rerun()
                        except BackendAPIError as exc:
                            st.error(str(exc))
    else:
        st.info("No HIGH-risk actions awaiting approval. Trigger `Payment Rollback (HIGH)` in Incidents or use the quick test button below.")
        if st.button("Trigger Sample HIGH-Risk Approval (Payment Rollback)", key="trigger_sample_apr", type="secondary"):
            try:
                out = client.create_and_triage_incident(
                    title="Payment API 5xx regression v2.14.0",
                    description="5xx error rate spiked to 18.7% immediately after v2.14.0 deployment",
                    service="payment-api",
                    severity="CRITICAL",
                    auto_execute=True,
                )
                st.session_state.last_exec_result = out.get("execution")
                st.rerun()
            except BackendAPIError as exc:
                st.error(str(exc))

    visible_audit = [
        e for e in audit_entries if audit_filter == "ALL" or e.get("event") == audit_filter
    ]
    section(
        f"Immutable approval audit log · {len(visible_audit)}",
        f"Active filter: {audit_filter}",
    )
    if visible_audit:
        st.dataframe(pd.DataFrame(visible_audit), width="stretch", hide_index=True)
    else:
        st.info(f"No approval audit events match `{audit_filter}`.")


# ---------------------------------------------------------
# PAGE ROUTER & FOOTER
# ---------------------------------------------------------

if page == "Command Center":
    show_command_center()
elif page == "Incidents":
    show_incidents()
elif page == "Agent Monitor":
    show_agent_monitor()
elif page == "Runbook Library":
    show_runbooks()
elif page == "Audit & Approvals":
    show_audit_approvals()

st.markdown(f'<hr style="margin:32px 0 14px; border-color:{C["border"]};"/>', unsafe_allow_html=True)
f_left, f_label, f_theme = st.columns([3.2, 0.8, 1.2], vertical_alignment="center")
with f_left:
    st.markdown(
        f"""
        <div style="color:{C["muted"]}; font-size:11px; letter-spacing:.8px;">
            SENTINEL AI &nbsp; · &nbsp; HYPERION 2026 &nbsp; · &nbsp; THEME 02 (PS 2.1)
        </div>
        """,
        unsafe_allow_html=True,
    )
with f_label:
    st.markdown(
        f'<div style="text-align:right; color:{C["muted"]}; font-size:11px; font-weight:600;">UI Theme</div>',
        unsafe_allow_html=True,
    )
with f_theme:
    theme_keys = list(THEMES.keys())
    st.selectbox(
        "UI Theme",
        theme_keys,
        index=theme_keys.index(theme_name),
        key="theme_choice",
        label_visibility="collapsed",
    )
