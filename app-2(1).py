import streamlit as st
import pandas as pd

# Page Configuration
st.set_page_config(page_title="NIST CSF 2.0 Assessment Tool", layout="wide")

st.title("🛡️ Student Org NIST CSF 2.0 Risk Dashboard")
st.subheader("Interactive Governance, Risk & Remediation Simulator")


def load_assessment_sheet(source):
    df = pd.read_excel(source, sheet_name="Assessment", skiprows=2)
    df = df.dropna(subset=["Control ID"]).copy()
    df = df.rename(
        columns={
            "NIST Function": "Function",
            "Control ID": "Subcategory ID",
            "Maturity Rating (0-3)": "Rating",
            "Mandatory Evidence & Audit Notes": "Evidence & Notes",
        }
    )
    # Safely convert ratings to integers (defaults blank/unrated cells to 0 during testing)
    df["Rating"] = pd.to_numeric(df["Rating"], errors="coerce").fillna(0).astype(int)
    df["Rating"] = df["Rating"].clip(lower=0, upper=3)

    # Fill blank notes so UI components display cleanly
    if "Evidence & Notes" not in df.columns:
        df["Evidence & Notes"] = "No evidence notes entered yet."
    else:
        df["Evidence & Notes"] = df["Evidence & Notes"].fillna("No evidence notes entered yet.").astype(str)

    return df.reset_index(drop=True)


# 1. File Uploader or Default Load
st.sidebar.header("📂 1. Data Source")
uploaded_file = st.sidebar.file_uploader("Upload your completed Excel (.xlsx)", type=["xlsx"])


@st.cache_data
def load_default_data():
    return load_assessment_sheet("nist_assessment.xlsx")


try:
    if uploaded_file is not None:
        raw_df = load_assessment_sheet(uploaded_file)
    else:
        raw_df = load_default_data()

    if raw_df.empty:
        st.warning("No control rows found in the `Assessment` sheet.")
        st.stop()

    # Track live table edits in session state across reruns
    file_sig = f"{uploaded_file.name}_{uploaded_file.size}" if uploaded_file is not None else "default_nist_assessment.xlsx"
    if st.session_state.get("data_source_sig") != file_sig:
        st.session_state["data_source_sig"] = file_sig
        st.session_state["working_df"] = raw_df.copy()

    working_df = st.session_state["working_df"].copy()

    # 2. Interactive "What-If" Remediation Simulator in Sidebar
    st.sidebar.markdown("---")
    st.sidebar.header("🎛️ 2. Remediation Simulator")
    st.sidebar.caption("Toggle controls below to simulate how fixing gaps improves overall maturity:")

    simulated_df = working_df.copy()
    low_controls = simulated_df[simulated_df["Rating"] < 3]

    for idx, row in low_controls.iterrows():
        label = f"Remediate {row['Subcategory ID']} (Current: {row['Rating']})"
        if st.sidebar.checkbox(label, key=f"sim_{idx}"):
            simulated_df.at[idx, "Rating"] = 3
            simulated_df.at[idx, "Evidence & Notes"] = "✅ [SIMULATED FIX] Control upgraded to Level 3."

    # 3. Filter Controls
    st.sidebar.markdown("---")
    st.sidebar.header("🔍 3. Filter View")
    function_options = simulated_df["Function"].dropna().unique()
    selected_function = st.sidebar.multiselect(
        "Filter by NIST Function:",
        options=function_options,
        default=function_options,
    )

    filtered_df = simulated_df[simulated_df["Function"].isin(selected_function)]

    # 4. Overall Maturity Metrics with Deltas
    orig_avg = raw_df["Rating"].mean()
    sim_avg = simulated_df["Rating"].mean()
    delta_avg = sim_avg - orig_avg

    orig_pct = (raw_df["Rating"].sum() / (len(raw_df) * 3)) * 100
    sim_pct = (simulated_df["Rating"].sum() / (len(simulated_df) * 3)) * 100
    delta_pct = sim_pct - orig_pct

    col1, col2, col3 = st.columns(3)
    col1.metric("Controls Evaluated", len(simulated_df))
    col2.metric(
        "Average Maturity Score (0-3)",
        f"{sim_avg:.2f}",
        delta=f"{delta_avg:+.2f}" if delta_avg != 0 else None,
    )
    col3.metric(
        "Overall Security Posture",
        f"{sim_pct:.1f}%",
        delta=f"{delta_pct:+.1f}%" if delta_pct != 0 else None,
    )

    st.markdown("---")

    # 5. Interactive Tabs for Clean Presentation
    tab1, tab2, tab3 = st.tabs(["📊 Function Chart & Heatmap", "📝 Live Editable Table", "🚨 Priority Action Items"])

    with tab1:
        st.subheader("Maturity Score by NIST Function")
        func_scores = simulated_df.groupby("Function", as_index=False)["Rating"].mean()
        st.bar_chart(data=func_scores, x="Function", y="Rating", color="#2e7bcf")

        st.subheader("Detailed Control Assessment")

        def highlight_scores(val):
            if val == 0:
                return "background-color: #ff9999; color: black;"
            elif val == 1:
                return "background-color: #ffcc99; color: black;"
            elif val == 2:
                return "background-color: #ffff99; color: black;"
            elif val == 3:
                return "background-color: #99ff99; color: black;"
            return ""

        st.dataframe(
            filtered_df.style.map(highlight_scores, subset=["Rating"]),
            use_container_width=True,
        )

    with tab2:
        st.subheader("Interactive Assessment Editor")
        st.info("Double-click any rating (0-3) or evidence note below to edit live during your presentation.")
        edited_df = st.data_editor(
            filtered_df,
            key="live_assessment_editor",
            column_config={
                "Rating": st.column_config.NumberColumn(
                    "Rating (0-3)",
                    min_value=0,
                    max_value=3,
                    step=1,
                )
            },
            use_container_width=True,
            num_rows="fixed",
        )

        # Sync live edits back to session state so KPIs, chart, heatmap, and action items update immediately
        if not edited_df.equals(filtered_df):
            for idx in edited_df.index:
                st.session_state["working_df"].loc[idx, ["Rating", "Evidence & Notes"]] = edited_df.loc[
                    idx, ["Rating", "Evidence & Notes"]
                ]
            st.rerun()

        # Download updated CSV
        csv = simulated_df.to_csv(index=False).encode("utf-8")
        st.download_button(
            label="📥 Download Updated Assessment (CSV)",
            data=csv,
            file_name="updated_nist_assessment.csv",
            mime="text/csv",
        )

    with tab3:
        st.subheader("Critical & High-Risk Gaps (Rated 0 or 1)")
        critical_gaps = simulated_df[simulated_df["Rating"] <= 1]

        if not critical_gaps.empty:
            for idx, row in critical_gaps.iterrows():
                with st.expander(
                    f"🔴 [{row['Subcategory ID']}] {row['Subcategory Description']} — Rating: {row['Rating']}",
                    expanded=True,
                ):
                    st.write(f"**Audit Evidence:** {row['Evidence & Notes']}")
        else:
            st.success("🎉 All critical gaps have been remediated! Every control is rated 2 or higher.")

except Exception as e:
    st.warning("👋 Welcome! Please upload your completed `nist_assessment.xlsx` file using the sidebar on the left (or ensure it is in the app folder).")
    st.info(f"Details: {e}")