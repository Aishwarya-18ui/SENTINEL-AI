import streamlit as st


def render_metrics(metrics):
    if not metrics:
        return
    columns = st.columns(len(metrics), gap="medium")

    for column, metric in zip(columns, metrics):
        with column:
            st.metric(
                label=metric["label"],
                value=metric["value"],
                delta=metric.get("delta"),
                delta_color=metric.get("delta_color", "off"),
                help=metric.get("help"),
            )
