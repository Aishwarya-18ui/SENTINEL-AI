import pandas as pd
import streamlit as st


def render_incident_table(
    incidents,
    key: str = "incident_table",
    selectable: bool = True,
):
    if not incidents:
        st.info("No incidents match the selected filters.")
        return None

    df = pd.DataFrame(incidents)
    if "is_sample" in df.columns:
        df["Source"] = df["is_sample"].map(lambda v: "Sample" if bool(v) else "Live")
    else:
        df["Source"] = "Live"

    preferred_columns = [
        "ID",
        "Source",
        "Title",
        "Service",
        "Category",
        "Priority",
        "Status",
        "Runbook",
        "Created",
    ]

    visible_columns = [column for column in preferred_columns if column in df.columns]
    display_df = df[visible_columns] if visible_columns else df

    event = st.dataframe(
        display_df,
        key=key,
        width="stretch",
        hide_index=True,
        on_select="rerun" if selectable else "ignore",
        selection_mode="single-row",
        column_config={
            "ID": st.column_config.TextColumn("Ticket ID", width="small"),
            "Source": st.column_config.TextColumn("Source", width="small"),
            "Title": st.column_config.TextColumn("Incident", width="large"),
            "Service": st.column_config.TextColumn("Service", width="medium"),
            "Category": st.column_config.TextColumn("Category", width="small"),
            "Priority": st.column_config.TextColumn("Severity", width="small"),
            "Status": st.column_config.TextColumn("Status", width="small"),
            "Runbook": st.column_config.TextColumn("Runbook", width="small"),
            "Created": st.column_config.TextColumn("Time", width="small"),
        },
    )

    if selectable and event is not None:
        rows = getattr(getattr(event, "selection", None), "rows", None) or []
        if rows:
            idx = rows[0]
            if 0 <= idx < len(display_df) and "ID" in display_df.columns:
                return str(display_df.iloc[idx]["ID"])
    return None
