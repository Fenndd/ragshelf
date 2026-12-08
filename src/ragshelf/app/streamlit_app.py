"""Temporary entrypoint while the library interface is updated (T019)."""

from ragshelf.config import apply_environment, load_settings

apply_environment(load_settings())

import streamlit as st

st.info("The library interface is being updated. Use the ragshelf CLI for now.")
