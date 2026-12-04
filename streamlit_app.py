"""Root Streamlit entrypoint for SENTINEL AI (supports default Streamlit Cloud deploys)."""

from pathlib import Path
import runpy

runpy.run_path(
    str(Path(__file__).resolve().parent / "frontend" / "app.py"),
    run_name="__main__",
)
