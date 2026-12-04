import streamlit as st

THEMES = {
    "Deep Ocean": {
        "bg": "#0B1423",
        "sidebar": "#101D30",
        "card": "#14243A",
        "card2": "#1A2D45",
        "text": "#F1F5F9",
        "muted": "#9BAEC4",
        "border": "#2A3D55",
        "accent": "#55C2D9",
        "accent_soft": "#18394A",
        "button_text": "#08202A",
        "success": "#53C6A0",
        "warning": "#E8B86D",
        "danger": "#E47F88",
        "chart2": "#8C9FE8",
        "chart3": "#D5A0C9",
    },
    "Slate Violet": {
        "bg": "#14131D",
        "sidebar": "#1A1926",
        "card": "#211F30",
        "card2": "#2B2940",
        "text": "#F4F1FA",
        "muted": "#AAA4BE",
        "border": "#39354E",
        "accent": "#AA98E8",
        "accent_soft": "#37304F",
        "button_text": "#171326",
        "success": "#71C7A7",
        "warning": "#E6BB79",
        "danger": "#E88998",
        "chart2": "#78B9D0",
        "chart3": "#D69CC5",
    },
    "Cloud": {
        "bg": "#F3F6FB",
        "sidebar": "#FFFFFF",
        "card": "#FFFFFF",
        "card2": "#EAF0F8",
        "text": "#19283D",
        "muted": "#6D7D92",
        "border": "#DCE5EF",
        "accent": "#3979CE",
        "accent_soft": "#E3EFFD",
        "button_text": "#FFFFFF",
        "success": "#269B79",
        "warning": "#B77C2D",
        "danger": "#D65E6A",
        "chart2": "#8B79C8",
        "chart3": "#D68EAB",
    },
    "Forest": {
        "bg": "#101B19",
        "sidebar": "#14231F",
        "card": "#1A2C26",
        "card2": "#243B32",
        "text": "#EFF7F1",
        "muted": "#A0B9AC",
        "border": "#30483D",
        "accent": "#70C4A1",
        "accent_soft": "#244638",
        "button_text": "#10251C",
        "success": "#70C4A1",
        "warning": "#E4BC75",
        "danger": "#E18482",
        "chart2": "#8CAED1",
        "chart3": "#C8A0C7",
    },
    "Sandstone": {
        "bg": "#F3EFE7",
        "sidebar": "#FBF9F4",
        "card": "#FFFDF8",
        "card2": "#EEE8DC",
        "text": "#332E28",
        "muted": "#81766A",
        "border": "#E1D8C9",
        "accent": "#A77945",
        "accent_soft": "#F0E5D5",
        "button_text": "#FFFFFF",
        "success": "#58866A",
        "warning": "#B17A32",
        "danger": "#BE6260",
        "chart2": "#8298B9",
        "chart3": "#B88BA1",
    },
    "Graphite": {
        "bg": "#171A1F",
        "sidebar": "#1D2229",
        "card": "#242A32",
        "card2": "#2D343E",
        "text": "#F0F2F5",
        "muted": "#A3ADB9",
        "border": "#3A424D",
        "accent": "#AEBBCB",
        "accent_soft": "#343E4A",
        "button_text": "#171A1F",
        "success": "#70B99D",
        "warning": "#D7B36F",
        "danger": "#D98289",
        "chart2": "#8CA5D5",
        "chart3": "#C69DBB",
    },
}


def render_sidebar(backend_online: bool = False, pending_count: int = 0):
    with st.sidebar:
        st.markdown(
            """
            <div class="brand-area">
                <div class="brand-mark">S</div>
                <div>
                    <div class="brand-name">SENTINEL AI</div>
                    <div class="brand-caption">INCIDENT INTELLIGENCE</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown('<div class="sidebar-label">APPEARANCE</div>', unsafe_allow_html=True)

        theme_name = st.selectbox(
            "Choose your theme",
            list(THEMES.keys()),
            key="theme_choice",
            label_visibility="collapsed",
        )

        st.markdown('<div class="sidebar-label">WORKSPACE</div>', unsafe_allow_html=True)

        approval_label = (
            f"Audit & Approvals ({pending_count})" if pending_count > 0 else "Audit & Approvals"
        )
        nav_options = [
            "Command Center",
            "Incidents",
            "Agent Monitor",
            "Runbook Library",
            approval_label,
        ]

        selected = st.radio(
            "Navigation",
            nav_options,
            label_visibility="collapsed",
        )
        page = "Audit & Approvals" if selected.startswith("Audit & Approvals") else selected

        mode_text = "FastAPI Backend Connected" if backend_online else "Standalone Engine Active"
        st.markdown(
            f"""
            <div class="sidebar-bottom">
                <div class="online-indicator">
                    <span class="online-dot"></span>
                    {mode_text}
                </div>
                <div class="sidebar-version">HYPERION 2026 · PS 2.1</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    return page, theme_name, THEMES[theme_name]
