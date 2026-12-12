"""WattIf dashboard. Run from the repo root: uv run streamlit run app/streamlit_app.py"""
import streamlit as st

from wattif.ui import CARD

st.set_page_config(page_title="WattIf", page_icon="⚡", layout="wide")
st.html(f"""<style>
[class*="st-key-card-"] {{background: {CARD}}}
.block-container {{padding-top: 4.5rem; max-width: 1240px}}
[data-testid="stMetricValue"] {{font-size: clamp(1.35rem, 2.6vw, 2.25rem)}}
/* Once, when a page opens: cards settle in, then the charts draw from left to right. */
@media (prefers-reduced-motion: no-preference) {{
  @keyframes settle {{from {{opacity: 0; transform: translateY(10px)}}}}
  @keyframes unfold {{from {{clip-path: inset(0 100% 0 0)}} to {{clip-path: inset(0 0 0 0)}}}}
  [class*="st-key-card-"], [data-testid="stMetric"] {{animation: settle .5s cubic-bezier(.25,.8,.25,1) backwards}}
  [data-testid="stVegaLiteChart"] {{animation: unfold 1.1s cubic-bezier(.45,0,.1,1) .15s backwards}}
  .stButton button {{transition: transform .15s ease-out}}
  .stButton button:active {{transform: scale(.97)}}
}}
</style>""")
st.navigation([
    st.Page("overview.py", title="Overview", icon=":material/visibility:", default=True),
    st.Page("decide.py", title="Decide", icon=":material/edit_calendar:"),
    st.Page("track_record.py", title="Track record", icon=":material/fact_check:"),
], position="top").run()
st.caption("Supported by National Energy SO Open Data. Contains BMRS data © Elexon Limited copyright and database right 2026. "
           "[Weather data by Open-Meteo.com](https://open-meteo.com/), adapted ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)).")
