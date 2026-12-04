import base64
import copy
import hashlib
import io
import re
import types
import zlib
from pathlib import Path
import pandas as pd
import streamlit as st

PAYLOAD_FILE = "suite.dat"
SECRET_KEY = b"ParcelSuite_Web_2026_Key"  # Must match pack_web.py


def xor_stream(data: bytes, key: bytes) -> bytes:
    out = bytearray(len(data))
    block_idx = 0
    pos = 0
    while pos < len(data):
        stream = hashlib.sha256(key + block_idx.to_bytes(4, "big")).digest()
        chunk = data[pos : pos + len(stream)]
        for i, b in enumerate(chunk):
            out[pos + i] = b ^ stream[i]
        pos += len(chunk)
        block_idx += 1
    return bytes(out)


@st.cache_resource
def load_suite() -> types.ModuleType:
    dat_path = Path(__file__).resolve().parent / PAYLOAD_FILE
    if not dat_path.exists():
        raise FileNotFoundError(f"Missing {PAYLOAD_FILE}")

    encoded = dat_path.read_bytes()
    encrypted = base64.b85decode(encoded)
    source_text = zlib.decompress(xor_stream(encrypted, SECRET_KEY)).decode("utf-8")

    mod = types.ModuleType("parcel_mapping_suite_web")
    code_obj = compile(source_text, "<protected_suite>", "exec")
    exec(code_obj, mod.__dict__)
    return mod


st.set_page_config(page_title="PARCEL MAPPING ESTIMATION SUITE", layout="wide")

st.markdown(
    """
    <style>
    .suite-header {
        background-color: #1B365D;
        color: #FFFFFF;
        padding: 14px 22px;
        border-radius: 6px;
        margin-bottom: 12px;
        display: flex;
        justify-content: space-between;
        align-items: center;
    }
    .suite-title { font-size: 22px; font-weight: 700; margin: 0; letter-spacing: 0.4px; }
    .suite-sub { font-size: 12px; color: #D0E1F9; font-style: italic; margin: 2px 0 0 0; }
    .suite-tag { font-size: 13px; color: #A9C0E8; }
    .total-banner {
        background-color: #E2EFDA;
        color: #1F4E3D;
        font-size: 20px;
        font-weight: 700;
        text-align: center;
        padding: 12px;
        border-radius: 6px;
        margin-top: 10px;
        border: 1px solid #A9D08E;
    }
    </style>
    <div class="suite-header">
        <div>
            <div class="suite-title">PARCEL MAPPING ESTIMATION SUITE</div>
            <div class="suite-sub">Using ArcGIS Pro Parcel Fabric</div>
        </div>
        <div class="suite-tag">Parcel Creation • Migration • Custom Rule Based Estimates</div>
    </div>
    """,
    unsafe_allow_html=True,
)

suite = load_suite()

# Initialize session state using original suite defaults
if "rows" not in st.session_state:
    st.session_state.rows = suite.migrate_rows(copy.deepcopy(suite.DEFAULT_ROWS))
if "features" not in st.session_state:
    st.session_state.features = copy.deepcopy(suite.BUILTIN_FEATURES)
if "params" not in st.session_state:
    st.session_state.params = suite.default_params()
if "version" not in st.session_state:
    st.session_state.version = suite.V_CLASSIC

# Sync quick defaults when Parcel Process changes
prev_proc = st.session_state.get("prev_process")

tab1, tab2, tab3 = st.tabs(["1. Generate Estimate", "2. Rules & Task Library", "3. Parameters"])

with tab1:
    left_col, right_col = st.columns([1.05, 2.15], gap="medium")

    with left_col:
        b_col1, b_col2 = st.columns(2)
        with b_col1:
            if st.button(
                suite.V_CLASSIC,
                use_container_width=True,
                type="primary" if st.session_state.version == suite.V_CLASSIC else "secondary",
            ):
                st.session_state.version = suite.V_CLASSIC
                st.rerun()
        with b_col2:
            if st.button(
                suite.V_LATEST,
                use_container_width=True,
                type="primary" if st.session_state.version == suite.V_LATEST else "secondary",
            ):
                st.session_state.version = suite.V_LATEST
                st.rerun()

        st.markdown("**Scope Selection**")
        selection = {"Version": st.session_state.version}
        for feat, opts in st.session_state.features.items():
            if feat == "Version":
                continue
            default_idx = 0
            if feat == "Annotation" and "Creation" in opts:
                default_idx = opts.index("Creation")
            elif feat == "Condominium" and "Digitization" in opts:
                default_idx = opts.index("Digitization")
            elif feat == "Map Series" and "Not Included" in opts:
                default_idx = opts.index("Not Included")
            selection[feat] = st.selectbox(feat, opts, index=default_idx, key=f"scope_{feat}")

        cur_proc = selection["Parcel Process"]
        pdef = suite.PROCESS_DEFAULTS.get(cur_proc, suite.PROCESS_DEFAULTS[suite.P_CREATE])
        if prev_proc is not None and prev_proc != cur_proc:
            st.session_state["qs_ParcelsPerDelivery"] = int(pdef["ParcelsPerDelivery"])
            st.session_state["qs_ParcelsPerMapPage"] = int(pdef["ParcelsPerMapPage"])
            st.session_state["qs_PMMonths"] = int(pdef["PMMonths"])
        st.session_state["prev_process"] = cur_proc

        st.markdown("**Quick Settings**")
        parcels = st.number_input(suite.QUICK_LABEL["Parcels"], min_value=1, value=120000, step=1000, key="qs_Parcels")
        lots_in_txt = st.text_input(suite.QUICK_LABEL["LotsInput"], value="", key="qs_LotsInput")
        subdiv_in_txt = st.text_input(suite.QUICK_LABEL["SubdivInput"], value="", key="qs_SubdivInput")
        p_per_del = st.number_input(
            suite.QUICK_LABEL["ParcelsPerDelivery"],
            min_value=1,
            value=int(pdef["ParcelsPerDelivery"]),
            step=500,
            key="qs_ParcelsPerDelivery",
        )
        p_per_page = st.number_input(
            suite.QUICK_LABEL["ParcelsPerMapPage"],
            min_value=1,
            value=int(pdef["ParcelsPerMapPage"]),
            step=5,
            key="qs_ParcelsPerMapPage",
        )
        pm_months = st.number_input(
            suite.QUICK_LABEL["PMMonths"],
            min_value=0,
            value=int(pdef["PMMonths"]),
            step=1,
            key="qs_PMMonths",
        )

        st.markdown("**Output**")
        project_name = st.text_input("Project / Client (optional)", value="", key="out_project")
        file_prefix = st.text_input("Download file prefix", value="EffortEstimate", key="out_prefix")

    lots_val = float(lots_in_txt.replace(",", "").strip()) if lots_in_txt.strip() else 0.0
    subdiv_val = float(subdiv_in_txt.replace(",", "").strip()) if subdiv_in_txt.strip() else 0.0
    quick_vals = {
        "ParcelsPerDelivery": float(p_per_del),
        "ParcelsPerMapPage": float(p_per_page),
        "PMMonths": float(pm_months),
        "LotsInput": lots_val,
        "SubdivInput": subdiv_val,
    }

    vals = suite.compute_values(st.session_state.params, float(parcels), quick_vals, cur_proc)
    lines, _ = suite.compute_lines(st.session_state.rows, selection, vals)
    summ = suite.summarize(lines, vals)

    with right_col:
        st.markdown(f"**Live Preview ({st.session_state.version} — rows that will appear in Excel)**")
        preview_rows = []
        sr = 0
        prev_grp = None
        for ln in lines:
            r_ = ln["row"]
            grp = r_["grp"] or r_["desc"]
            if grp != prev_grp:
                sr += 1
                prev_grp = grp
                shown_sr = sr
                shown_grp = grp
            else:
                shown_sr = ""
                shown_grp = ""
            rate_str = (
                ""
                if ln["rate"] is None
                else (f"{ln['rate']:.4f}".rstrip("0").rstrip(".") if ln["rate"] < 1 else f"{ln['rate']:g}")
            )
            units_str = "" if ln["units"] is None else f"{ln['units']:,.0f}"
            preview_rows.append(
                {
                    "#": shown_sr,
                    "Task": shown_grp,
                    "Process description": r_["desc"],
                    "Hrs/Unit": rate_str,
                    "Units": units_str,
                    "Hours": f"{ln['total']:,.1f}",
                }
            )

        for label, key in (("QC/QA", "qc"), ("Contingency", "cont"), ("Project Management", "pm"), ("DM", "dm")):
            if summ[key] > 0:
                preview_rows.append(
                    {
                        "#": "",
                        "Task": label,
                        "Process description": "",
                        "Hrs/Unit": "",
                        "Units": "",
                        "Hours": f"{summ[key]:,.1f}",
                    }
                )

        st.dataframe(pd.DataFrame(preview_rows), use_container_width=True, hide_index=True, height=520)

        st.markdown(
            f'<div class="total-banner">Total  {summ["hours"]:,.1f} Hours   |   {summ["mm"]:,.2f} MM</div>',
            unsafe_allow_html=True,
        )

        wb, _, _ = suite.build_workbook(
            st.session_state.rows, selection, vals, st.session_state.params, project=project_name.strip()
        )
        xls_buf = io.BytesIO()
        wb.save(xls_buf)
        xls_buf.seek(0)

        ver_tag = "Classic" if st.session_state.version == suite.V_CLASSIC else "Latest"
        proc_tag = {
            suite.P_CREATE: "Creation",
            suite.P_CAD: "Migration_CAD",
            suite.P_GDB: "Migration_GDB",
            suite.P_NONE: "Custom",
        }.get(cur_proc, "Estimate")
        safe_prefix = re.sub(r"[^A-Za-z0-9_-]+", "_", file_prefix.strip() or "EffortEstimate")
        out_filename = f"{safe_prefix}_{ver_tag}_{proc_tag}_{int(parcels)}.xlsx"

        with left_col:
            st.download_button(
                label="⚡ Generate Excel Sheet (.xlsx)",
                data=xls_buf,
                file_name=out_filename,
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
                type="primary",
            )

with tab2:
    st.caption("Green status = active for current Version & Scope selection.")
    rules_view = []
    for r in st.session_state.rows:
        cond_txt = (
            "Always"
            if not r.get("when")
            else "  AND  ".join(f"{f} {op} {' / '.join(v)}" for f, op, v in r["when"])
        )
        rules_view.append(
            {
                "Active": r.get("active", True),
                "Type": "Task" if r["kind"] == "task" else "Assume",
                "Task": r["grp"],
                "Process description": r["desc"] if r["kind"] == "task" else r["assume"],
                "Hrs/Unit": r["rate"] or ("(total)" if r.get("total") else ""),
                "Units formula": r["units"],
                "Rule": cond_txt,
            }
        )
    st.dataframe(pd.DataFrame(rules_view), use_container_width=True, hide_index=True, height=560)

with tab3:
    st.caption("Parameters used inside formulas and Excel generation.")
    edited_params_df = st.data_editor(
        pd.DataFrame(st.session_state.params)[["label", "name", "value", "note"]],
        use_container_width=True,
        hide_index=True,
        disabled=["label", "name", "note"],
        num_rows="fixed",
    )
    val_map = dict(zip(edited_params_df["name"], edited_params_df["value"]))
    for p in st.session_state.params:
        if p["name"] in val_map:
            try:
                p["value"] = float(val_map[p["name"]])
            except Exception:
                pass