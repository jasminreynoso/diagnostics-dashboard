"""Reusable UI components for dashboard."""

from __future__ import annotations

from typing import List

import pandas as pd
import streamlit as st


def warning_missing(files: List[str]) -> None:
    if files:
        st.warning("Missing outputs: " + ", ".join(files))


def highlight_verdict(row: pd.Series) -> List[str]:
    color = "background-color: #d4f4dd" if row.get("Verdict") == "PASS" else "background-color: #f8d7da"
    return [color] * len(row)
