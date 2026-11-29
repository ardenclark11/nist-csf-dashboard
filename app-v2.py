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

    return df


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

    # Initialize session state for live in-app edits so changes persist across tabs and reruns
    data_signature = (
        uploaded_file.name if uploaded_file is not None else "default_nist_assessment.xlsx",
        tuple(raw_df["Subcategory ID"].tolist()),
        tuple(raw_df["Rating"].tolist()),
        tuple(raw_df["Evidence & Notes"].tolist()),
    )
    if st.session_state.get("assessment_signature") != data_signature:
        st.session_state["assessment_signature"] = data_signature
        st.session_state["live_df"] = raw_df.copy()

    base_df = st.session_state["live_df"].copy()

    # 2. Interactive "What-If" Remediation Simulator in Sidebar
    st.sidebar.markdown("---")
    st.sidebar.header("🎛️ 2. Remediation Simulator")
    st.sidebar.caption("Toggle controls below to simulate how fixing gaps improves overall maturity:")

    simulated_df = base_df.copy()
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
    orig_avg = base_df["Rating"].mean()
    sim_avg = simulated_df["Rating"].mean()
    delta_avg = sim_avg - orig_avg

    orig_pct = (base_df["Rating"].sum() / (len(base_df) * 3)) * 100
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

    # 5. Tabbed Interface (Three Clean, Clickable Tabs)
    tab1, tab2, tab3 = st.tabs([
        "📊 Function Chart & Heatmap",
        "📝 Live Editable Table",
        "🚨 Priority Action Items",
    ])

    with tab1:
        st.subheader("Maturity Score by NIST Function")
        func_scores = simulated_df.groupby("Function", as_index=False)["Rating"].mean()
        st.bar_chart(data=func_scores, x="Function", y="Rating", color="#2e7bcf")

        st.subheader("Detailed Control Assessment & Score Heatmap")

        def highlight_scores(val):
            if val == 0:
                return "background-color: #ff9999; color: black; font-weight: bold;"
            elif val == 1:
                return "background-color: #ffcc99; color: black; font-weight: bold;"
            elif val == 2:
                return "background-color: #ffff99; color: black; font-weight: bold;"
            elif val == 3:
                return "background-color: #99ff99; color: black; font-weight: bold;"
            return ""

        st.dataframe(
            filtered_df.style.map(highlight_scores, subset=["Rating"]),
            use_container_width=True,
        )

    with tab2:
        st.subheader("Live In-App Data Editor")
        st.info(
            "Double-click any cell in **Rating** (0–3) or **Evidence & Notes** to edit directly during your presentation. "
            "Changes update metrics, charts, and priority gaps live."
        )

        # Build editable view from base_df (pre-simulation) so edits save cleanly to live_df
        editable_source = base_df[base_df["Function"].isin(selected_function)].copy()
        locked_cols = [c for c in editable_source.columns if c not in ["Rating", "Evidence & Notes"]]

        edited_df = st.data_editor(
            editable_source,
            disabled=locked_cols,
            column_config={
                "Rating": st.column_config.NumberColumn(
                    "Rating (0-3)",
                    help="Enter an integer maturity score from 0 to 3",
                    min_value=0,
                    max_value=3,
                    step=1,
                    required=True,
                ),
                "Evidence & Notes": st.column_config.TextColumn(
                    "Evidence & Notes",
                    help="Update audit evidence or remediation notes live",
                    width="large",
                ),
            },
            use_container_width=True,
            num_rows="fixed",
            key="live_assessment_editor",
        )

        # Sync live edits back into session_state["live_df"] and rerun so tabs/metrics reflect edits immediately
        cleaned_edits = edited_df.copy()
        cleaned_edits["Rating"] = pd.to_numeric(cleaned_edits["Rating"], errors="coerce").fillna(0).astype(int).clip(0, 3)
        cleaned_edits["Evidence & Notes"] = cleaned_edits["Evidence & Notes"].fillna("").astype(str)

        updated_master = base_df.copy()
        updated_master.loc[cleaned_edits.index, ["Rating", "Evidence & Notes"]] = cleaned_edits[["Rating", "Evidence & Notes"]]

        if not updated_master.equals(base_df):
            st.session_state["live_df"] = updated_master
            st.rerun()

        col_btn1, col_btn2 = st.columns([1, 1])
        with col_btn1:
            csv = edited_df.to_csv(index=False).encode("utf-8")
            st.download_button(
                label="📥 Download Updated Assessment (CSV)",
                data=csv,
                file_name="updated_nist_assessment.csv",
                mime="text/csv",
            )
        with col_btn2:
            if st.button("↩️ Reset Live Edits to Loaded Excel"):
                st.session_state["live_df"] = raw_df.copy()
                st.rerun()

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
