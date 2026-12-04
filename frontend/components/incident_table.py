import pandas as pd
import streamlit as st


def render_incident_table(incidents):
    if not incidents:
        st.info("No incidents match the selected filters.")
        return

    df = pd.DataFrame(incidents)

    preferred_columns = [
        "ID",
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

    st.dataframe(
        display_df,
        use_container_width=True,
        hide_index=True,
        column_config={
            "ID": st.column_config.TextColumn("Ticket ID", width="small"),
            "Title": st.column_config.TextColumn("Incident", width="large"),
            "Service": st.column_config.TextColumn("Service", width="medium"),
            "Category": st.column_config.TextColumn("Category", width="small"),
            "Priority": st.column_config.TextColumn("Severity", width="small"),
            "Status": st.column_config.TextColumn("Status", width="small"),
            "Runbook": st.column_config.TextColumn("Runbook", width="small"),
            "Created": st.column_config.TextColumn("Time", width="small"),
        },
    )
