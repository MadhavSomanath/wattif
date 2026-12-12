"""WattIf dashboard. Run from the repo root: uv run streamlit run app/streamlit_app.py"""
import streamlit as st

from wattif.ui import CARD

st.set_page_config(page_title="WattIf", page_icon="⚡", layout="wide")
st.html(f'<style>[class*="st-key-card-"] {{background: {CARD}}} .block-container {{padding-top: 4.5rem; max-width: 1240px}}</style>')
st.navigation([
    st.Page("overview.py", title="Overview", icon=":material/visibility:", default=True),
    st.Page("decide.py", title="Decide", icon=":material/edit_calendar:"),
    st.Page("track_record.py", title="Track record", icon=":material/fact_check:"),
], position="top").run()
