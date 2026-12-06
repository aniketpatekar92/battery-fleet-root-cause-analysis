"""Optional Streamlit dashboard over the results folder.
Run:  pip install streamlit && streamlit run app.py
"""
from pathlib import Path

import pandas as pd
import streamlit as st

OUT = Path(__file__).parent / "results"
st.set_page_config(page_title="Battery fleet RCA", layout="wide")
st.title("Battery fleet root-cause dashboard (NASA RW lab data, not Megapack)")
cs = pd.read_csv(OUT / "cell_features.csv")
sc = pd.read_csv(OUT / "anomaly_scores.csv")
cp = pd.read_csv(OUT / "checkpoints.csv")
parts = st.multiselect("Cohorts (parts)", sorted(cs["part"].unique()), default=sorted(cs["part"].unique()))
sub = cp[cp["part"].isin(parts)]
st.subheader("SOH vs equivalent full cycles")
st.line_chart(sub.pivot_table(index="efc", columns="cell", values="soh").interpolate(limit_area="inside"))
st.subheader("Watch / alert list")
st.dataframe(sc[sc["level"].isin(["alert", "watch"]) & sc["part"].isin(parts)])
st.subheader("Cohort table")
st.dataframe(pd.read_csv(OUT / "cohort_table.csv"))
pb = sorted((OUT / "playbooks").glob("*.md"))
if pb:
    choice = st.selectbox("Playbook", [p.name for p in pb])
    st.markdown((OUT / "playbooks" / choice).read_text())
