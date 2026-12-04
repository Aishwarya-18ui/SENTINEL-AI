import streamlit as st
import pandas as pd
import altair as alt

from datetime import datetime, timedelta
from components.sidebar import render_sidebar
from components.metrics import render_metrics
from components.incident_table import render_incident_table


# ---------------------------------------------------------
# PAGE CONFIGURATION
# ---------------------------------------------------------

st.set_page_config(
    page_title="SENTINEL AI | Operations",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)


# ---------------------------------------------------------
# SESSION STATE
# ---------------------------------------------------------

def initialize_state():
    defaults = {
        "incidents": [
            {
                "ID": "INC-4587",
                "Title": "VPN connection failure",
                "Category": "Network",
                "Priority": "High",
                "Status": "Investigating",
                "Created": "10:30 AM",
                "Description": "Users are unable to connect to the corporate VPN.",
                "Assigned Agent": "Network Agent",
            },
            {
                "ID": "INC-4588",
                "Title": "Application service unavailable",
                "Category": "Application",
                "Priority": "Medium",
                "Status": "Resolved",
                "Created": "10:15 AM",
                "Description": "Application service became temporarily unavailable.",
                "Assigned Agent": "Application Agent",
            },
            {
                "ID": "INC-4589",
                "Title": "Database connection timeout",
                "Category": "Database",
                "Priority": "Critical",
                "Status": "Escalated",
                "Created": "09:45 AM",
                "Description": "Database requests are experiencing connection timeouts.",
                "Assigned Agent": "Database Agent",
            },
        ],
        "logs": [
            {
                "time": "10:30 AM",
                "message": "Network incident detected.",
                "type": "Detection",
            },
            {
                "time": "10:32 AM",
                "message": "Diagnostic agent started investigation.",
                "type": "Agent",
            },
            {
                "time": "10:35 AM",
                "message": "Root cause analysis in progress.",
                "type": "Analysis",
            },
        ],
        "counter": 4590,
        "approvals": [],
    }

    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


initialize_state()


# ---------------------------------------------------------
# THEME
# ---------------------------------------------------------

page, theme_name, C = render_sidebar()

alt.themes.enable("none")


# ---------------------------------------------------------
# GLOBAL CSS
# ---------------------------------------------------------

st.markdown(
    f"""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=Inter:wght@400;500;600;700&family=Outfit:wght@400;500;600;700;800&display=swap');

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

    [data-testid="stHeader"] {{
        background: var(--bg);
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
        padding: 16px 4px 25px;
    }}

    .brand-mark {{
        width: 43px;
        height: 43px;
        border-radius: 13px;
        display: flex;
        align-items: center;
        justify-content: center;
        background: var(--accent-soft);
        color: var(--accent);
        font-family: 'Outfit', sans-serif;
        font-size: 24px;
        font-weight: 800;
        border: 1px solid var(--border);
    }}

    .brand-name {{
        font-family: 'Outfit', sans-serif;
        font-size: 18px;
        font-weight: 800;
        letter-spacing: .6px;
        color: var(--text);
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
        margin: 20px 0 10px 4px;
    }}

    .sidebar-bottom {{
        border-top: 1px solid var(--border);
        margin-top: 30px;
        padding-top: 18px;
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
    }}

    .sidebar-version {{
        color: var(--muted);
        font-size: 9px;
        letter-spacing: 1px;
        margin-top: 12px;
    }}

    h1, h2, h3, h4 {{
        font-family: 'Outfit', sans-serif !important;
        color: var(--text) !important;
        font-weight: 700 !important;
        letter-spacing: -.35px;
    }}

    p, label, span, div {{
        font-family: 'Inter', sans-serif;
    }}

    .page-eyebrow {{
        color: var(--accent);
        font-size: 10px;
        font-weight: 700;
        letter-spacing: 1.7px;
        margin-bottom: 8px;
    }}

    .page-title {{
        font-family: 'Outfit', sans-serif;
        font-size: 34px;
        font-weight: 700;
        letter-spacing: -1px;
        color: var(--text);
        line-height: 1.15;
        margin-bottom: 8px;
    }}

    .page-subtitle {{
        color: var(--muted);
        font-size: 13px;
        margin-bottom: 24px;
    }}

    .section-heading {{
        font-family: 'Outfit', sans-serif;
        font-size: 18px;
        font-weight: 650;
        color: var(--text);
        margin: 26px 0 13px;
    }}

    .section-caption {{
        color: var(--muted);
        font-size: 11px;
        margin-top: -9px;
        margin-bottom: 14px;
    }}

    [data-testid="stMetric"] {{
        background: var(--card);
        border: 1px solid var(--border);
        border-radius: 15px;
        padding: 17px 18px;
        box-shadow: 0 5px 18px rgba(0,0,0,.045);
        transition: transform .18s ease, border-color .18s ease;
    }}

    [data-testid="stMetric"]:hover {{
        transform: translateY(-3px);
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
        font-size: 29px !important;
        font-weight: 700 !important;
    }}

    [data-testid="stMetricDelta"] {{
        font-size: 10px !important;
    }}

    .announcement {{
        background: var(--accent-soft);
        border: 1px solid var(--border);
        border-left: 4px solid var(--accent);
        border-radius: 12px;
        padding: 14px 17px;
        color: var(--text);
        font-size: 12px;
        margin: 20px 0 22px;
    }}

    .content-card {{
        background: var(--card);
        border: 1px solid var(--border);
        border-radius: 15px;
        padding: 17px;
        margin-bottom: 12px;
        transition: transform .18s ease, border-color .18s ease;
    }}

    .content-card:hover {{
        transform: translateY(-2px);
        border-color: var(--accent);
    }}

    .card-title {{
        font-family: 'Outfit', sans-serif;
        font-size: 14px;
        font-weight: 650;
        color: var(--text);
    }}

    .card-description {{
        font-size: 11px;
        color: var(--muted);
        line-height: 1.6;
        margin-top: 5px;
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
    }}

    .stButton > button {{
        background: var(--accent);
        color: {C["button_text"]};
        border: 1px solid var(--accent);
        border-radius: 9px;
        font-weight: 650;
        min-height: 39px;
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
        padding: 17px;
    }}

    [data-testid="stRadio"] label {{
        color: var(--text);
    }}

    hr {{
        border-color: var(--border);
    }}

    .stAlert {{
        border-radius: 10px;
    }}

    footer, #MainMenu {{
        visibility: hidden;
    }}
    </style>
    """,
    unsafe_allow_html=True,
)


# ---------------------------------------------------------
# COMMON HELPERS
# ---------------------------------------------------------

def header(eyebrow, title, subtitle):
    st.markdown(
        f"""
        <div class="page-eyebrow">{eyebrow}</div>
        <div class="page-title">{title}</div>
        <div class="page-subtitle">{subtitle}</div>
        """,
        unsafe_allow_html=True,
    )


def section(title, caption=None):
    st.markdown(
        f'<div class="section-heading">{title}</div>',
        unsafe_allow_html=True,
    )
    if caption:
        st.markdown(
            f'<div class="section-caption">{caption}</div>',
            unsafe_allow_html=True,
        )


def add_log(message, log_type="Activity"):
    st.session_state.logs.insert(
        0,
        {
            "time": datetime.now().strftime("%I:%M %p"),
            "message": message,
            "type": log_type,
        },
    )


def count_priority(priority):
    return sum(
        1 for item in st.session_state.incidents
        if item["Priority"] == priority
    )


def make_chart_theme():
    return {
        "config": {
            "background": C["card"],
            "view": {
                "stroke": "transparent",
            },
            "axis": {
                "labelColor": C["muted"],
                "titleColor": C["muted"],
                "gridColor": C["border"],
                "domainColor": C["border"],
                "tickColor": C["border"],
                "labelFont": "Inter",
                "titleFont": "Inter",
                "labelFontSize": 10,
                "titleFontSize": 11,
            },
            "legend": {
                "labelColor": C["text"],
                "titleColor": C["muted"],
                "labelFont": "Inter",
                "titleFont": "Inter",
                "labelFontSize": 10,
            },
            "title": {
                "color": C["text"],
                "font": "Outfit",
                "fontSize": 14,
                "fontWeight": 600,
            },
        }
    }


alt.themes.register("sentinel", make_chart_theme)
alt.themes.enable("sentinel")


# ---------------------------------------------------------
# CHARTS
# ---------------------------------------------------------

def incident_trend_chart():
    today = datetime.now().date()

    trend = pd.DataFrame(
        {
            "Date": [
                (today - timedelta(days=6 - i)).strftime("%a")
                for i in range(7)
            ],
            "Incidents": [4, 7, 5, 9, 6, 11, len(st.session_state.incidents)],
            "Resolved": [2, 4, 3, 6, 4, 7, 1],
        }
    )

    melted = trend.melt(
        id_vars="Date",
        var_name="Metric",
        value_name="Count",
    )

    chart = (
        alt.Chart(melted)
        .mark_area(
            line={"strokeWidth": 2.5},
            opacity=0.20,
            interpolate="monotone",
            point=alt.OverlayMarkDef(size=55, filled=True),
        )
        .encode(
            x=alt.X("Date:N", title=None, sort=None),
            y=alt.Y("Count:Q", title="Incidents", scale=alt.Scale(zero=True)),
            color=alt.Color(
                "Metric:N",
                scale=alt.Scale(
                    domain=["Incidents", "Resolved"],
                    range=[C["accent"], C["chart2"]],
                ),
                legend=alt.Legend(orient="top"),
            ),
            tooltip=["Date", "Metric", "Count"],
        )
        .properties(height=245)
    )

    st.altair_chart(chart, use_container_width=True)


def priority_donut_chart():
    priority_order = ["Critical", "High", "Medium", "Low"]

    data = pd.DataFrame(
        {
            "Priority": priority_order,
            "Count": [count_priority(p) for p in priority_order],
        }
    )

    if data["Count"].sum() == 0:
        st.info("No incident priority data available.")
        return

    chart = (
        alt.Chart(data)
        .mark_arc(
            innerRadius=65,
            outerRadius=105,
            cornerRadius=5,
            padAngle=0.035,
        )
        .encode(
            theta=alt.Theta("Count:Q"),
            color=alt.Color(
                "Priority:N",
                scale=alt.Scale(
                    domain=priority_order,
                    range=[
                        C["danger"],
                        C["warning"],
                        C["chart2"],
                        C["success"],
                    ],
                ),
                legend=alt.Legend(orient="bottom", direction="horizontal"),
            ),
            tooltip=["Priority", "Count"],
        )
        .properties(height=260)
    )

    st.altair_chart(chart, use_container_width=True)


def category_chart():
    data = (
        pd.DataFrame(st.session_state.incidents)
        .groupby("Category")
        .size()
        .reset_index(name="Incidents")
        .sort_values("Incidents", ascending=True)
    )

    if data.empty:
        st.info("No category data available.")
        return

    chart = (
        alt.Chart(data)
        .mark_bar(
            cornerRadiusEnd=6,
            height=24,
        )
        .encode(
            x=alt.X("Incidents:Q", title=None),
            y=alt.Y("Category:N", title=None, sort="-x"),
            color=alt.Color(
                "Category:N",
                scale=alt.Scale(
                    range=[
                        C["accent"],
                        C["chart2"],
                        C["chart3"],
                        C["success"],
                        C["warning"],
                    ]
                ),
                legend=None,
            ),
            tooltip=["Category", "Incidents"],
        )
        .properties(height=190)
    )

    st.altair_chart(chart, use_container_width=True)


def status_donut_chart():
    data = (
        pd.DataFrame(st.session_state.incidents)
        .groupby("Status")
        .size()
        .reset_index(name="Count")
    )

    if data.empty:
        st.info("No status data available.")
        return

    chart = (
        alt.Chart(data)
        .mark_arc(
            innerRadius=55,
            outerRadius=90,
            cornerRadius=4,
            padAngle=0.03,
        )
        .encode(
            theta=alt.Theta("Count:Q"),
            color=alt.Color(
                "Status:N",
                scale=alt.Scale(
                    range=[
                        C["accent"],
                        C["success"],
                        C["warning"],
                        C["danger"],
                        C["chart2"],
                    ]
                ),
                legend=alt.Legend(orient="bottom"),
            ),
            tooltip=["Status", "Count"],
        )
        .properties(height=230)
    )

    st.altair_chart(chart, use_container_width=True)


# ---------------------------------------------------------
# COMMAND CENTER
# ---------------------------------------------------------

def show_command_center():
    header(
        "OPERATIONS / OVERVIEW",
        "Good day, Operator.",
        "Here's what's happening across your incident operations.",
    )

    incidents = st.session_state.incidents

    total = len(incidents)
    active = sum(
        1 for item in incidents
        if item["Status"] not in ["Resolved", "Closed"]
    )
    critical = count_priority("Critical")
    resolved = sum(
        1 for item in incidents
        if item["Status"] == "Resolved"
    )

    render_metrics(
        [
            {"label": "TOTAL INCIDENTS", "value": total, "delta": "All recorded"},
            {"label": "ACTIVE INCIDENTS", "value": active, "delta": "Needs attention"},
            {"label": "CRITICAL ALERTS", "value": critical, "delta": "Priority watch"},
            {"label": "RESOLVED", "value": resolved, "delta": "Closed successfully"},
        ]
    )

    st.markdown(
        """
        <div class="announcement">
            <strong>● System operational</strong>
            &nbsp; Monitoring is active. Review escalated incidents and pending actions.
        </div>
        """,
        unsafe_allow_html=True,
    )

    section("Incident activity", "A seven-day sample view of incident volume and resolutions.")

    incident_trend_chart()

    left, right = st.columns(2)

    with left:
        section("Severity distribution")
        priority_donut_chart()

    with right:
        section("Incident status")
        status_donut_chart()

    section("Incidents by category")
    category_chart()

    section("Live incident queue", "Most recently recorded incidents.")
    render_incident_table(incidents[:5])

    section("Recent agent activity")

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


# ---------------------------------------------------------
# INCIDENT MANAGEMENT
# ---------------------------------------------------------

def show_incidents():
    header(
        "OPERATIONS / INCIDENTS",
        "Incident Management",
        "Create, investigate, filter and manage reported incidents.",
    )

    with st.expander("＋  Create a new incident"):
        with st.form("create_incident_form", clear_on_submit=True):
            title = st.text_input("Incident title")
            description = st.text_area("Description")

            col1, col2 = st.columns(2)

            with col1:
                category = st.selectbox(
                    "Category",
                    ["Network", "Application", "Database", "Security", "Hardware", "Other"],
                )

            with col2:
                priority = st.selectbox(
                    "Priority",
                    ["Low", "Medium", "High", "Critical"],
                    index=1,
                )

            submitted = st.form_submit_button(
                "Create incident",
                use_container_width=True,
            )

            if submitted:
                if not title.strip():
                    st.error("Please enter an incident title.")
                else:
                    incident_id = f'INC-{st.session_state.counter}'

                    st.session_state.incidents.insert(
                        0,
                        {
                            "ID": incident_id,
                            "Title": title.strip(),
                            "Category": category,
                            "Priority": priority,
                            "Status": "Open",
                            "Created": datetime.now().strftime("%I:%M %p"),
                            "Description": description.strip(),
                            "Assigned Agent": "Unassigned",
                        },
                    )

                    st.session_state.counter += 1
                    add_log(f"New incident {incident_id} created.", "Incident Created")

                    st.success(f"{incident_id} created successfully.")
                    st.rerun()

    section("Find an incident")

    c1, c2, c3 = st.columns(3)

    with c1:
        search = st.text_input("Search", placeholder="Incident ID or title")

    with c2:
        status_filter = st.selectbox(
            "Status",
            ["All", "Open", "Investigating", "Escalated", "Resolved", "Closed"],
        )

    with c3:
        priority_filter = st.selectbox(
            "Priority",
            ["All", "Critical", "High", "Medium", "Low"],
        )

    filtered = st.session_state.incidents

    if search:
        filtered = [
            item for item in filtered
            if search.lower() in item["ID"].lower()
            or search.lower() in item["Title"].lower()
        ]

    if status_filter != "All":
        filtered = [
            item for item in filtered
            if item["Status"] == status_filter
        ]

    if priority_filter != "All":
        filtered = [
            item for item in filtered
            if item["Priority"] == priority_filter
        ]

    section(f"Incident records · {len(filtered)}")
    render_incident_table(filtered)

    section("Incident details")

    if filtered:
        choices = {
            f'{item["ID"]} — {item["Title"]}': item
            for item in filtered
        }

        selected_label = st.selectbox(
            "Choose an incident to inspect",
            list(choices.keys()),
        )

        selected = choices[selected_label]

        with st.container(border=True):
            st.markdown(
                f'<div class="incident-id">{selected["ID"]}</div>',
                unsafe_allow_html=True,
            )

            st.subheader(selected["Title"])

            a, b, c = st.columns(3)
            a.write(f'**Priority:** {selected["Priority"]}')
            b.write(f'**Status:** {selected["Status"]}')
            c.write(f'**Category:** {selected["Category"]}')

            st.write("**Description**")
            st.write(selected.get("Description", "No description provided."))
            st.write(f'**Assigned Agent:** {selected.get("Assigned Agent", "Unassigned")}')

            statuses = [
                "Open",
                "Investigating",
                "Escalated",
                "Resolved",
                "Closed",
            ]

            current_status = (
                selected["Status"]
                if selected["Status"] in statuses
                else "Open"
            )

            new_status = st.selectbox(
                "Update status",
                statuses,
                index=statuses.index(current_status),
                key=f'status_{selected["ID"]}',
            )

            if st.button("Save status", key=f'save_{selected["ID"]}'):
                selected["Status"] = new_status
                add_log(
                    f'{selected["ID"]} status changed to {new_status}.',
                    "Status Updated",
                )
                st.success("Incident status updated.")
                st.rerun()
    else:
        st.info("No incidents match your filters.")


# ---------------------------------------------------------
# AGENT MONITOR
# ---------------------------------------------------------

def show_agent_monitor():
    header(
        "AUTOMATION / AGENTS",
        "Agent Monitor",
        "Track the health and execution of your AI incident agents.",
    )

    render_metrics(
        [
            {"label": "REGISTERED AGENTS", "value": "04", "delta": "Configured"},
            {"label": "ONLINE AGENTS", "value": "03", "delta": "Operational"},
            {"label": "ACTIVITY EVENTS", "value": len(st.session_state.logs), "delta": "Recorded"},
        ]
    )

    section("Agent status")

    agents = [
        ("Detection Agent", "Monitors and identifies incoming alerts.", "Online"),
        ("Diagnostic Agent", "Investigates incident causes.", "Online"),
        ("Resolution Agent", "Prepares remediation recommendations.", "Online"),
        ("Escalation Agent", "Handles high-priority incident escalation.", "Standby"),
    ]

    for name, description, status in agents:
        with st.container(border=True):
            a, b = st.columns([4, 1])
            a.markdown(f"**{name}**")
            a.caption(description)

            if status == "Online":
                b.success(status)
            else:
                b.warning(status)

    section("AI incident workflow", "The typical journey from detection to verification.")

    stages = [
        ("01", "Detection", "Incoming incident identified", "Complete"),
        ("02", "Diagnosis", "Issue and root cause analyzed", "Complete"),
        ("03", "Decision", "Recommended action selected", "Active"),
        ("04", "Resolution", "Remediation action prepared", "Waiting"),
        ("05", "Verification", "Resolution outcome checked", "Waiting"),
    ]

    for number, title, description, state in stages:
        with st.container(border=True):
            a, b, c = st.columns([0.6, 4, 1])

            a.markdown(
                f'<div class="incident-id">{number}</div>',
                unsafe_allow_html=True,
            )
            b.markdown(f"**{title}**")
            b.caption(description)

            if state == "Complete":
                c.success(state)
            elif state == "Active":
                c.info(state)
            else:
                c.caption(state)

    section("Execution history")

    if st.session_state.logs:
        st.dataframe(
            pd.DataFrame(st.session_state.logs),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No execution history available.")


# ---------------------------------------------------------
# RUNBOOK LIBRARY
# ---------------------------------------------------------

def show_runbooks():
    header(
        "KNOWLEDGE / PROCEDURES",
        "Runbook Library",
        "A searchable collection of standard incident response procedures.",
    )

    runbooks = [
        {
            "name": "VPN Connection Failure",
            "category": "Network",
            "description": "Diagnose and resolve VPN connectivity issues.",
            "steps": [
                "Check VPN gateway availability.",
                "Verify user authentication.",
                "Check network connectivity.",
                "Review VPN service logs.",
                "Restart the VPN service if approved.",
                "Verify that the user can reconnect.",
            ],
        },
        {
            "name": "Application Service Unavailable",
            "category": "Application",
            "description": "Investigate unavailable application services.",
            "steps": [
                "Check application health status.",
                "Review application logs.",
                "Verify dependent services.",
                "Check resource utilization.",
                "Restart the service if approved.",
                "Confirm application availability.",
            ],
        },
        {
            "name": "Database Connection Timeout",
            "category": "Database",
            "description": "Investigate database connection failures.",
            "steps": [
                "Check database server availability.",
                "Review active database connections.",
                "Check connection pool utilization.",
                "Inspect database error logs.",
                "Escalate persistent database failures.",
                "Verify database connectivity.",
            ],
        },
        {
            "name": "High CPU Utilization",
            "category": "Infrastructure",
            "description": "Investigate unusual CPU utilization.",
            "steps": [
                "Identify processes consuming CPU.",
                "Review system resource metrics.",
                "Check for unusual activity.",
                "Identify the responsible service.",
                "Apply approved remediation.",
                "Monitor CPU utilization.",
            ],
        },
        {
            "name": "Security Alert Investigation",
            "category": "Security",
            "description": "Initial response procedure for security alerts.",
            "steps": [
                "Validate the security alert.",
                "Identify affected systems.",
                "Review relevant security logs.",
                "Escalate suspected threats.",
                "Follow the organization's response process.",
                "Document investigation findings.",
            ],
        },
    ]

    search = st.text_input(
        "Search runbooks",
        placeholder="Try Network, Database or Security",
    )

    visible = [
        item for item in runbooks
        if search.lower() in item["name"].lower()
        or search.lower() in item["category"].lower()
    ]

    st.caption(f"{len(visible)} procedures available")

    for item in visible:
        with st.expander(f'{item["name"]}  ·  {item["category"]}'):
            st.write(item["description"])
            st.markdown("**Response procedure**")

            for i, step in enumerate(item["steps"], start=1):
                st.markdown(f"{i}. {step}")


# ---------------------------------------------------------
# AUDIT AND APPROVALS
# ---------------------------------------------------------

def show_audit_approvals():
    header(
        "GOVERNANCE / CONTROL",
        "Audit & Approvals",
        "Review incident actions and maintain a clear decision history.",
    )

    pending = [
        item for item in st.session_state.incidents
        if item["Status"] in ["Escalated", "Investigating"]
    ]

    approved = sum(
        1 for item in st.session_state.approvals
        if item["decision"] == "Approved"
    )

    rejected = sum(
        1 for item in st.session_state.approvals
        if item["decision"] == "Rejected"
    )

    render_metrics(
        [
            {"label": "PENDING REVIEW", "value": len(pending), "delta": "Awaiting review"},
            {"label": "APPROVED", "value": approved, "delta": "Accepted decisions"},
            {"label": "REJECTED", "value": rejected, "delta": "Declined decisions"},
        ]
    )

    section("Pending reviews")

    if pending:
        for incident in pending:
            with st.expander(
                f'{incident["ID"]} — {incident["Title"]}'
            ):
                st.write(f'**Priority:** {incident["Priority"]}')
                st.write(f'**Status:** {incident["Status"]}')
                st.write(incident.get("Description", "No description provided."))

                with st.form(f'approval_{incident["ID"]}'):
                    decision = st.radio(
                        "Decision",
                        ["Approved", "Rejected"],
                        horizontal=True,
                    )

                    note = st.text_area("Reviewer note")

                    submitted = st.form_submit_button(
                        "Submit decision",
                        use_container_width=True,
                    )

                    if submitted:
                        st.session_state.approvals.insert(
                            0,
                            {
                                "Incident ID": incident["ID"],
                                "Incident": incident["Title"],
                                "decision": decision,
                                "note": note,
                                "reviewed_at": datetime.now().strftime(
                                    "%d %b %Y, %I:%M %p"
                                ),
                            },
                        )

                        add_log(
                            f'{incident["ID"]} review decision: {decision}.',
                            "Approval Review",
                        )

                        st.success(f"Decision recorded: {decision}")
                        st.rerun()
    else:
        st.info("There are no incidents awaiting review.")

    section("Approval history")

    if st.session_state.approvals:
        history = [
            {
                "Incident ID": item["Incident ID"],
                "Incident": item["Incident"],
                "Decision": item["decision"],
                "Reviewer Note": item["note"],
                "Reviewed At": item["reviewed_at"],
            }
            for item in st.session_state.approvals
        ]

        st.dataframe(
            pd.DataFrame(history),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No approval decisions recorded yet.")

    section("Audit activity")

    if st.session_state.logs:
        st.dataframe(
            pd.DataFrame(st.session_state.logs),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No audit activity recorded.")


# ---------------------------------------------------------
# PAGE ROUTER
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


# ---------------------------------------------------------
# FOOTER
# ---------------------------------------------------------

st.markdown(
    f"""
    <div style="
        border-top:1px solid {C["border"]};
        margin-top:35px;
        padding:18px 0 8px;
        text-align:center;
        color:{C["muted"]};
        font-size:10px;
        letter-spacing:1px;
    ">
        SENTINEL AI &nbsp; · &nbsp; HYPERION 2026
        &nbsp; · &nbsp; INCIDENT INTELLIGENCE
    </div>
    """,
    unsafe_allow_html=True,
)