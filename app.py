import sqlite3
from pathlib import Path

import streamlit as st

from components.views import VIEWS
from config.settings import Settings
from database.store import Store
from services.workflow import Workflow

st.set_page_config(page_title="CivicInvoice AI", page_icon="◈", layout="wide")
st.markdown(Path(__file__).with_name("components").joinpath("style.css").read_text(encoding="utf-8"), unsafe_allow_html=True)

try:
    cfg = Settings()
    store = Store(cfg.storage)
    store.initialize()
except (OSError, RuntimeError, ValueError, ArithmeticError, sqlite3.Error) as exc:
    st.error(f"Application setup failed. Check storage permissions and configuration. ({type(exc).__name__})")
    st.stop()

with st.sidebar:
    st.markdown("### ◈ CivicInvoice AI")
    st.caption("COUNCIL ACCOUNTS")
    st.divider()
    page = st.radio("Workspace navigation", VIEWS, key="page", label_visibility="collapsed")
    st.divider()
    st.caption("Public synthetic demo" if cfg.demo_public else "Local review workspace")
    st.caption("Review records only · No payment connection")
    if cfg.demo_public:
        st.sidebar.page_link("https://github.com/adityavarmaaa/civicinvoice-ai", label="View project source")

if "notice" in st.session_state:
    kind, message = st.session_state.pop("notice")
    getattr(st, kind)(message)

try:
    VIEWS[page](Workflow(store, cfg))
except (OSError, sqlite3.Error):
    st.error("The workspace could not read its local files or database. Check storage permissions and try again.")
