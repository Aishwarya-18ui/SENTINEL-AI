import streamlit as st
import pandas as pd


def render_incident_table(incidents):
    if not incidents:
        st.info("No incidents match the selected filters.")
        return

    df = pd.DataFrame(incidents)

    preferred_columns = [
        "ID",
        "Title",
        "Category",
        "Priority",
        "Status",
        "Created",
    ]

    visible_columns = [
        column for column in preferred_columns
        if column in df.columns
    ]

    st.dataframe(
        df[visible_columns] if visible_columns else df,
        use_container_width=True,
        hide_index=True,
    )