"""SENTINEL AI — Autonomous IT Incident Triage & Runbook Execution Command Center."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
import sys

import altair as alt
import pandas as pd
import streamlit as st

FRONTEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = FRONTEND_DIR.parent
for p in (str(FRONTEND_DIR), str(PROJECT_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from components.incident_table import render_incident_table
from components.metrics import render_metrics
from components.sidebar import render_sidebar
from services.client import SentinelClient


# ---------------------------------------------------------
# PAGE CONFIGURATION
# ---------------------------------------------------------

st.set_page_config(
    page_title="SENTINEL AI | Operations Command Center",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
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
                "Created": "09:45 AM",
                "Description": "5xx error rate spiked to 18.7% immediately after v2.14.0 release.",
                "RootCause": "Bad deployment regression in payment-api v2.14.0",
            },
            {
                "ID": "INC-4588",
                "Title": "PostgreSQL connection pool exhaustion",
                "Service": "postgres-primary",
                "Category": "Database",
                "Priority": "Critical",
                "Status": "OPEN",
                "Runbook": "RB-002",
                "Created": "10:15 AM",
                "Description": "FATAL: sorry, too many clients already (198/200 active).",
                "RootCause": "Idle-in-transaction connections saturating pool",
            },
            {
                "ID": "INC-4587",
                "Title": "Redis Out-of-Memory eviction storm",
                "Service": "redis-cache",
                "Category": "Cache",
                "Priority": "High",
                "Status": "OPEN",
                "Runbook": "RB-001",
                "Created": "10:30 AM",
                "Description": "OOM command not allowed when used memory > 'maxmemory' (96.4%).",
                "RootCause": "Expired keys accumulating faster than active sweep",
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
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


initialize_state()
client = SentinelClient(st.session_state)
pending_approvals = client.get_pending_approvals()


# ---------------------------------------------------------
# SIDEBAR & THEME
# ---------------------------------------------------------

page, theme_name, C = render_sidebar(
    backend_online=client.backend_online,
    pending_count=len(pending_approvals),
)
alt.themes.enable("none")


# ---------------------------------------------------------
# GLOBAL CSS
# ---------------------------------------------------------

st.markdown(
    f"""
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

    .stApp {{
        background: var(--bg);
        color: var(--text);
    }}

    .block-container {{
        padding-top: 2rem;
        padding-bottom: 2.5rem;
        max-width: 1320px;
    }}

    [data-testid="stHeader"] {{
        background: transparent;
    }}

    [data-testid="stSidebar"] {{
        background: var(--sidebar);
        border-right: 1px solid var(--border);
    }}

    [data-testid="stSidebar"] > div:first-child {{
        background: var(--sidebar);
    }}

    [data-testid="stSidebar"] * {{
        color: var(--text);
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
        background: var(--accent);
        color: {C["button_text"]};
        border: 1px solid var(--accent);
        border-radius: 9px;
        font-weight: 650;
        min-height: 38px;
        transition: all .18s ease;
    }}

    .stButton > button:hover {{
        filter: brightness(1.08);
        border-color: var(--accent);
        box-shadow: 0 0 0 3px var(--accent-soft);
    }}

    input, textarea, [data-baseweb="select"] > div {{
        background: var(--card) !important;
        color: var(--text) !important;
        border-color: var(--border) !important;
        border-radius: 9px !important;
    }}

    input:focus, textarea:focus {{
        border-color: var(--accent) !important;
        box-shadow: 0 0 0 2px var(--accent-soft) !important;
    }}

    [data-testid="stDataFrame"] {{
        border: 1px solid var(--border);
        border-radius: 12px;
        overflow: hidden;
    }}

    [data-testid="stExpander"] {{
        background: var(--card);
        border: 1px solid var(--border);
        border-radius: 12px;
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
        .configure_axis(
            labelColor=C["muted"],
            titleColor=C["muted"],
            gridColor=C["border"],
            domainColor=C["border"],
            tickColor=C["border"],
            labelFontSize=11,
            titleFontSize=11,
        )
        .configure_legend(
            labelColor=C["text"],
            titleColor=C["muted"],
            labelFontSize=11,
        )
    )


# ---------------------------------------------------------
# CHARTS (BALANCED 2x2 GRID)
# ---------------------------------------------------------

def render_trend_chart(incidents: list[dict]) -> None:
    days = [(datetime.now() - timedelta(days=i)).strftime("%b %d") for i in range(6, -1, -1)]
    resolved_count = sum(1 for item in incidents if item["Status"] == "RESOLVED")
    df = pd.DataFrame(
        {
            "Day": days,
            "Opened": [4, 6, 5, 8, 7, 6, max(len(incidents), 3)],
            "Resolved": [3, 5, 5, 7, 6, 5, max(resolved_count, 2)],
        }
    ).melt("Day", var_name="Type", value_name="Count")

    chart = (
        alt.Chart(df)
        .mark_area(line={"size": 2.2}, opacity=0.18, point=True)
        .encode(
            x=alt.X("Day:N", sort=days, title=None),
            y=alt.Y("Count:Q", title=None),
            color=alt.Color(
                "Type:N",
                scale=alt.Scale(domain=["Opened", "Resolved"], range=[C["accent"], C["success"]]),
                legend=alt.Legend(orient="top", title=None),
            ),
            tooltip=["Day", "Type", "Count"],
        )
        .properties(height=230)
    )
    st.altair_chart(style_chart(chart), use_container_width=True)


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
    st.altair_chart(style_chart(chart), use_container_width=True)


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
            x=alt.X("Count:Q", title=None),
            y=alt.Y("Category:N", sort="-x", title=None),
            color=alt.value(C["accent"]),
            tooltip=["Category", "Count"],
        )
        .properties(height=230)
    )
    st.altair_chart(style_chart(chart), use_container_width=True)


def render_status_donut(incidents: list[dict]) -> None:
    df = pd.DataFrame(incidents)
    if df.empty or "Status" not in df.columns:
        st.info("No status data available.")
        return

    grouped = df.groupby("Status").size().reset_index(name="Count")
    chart = (
        alt.Chart(grouped)
        .mark_arc(innerRadius=54, outerRadius=86, cornerRadius=4)
        .encode(
            theta=alt.Theta("Count:Q"),
            color=alt.Color(
                "Status:N",
                scale=alt.Scale(
                    domain=["OPEN", "AWAITING_APPROVAL", "RESOLVED", "ESCALATED", "INVESTIGATING"],
                    range=[C["accent"], C["warning"], C["success"], C["danger"], C["chart2"]],
                ),
                legend=alt.Legend(orient="right", title=None),
            ),
            tooltip=["Status", "Count"],
        )
        .properties(height=230)
    )
    st.altair_chart(style_chart(chart), use_container_width=True)


# ---------------------------------------------------------
# PAGES
# ---------------------------------------------------------

def show_command_center() -> None:
    top_left, top_right = st.columns([4, 1], vertical_alignment="center")
    with top_left:
        header(
            "OPERATIONS / OVERVIEW",
            "SENTINEL AI Command Center",
            "Real-time incident triage, RAG runbook matching, and autonomous remediation status.",
        )
    with top_right:
        if st.button("Reset Demo Infra", use_container_width=True):
            client.reset_demo()
            st.toast("Infrastructure & approval state reset to incident baseline.")
            st.rerun()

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

    st.markdown(
        f"""
        <div class="announcement">
            <strong>● Autonomous SRE Pipeline Active</strong> &nbsp;·&nbsp;
            {len(infra)} monitored services, 10 SRE runbooks indexed, and human-in-the-loop gating enabled for HIGH-risk actions.
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Balanced 2x2 Analytics Grid
    r1_left, r1_right = st.columns([1.35, 1], gap="medium")
    with r1_left:
        with st.container(border=True):
            section("Incident activity", "7-day opened vs. resolved incident volume")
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
    section("Live infrastructure telemetry", "Deterministic INFRA_STATE across all 10 production services.")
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

    bottom_left, bottom_right = st.columns([1.4, 1], gap="medium")
    with bottom_left:
        section("Live incident queue", "Most recently ingested incidents.")
        render_incident_table(incidents[:6])
    with bottom_right:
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
            if st.button(label, use_container_width=True, key=f"preset_{svc}"):
                outcome = client.create_and_triage_incident(
                    title=title,
                    description=desc,
                    service=svc,
                    severity=sev,
                    auto_execute=True,
                )
                st.session_state.last_exec_result = outcome.get("execution")
                st.rerun()

    if st.session_state.get("last_exec_result"):
        exec_res = st.session_state.last_exec_result
        status = exec_res.get("status", "EXECUTED")
        if status == "EXECUTED":
            st.success(
                f"Auto-remediated via `{exec_res.get('tool')}` — verification passed: "
                f"{(exec_res.get('verification') or {}).get('verified', True)}"
            )
        elif status == "AWAITING_APPROVAL":
            apr = exec_res.get("approval") or {}
            st.warning(
                f"HIGH-risk action `{exec_res.get('tool')}` paused for human approval "
                f"(`{apr.get('approval_id')}`). Review it in **Audit & Approvals**."
            )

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

            if st.form_submit_button("Ingest & Triage Incident", use_container_width=True):
                if not title.strip():
                    st.error("Please enter an incident title.")
                else:
                    outcome = client.create_and_triage_incident(
                        title=title.strip(),
                        description=description.strip() or title.strip(),
                        service=None if svc_choice == "Auto-detect via RAG" else svc_choice,
                        severity=severity,
                        auto_execute=auto_exec,
                    )
                    st.session_state.last_exec_result = outcome.get("execution")
                    st.rerun()

    section("Filter incidents")
    f1, f2, f3 = st.columns(3, gap="medium")
    with f1:
        search = st.text_input("Search", placeholder="Ticket ID, title, or service")
    with f2:
        status_filter = st.selectbox(
            "Status",
            ["All", "OPEN", "AWAITING_APPROVAL", "RESOLVED", "ESCALATED", "INVESTIGATING"],
        )
    with f3:
        priority_filter = st.selectbox("Severity", ["All", "Critical", "High", "Medium", "Low"])

    tickets = client.get_tickets()
    filtered = [
        t
        for t in tickets
        if (
            not search
            or search.lower() in t["ID"].lower()
            or search.lower() in t["Title"].lower()
            or search.lower() in t["Service"].lower()
        )
        and (status_filter == "All" or t["Status"] == status_filter)
        and (priority_filter == "All" or t["Priority"] == priority_filter)
    ]

    section(f"Incident queue · {len(filtered)}")
    render_incident_table(filtered)

    if filtered:
        section("Inspect & remediate ticket")
        choices = {f'{item["ID"]} — {item["Title"]} ({item["Service"]})': item for item in filtered}
        selected_label = st.selectbox("Select ticket", list(choices.keys()))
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


def show_agent_monitor() -> None:
    header(
        "AUTOMATION / AGENTS",
        "Agent & Tool Execution Monitor",
        "Inspect live infrastructure state, registered remediation tools, and run safe diagnostics.",
    )

    infra = client.get_infra()
    tools = client.get_tools()
    healthy = sum(1 for s in infra.values() if s.get("status") == "HEALTHY")
    high_risk_count = sum(1 for t in tools if t.get("risk_level") == "HIGH")

    render_metrics(
        [
            {"label": "MONITORED SERVICES", "value": len(infra), "delta": f"{healthy} healthy"},
            {"label": "REGISTERED TOOLS", "value": len(tools), "delta": "TOOL_REGISTRY"},
            {"label": "HIGH-RISK GATED", "value": high_risk_count, "delta": "Requires approval"},
            {"label": "ACTIVITY EVENTS", "value": len(st.session_state.logs), "delta": "Session log"},
        ]
    )

    left, right = st.columns([1.2, 1], gap="medium")
    with left:
        section("Interactive tool runner", "Execute any registered tool through SafeExecutor.")
        with st.container(border=True):
            tool_names = [t["name"] for t in tools]
            selected_tool = st.selectbox("Select tool", tool_names)
            tool_meta = next(t for t in tools if t["name"] == selected_tool)
            st.caption(
                f"{tool_meta['description']}  |  Risk: **{tool_meta['risk_level']}**"
            )
            target_service = st.selectbox("Target service", sorted(infra.keys()), key="runner_svc")
            if st.button("Execute Tool via SafeExecutor", use_container_width=True):
                res = client.run_tool(selected_tool, {"service": target_service})
                st.session_state.last_exec_result = res
                if res["status"] == "EXECUTED":
                    st.success(f"Executed `{selected_tool}` on `{target_service}`.")
                elif res["status"] == "AWAITING_APPROVAL":
                    st.warning(
                        f"Paused for approval: `{(res.get('approval') or {}).get('approval_id')}`"
                    )
                else:
                    st.error(res.get("error", "Execution failed"))

    with right:
        section("Last execution output", "Structured payload, verification & step log.")
        with st.container(border=True):
            if st.session_state.get("last_exec_result"):
                st.json(st.session_state.last_exec_result)
            else:
                st.info("Run a tool or trigger an incident to inspect execution telemetry.")

    section("Registered tools (`TOOL_REGISTRY`)")
    tools_df = pd.DataFrame(
        [
            {
                "Tool": t["name"],
                "Risk": t["risk_level"],
                "Type": "Remediation" if t.get("is_remediation") else "Diagnostic",
                "Description": t["description"],
            }
            for t in tools
        ]
    )
    st.dataframe(tools_df, use_container_width=True, hide_index=True)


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

    render_metrics(
        [
            {"label": "PENDING APPROVALS", "value": len(pending), "delta": "HIGH-risk queue"},
            {"label": "APPROVED", "value": approved_count, "delta": "Executed safely"},
            {"label": "REJECTED", "value": rejected_count, "delta": "Blocked actions"},
            {"label": "AUDIT EVENTS", "value": len(audit_entries), "delta": "Immutable log"},
        ]
    )

    section("Pending HIGH-risk approvals")
    if pending:
        for req in pending:
            aid = req["approval_id"]
            with st.container(border=True):
                c1, c2 = st.columns([3, 1])
                with c1:
                    st.markdown(f'<div class="incident-id">{aid} · Ticket {req["ticket_id"]}</div>', unsafe_allow_html=True)
                    st.markdown(f"**Tool:** `{req['tool_name']}` &nbsp;|&nbsp; **Params:** `{req.get('params')}`")
                    st.caption(req.get("reason", "HIGH-risk action awaiting operator confirmation."))
                with c2:
                    st.markdown(status_badge(req.get("status", "PENDING")), unsafe_allow_html=True)

                b1, b2 = st.columns(2, gap="small")
                with b1:
                    if st.button(f"Approve & Execute ({aid})", key=f"approve_{aid}", use_container_width=True):
                        res = client.approve_and_execute(aid)
                        st.session_state.last_exec_result = res
                        st.success(f"{aid} approved and executed (status={res.get('status')}).")
                        st.rerun()
                with b2:
                    if st.button(f"Reject ({aid})", key=f"reject_{aid}", use_container_width=True):
                        client.reject(aid)
                        st.warning(f"{aid} rejected and blocked.")
                        st.rerun()
    else:
        st.info("No HIGH-risk actions awaiting approval. Trigger `Payment Rollback (HIGH)` in Incidents to test.")

    section("Immutable approval audit log")
    if audit_entries:
        st.dataframe(pd.DataFrame(audit_entries), use_container_width=True, hide_index=True)
    else:
        st.info("No approval audit events recorded yet.")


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

st.markdown(
    f"""
    <div style="
        border-top: 1px solid {C["border"]};
        margin-top: 32px;
        padding: 16px 0 6px;
        text-align: center;
        color: {C["muted"]};
        font-size: 10px;
        letter-spacing: 1px;
    ">
        SENTINEL AI &nbsp; · &nbsp; HYPERION 2026 &nbsp; · &nbsp; THEME 02 (PS 2.1)
    </div>
    """,
    unsafe_allow_html=True,
)
