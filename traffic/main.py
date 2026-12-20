import os
import sys
import io
import matplotlib
import pandas
import streamlit as st
import json
from src.language import t
from src.ai_logic import *
import xml.etree.ElementTree as ET
from src.skill_library.visual_grounding_edges.script import run as skill_plot_with_edges
from src.skill_library.visual_grounding_tls.script import run as skill_plot_with_tls
from src.skill_library.topological_synthesis.script import run as skill_synthesis
from src.skill_library.demand_mapping.script import run as skill_demand
from src.skill_library.metadata_ingestion.script import run as extract_tls_from_net
from src.skill_library.temporal_logic_serialization.script import run as skill_serialize_tls
from src.skill_library.simulation_orchestration.script import run as skill_execute_sim


matplotlib.rcParams['font.sans-serif'] = ['SimHei', 'DejaVu Sans', 'Arial Unicode MS', 'Microsoft YaHei']
matplotlib.rcParams['axes.unicode_minus'] = False

sumo_bin = None
if 'SUMO_HOME' in os.environ:
    tools = os.path.join(os.environ['SUMO_HOME'], 'tools')
    if tools not in sys.path:
        sys.path.append(tools)
    sumo_bin = os.path.join(os.environ['SUMO_HOME'], 'bin')
else:
    st.error(t("err_sumo_home"))
    st.stop()


def build_net_data_from_payload(payload):
    extracted = empty_extracted_params()
    if payload:
        extracted = normalize_extracted_params(payload)
    return {
        "coords": (payload or {}).get("node_coordinates"),
        "matrix": (payload or {}).get("adjacency_matrix"),
        "extracted_params": extracted
    }


def save_ui_payload_snapshot(payload, stage, raw_response=None):
    """No-op in the public release; UI runs do not persist model traces."""
    return None


def cache_uploaded_image(uploaded_file):
    if uploaded_file is None:
        return
    try:
        file_bytes = uploaded_file.getvalue()
    except Exception:
        file_bytes = uploaded_file.read()
    if not file_bytes:
        return
    st.session_state.uploaded_image_bytes = file_bytes
    st.session_state.uploaded_image_name = getattr(uploaded_file, "name", None) or "uploaded_image.png"


def rebuild_uploaded_image():
    file_bytes = st.session_state.get("uploaded_image_bytes")
    if not file_bytes:
        return None
    image_buffer = io.BytesIO(file_bytes)
    image_buffer.name = st.session_state.get("uploaded_image_name", "uploaded_image.png")
    image_buffer.seek(0)
    return image_buffer


def edge_ref_to_name(edge_ref, edge_names, matrix):
    if not isinstance(edge_ref, dict):
        return None
    src = edge_ref.get("node_id")
    dst = edge_ref.get("to")
    if not isinstance(src, int) or not isinstance(dst, int):
        return None
    if src < 0 or dst < 0 or src >= len(matrix) or dst >= len(matrix):
        return None
    if not matrix[src][dst]:
        return None
    return edge_names.get((src, dst), f"E_{src}_to_{dst}")


def to_float_or_default(value, default):
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def to_int_or_default(value, default):
    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        return int(default)


def convert_extracted_flows(extracted_flows, edge_names, matrix):
    converted = []
    if not isinstance(extracted_flows, list):
        return converted

    aggregated = {}
    for flow in extracted_flows:
        if not isinstance(flow, dict):
            continue
        src_name = edge_ref_to_name(flow.get("from"), edge_names, matrix)
        dst_name = edge_ref_to_name(flow.get("to"), edge_names, matrix)
        if not src_name or not dst_name or src_name == dst_name:
            continue

        start_time = to_float_or_default(flow.get("start_time", flow.get("begin", 0)), 0)
        end_time = to_float_or_default(flow.get("end_time", flow.get("end", 3600)), 3600)
        duration = max(1.0, end_time - start_time)
        veh_type = flow.get("vtype")
        raw_count = flow.get("count")
        if raw_count is None:
            if flow.get("vehsPerHour") is not None:
                raw_count = to_float_or_default(flow.get("vehsPerHour"), 0) * duration / 3600.0
            elif flow.get("volume") is not None:
                raw_count = flow.get("volume")
            else:
                raw_count = 200
        count_value = to_float_or_default(raw_count, 200)

        if isinstance(flow.get("ratios"), dict):
            ratios = {
                "passenger": to_float_or_default(flow["ratios"].get("passenger", 1.0), 1.0),
                "truck": to_float_or_default(flow["ratios"].get("truck", 0.0), 0.0),
                "bus": to_float_or_default(flow["ratios"].get("bus", 0.0), 0.0),
                "motorcycle": to_float_or_default(flow["ratios"].get("motorcycle", 0.0), 0.0)
            }
            converted.append({
                "src": src_name,
                "dst": dst_name,
                "count": to_int_or_default(count_value, 200),
                "start_time": start_time,
                "end_time": end_time,
                "ratios": ratios
            })
            continue

        key = (src_name, dst_name, start_time, end_time)
        if key not in aggregated:
            aggregated[key] = {
                "count": 0.0,
                "type_counts": {
                    "passenger": 0.0,
                    "truck": 0.0,
                    "bus": 0.0,
                    "motorcycle": 0.0
                }
            }

        aggregated[key]["count"] += count_value
        if veh_type in aggregated[key]["type_counts"]:
            aggregated[key]["type_counts"][veh_type] += count_value
        else:
            aggregated[key]["type_counts"]["passenger"] += count_value

    for (src_name, dst_name, start_time, end_time), item in aggregated.items():
        total_count = max(1.0, item["count"])
        type_counts = item["type_counts"]
        converted.append({
            "src": src_name,
            "dst": dst_name,
            "count": to_int_or_default(total_count, 200),
            "start_time": start_time,
            "end_time": end_time,
            "ratios": {
                "passenger": type_counts["passenger"] / total_count,
                "truck": type_counts["truck"] / total_count,
                "bus": type_counts["bus"] / total_count,
                "motorcycle": type_counts["motorcycle"] / total_count
            }
        })
    return converted


def rescale_tls_phases(phases, target_cycle):
    """Rescales existing phase durations to match a target cycle while preserving phase proportions."""
    if not isinstance(phases, list) or not phases:
        return phases
    if not isinstance(target_cycle, (int, float)) or target_cycle <= 0:
        return phases

    current_cycle = sum(float(phase.get("duration", 0)) for phase in phases)
    if current_cycle <= 0:
        return phases

    scale = float(target_cycle) / current_cycle
    scaled_phases = []
    for phase in phases:
        updated = phase.copy()
        duration = max(1.0, round(float(phase.get("duration", 0)) * scale, 2))
        updated["duration"] = duration
        if "minDur" in updated:
            updated["minDur"] = min(duration, max(1.0, round(float(updated.get("minDur", duration)) * scale, 2)))
        if "maxDur" in updated:
            updated["maxDur"] = max(duration, round(float(updated.get("maxDur", duration)) * scale, 2))
        scaled_phases.append(updated)
    return scaled_phases


def strip_removed_tls_from_network(net_file, removed_tls_ids):
    """Removes selected traffic light controllers from a SUMO network file."""
    if not removed_tls_ids or not os.path.exists(net_file):
        return

    tree = ET.parse(net_file)
    root = tree.getroot()
    removed_tls_ids = {str(tls_id) for tls_id in removed_tls_ids}

    for tl in list(root.findall("tlLogic")):
        if tl.get("id") in removed_tls_ids:
            root.remove(tl)

    for junc in root.findall("junction"):
        if junc.get("tl") in removed_tls_ids:
            junc.attrib.pop("tl", None)
            junc.set("type", "priority")

    for conn in root.findall("connection"):
        if conn.get("tl") in removed_tls_ids:
            conn.attrib.pop("tl", None)
            conn.attrib.pop("linkIndex", None)
            conn.attrib.pop("linkIndex2", None)

    tree.write(net_file, encoding="utf-8")


def inject_tls_into_network(net_file, tls_data, output_file):
    """Injects tlLogic and connection controller bindings directly into a SUMO net file."""
    if not os.path.exists(net_file):
        return net_file

    tree = ET.parse(net_file)
    root = tree.getroot()

    def conn_signature(conn):
        return (
            conn.get("from"),
            conn.get("to"),
            conn.get("dir")
        )

    edge_map = {}
    for edge in root.findall("edge"):
        edge_id = edge.get("id")
        if edge_id:
            edge_map[edge_id] = {
                "from": edge.get("from"),
                "to": edge.get("to")
            }

    for tl in list(root.findall("tlLogic")):
        root.remove(tl)

    for conn in root.findall("connection"):
        conn.attrib.pop("tl", None)
        conn.attrib.pop("linkIndex", None)
        conn.attrib.pop("linkIndex2", None)

    tl_tags_to_insert = []
    junction_map = {junc.get("id"): junc for junc in root.findall("junction")}

    for tls_id, data in tls_data.items():
        junction_id = str(tls_id)
        relevant_connections = []

        for conn in root.findall("connection"):
            from_edge = conn.get("from")
            to_edge = conn.get("to")
            if not from_edge or not to_edge:
                continue
            if from_edge.startswith(":") or to_edge.startswith(":"):
                continue
            from_meta = edge_map.get(from_edge, {})
            to_meta = edge_map.get(to_edge, {})
            if from_meta.get("to") == junction_id and to_meta.get("from") == junction_id:
                relevant_connections.append(conn)

        assigned_signatures = set()
        available_connections = list(relevant_connections)
        stored_connections = data.get("connections", {})

        if isinstance(stored_connections, dict) and stored_connections:
            for raw_idx in sorted(stored_connections.keys(), key=lambda x: int(x)):
                conn_info = stored_connections.get(raw_idx, {})
                target_sig = (
                    conn_info.get("from"),
                    conn_info.get("to"),
                    conn_info.get("dir")
                )

                matched_conn = None
                for conn in available_connections:
                    if conn_signature(conn) == target_sig:
                        matched_conn = conn
                        break

                if matched_conn is None:
                    fallback_sig = (conn_info.get("from"), conn_info.get("to"))
                    for conn in available_connections:
                        if (conn.get("from"), conn.get("to")) == fallback_sig:
                            matched_conn = conn
                            break

                if matched_conn is None:
                    continue

                matched_conn.set("tl", junction_id)
                matched_conn.set("linkIndex", str(int(raw_idx)))
                assigned_signatures.add(conn_signature(matched_conn))
                available_connections.remove(matched_conn)
        else:
            available_connections.sort(
                key=lambda conn: (
                    conn.get("from", ""),
                    conn.get("to", ""),
                    conn.get("dir", "")
                )
            )
            for idx, conn in enumerate(available_connections):
                conn.set("tl", junction_id)
                conn.set("linkIndex", str(idx))
                assigned_signatures.add(conn_signature(conn))

        unassigned_connections = [
            conn for conn in relevant_connections
            if conn_signature(conn) not in assigned_signatures
        ]
        if unassigned_connections:
            start_idx = 0
            existing_indices = []
            if isinstance(stored_connections, dict) and stored_connections:
                for raw_idx in stored_connections.keys():
                    try:
                        existing_indices.append(int(raw_idx))
                    except (TypeError, ValueError):
                        continue
            if existing_indices:
                start_idx = max(existing_indices) + 1

            unassigned_connections.sort(
                key=lambda conn: (
                    conn.get("from", ""),
                    conn.get("to", ""),
                    conn.get("dir", "")
                )
            )
            for offset, conn in enumerate(unassigned_connections):
                conn.set("tl", junction_id)
                conn.set("linkIndex", str(start_idx + offset))

        if junction_id in junction_map:
            junction_map[junction_id].set("type", "traffic_light")
            junction_map[junction_id].set("tl", junction_id)

        tl_attrs = {
            "id": junction_id,
            "type": data.get("type", "static"),
            "programID": "0",
            "offset": str(data.get("offset", 0))
        }
        tl_tag = ET.Element("tlLogic", tl_attrs)

        for k, v in data.get("params", {}).items():
            ET.SubElement(tl_tag, "param", {"key": k, "value": str(v)})

        for phase in data.get("phases", []):
            phase_attrs = {
                "duration": str(phase.get("duration", 1)),
                "state": phase.get("state", "")
            }
            if tl_attrs["type"] == "actuated":
                phase_attrs["minDur"] = str(phase.get("minDur", phase.get("duration", 1)))
                phase_attrs["maxDur"] = str(phase.get("maxDur", phase.get("duration", 1)))
            ET.SubElement(tl_tag, "phase", phase_attrs)
        tl_tags_to_insert.append(tl_tag)

    insert_idx = None
    for idx, child in enumerate(list(root)):
        if child.tag == "junction":
            insert_idx = idx
            break

    if insert_idx is None:
        for tl_tag in tl_tags_to_insert:
            root.append(tl_tag)
    else:
        for offset, tl_tag in enumerate(tl_tags_to_insert):
            root.insert(insert_idx + offset, tl_tag)

    tree.write(output_file, encoding="utf-8")
    return output_file


def apply_extracted_tls_hints(extracted_tls, tls_data, tls_nodes):
    if not isinstance(extracted_tls, dict):
        return tls_data

    global_cfg = extracted_tls.get("global", {})
    global_cycle = None
    if isinstance(global_cfg, dict):
        raw_global_params = global_cfg.get("params") if isinstance(global_cfg.get("params"), dict) else {}
        global_params = raw_global_params.copy()
        params_cycle = global_params.pop("cycle", None)
        if global_cfg.get("type") in {"actuated", "static"}:
            st.session_state.tls_config["type"] = global_cfg["type"]
        if isinstance(global_cfg.get("cycle"), (int, float)):
            global_cycle = int(global_cfg["cycle"])
        elif isinstance(params_cycle, (int, float)):
            global_cycle = int(params_cycle)
        if global_cycle is not None:
            st.session_state.tls_config["cycle"] = global_cycle
        global_offset = global_cfg.get("offset")
    else:
        global_offset = None
        global_params = {}

    for tls_id, tls_item in tls_data.items():
        if isinstance(global_cfg, dict):
            if global_cfg.get("type") in {"actuated", "static"}:
                tls_item["type"] = global_cfg["type"]
            if isinstance(global_offset, (int, float)):
                tls_item["offset"] = float(global_offset)
            if global_params:
                tls_item.setdefault("params", {}).update(global_params)
            if global_cycle is not None:
                tls_item["phases"] = rescale_tls_phases(tls_item.get("phases", []), global_cycle)
                tls_item["cycle"] = global_cycle

    junctions = extracted_tls.get("junctions", [])
    if not isinstance(junctions, list):
        return tls_data

    for item in junctions:
        if not isinstance(item, dict):
            continue
        tls_id = None
        if item.get("tl_id") is not None:
            tls_id = str(item.get("tl_id"))
        elif item.get("node_id") is not None:
            node_id = str(item.get("node_id"))
            tls_id = tls_nodes.get(node_id)
            if not tls_id and node_id in tls_data:
                tls_id = node_id
        if not tls_id or tls_id not in tls_data:
            continue

        target = tls_data[tls_id]
        if item.get("type") in {"actuated", "static"}:
            target["type"] = item["type"]
        if isinstance(item.get("offset"), (int, float)):
            target["offset"] = float(item["offset"])
        item_params = item.get("params") if isinstance(item.get("params"), dict) else {}
        effective_params = item_params.copy()
        params_cycle = effective_params.pop("cycle", None)
        if effective_params:
            target.setdefault("params", {}).update(effective_params)
        if isinstance(item.get("phases"), list) and item["phases"]:
            target["phases"] = item["phases"]
            target["cycle"] = sum(float(phase.get("duration", 0)) for phase in item["phases"])
        elif isinstance(item.get("cycle"), (int, float)):
            target_cycle = int(item["cycle"])
            target["phases"] = rescale_tls_phases(target.get("phases", []), target_cycle)
            target["cycle"] = target_cycle
        elif isinstance(params_cycle, (int, float)):
            target_cycle = int(params_cycle)
            target["phases"] = rescale_tls_phases(target.get("phases", []), target_cycle)
            target["cycle"] = target_cycle
    return tls_data


def adopt_ai_payload(payload, history):
    if not payload:
        return

    st.session_state.net_data = build_net_data_from_payload(payload)
    st.session_state.chat_history = history
    st.session_state.ai_extracted_params = normalize_extracted_params(payload)

    extracted_tls = st.session_state.ai_extracted_params.get("tls_settings", {})
    global_tls = extracted_tls.get("global", {}) if isinstance(extracted_tls, dict) else {}
    if isinstance(global_tls, dict):
        if global_tls.get("type") in {"actuated", "static"}:
            st.session_state.tls_config["type"] = global_tls["type"]
        if isinstance(global_tls.get("cycle"), (int, float)):
            st.session_state.tls_config["cycle"] = int(global_tls["cycle"])

    # Force TLS metadata to be regenerated from the latest network and re-merged with AI hints.
    st.session_state.tls_data = {}
    st.session_state.tls_nodes = {}
    st.session_state.selected_tls_id = None
    st.session_state.next_selected_tls_id = None
    st.session_state.removed_tls_ids = set()

    st.session_state.user_flows = convert_extracted_flows(
        st.session_state.ai_extracted_params.get("traffic_flows", []),
        st.session_state.edge_custom_names,
        st.session_state.net_data["matrix"]
    )

    extracted_vtypes = st.session_state.ai_extracted_params.get("vtype_params", {})
    if isinstance(extracted_vtypes, dict):
        merged_vtypes = {}
        base_defaults = {
            "passenger": {"length": 5.0, "maxSpeed": 50.0, "accel": 2.6, "decel": 4.5},
            "truck": {"length": 7.0, "maxSpeed": 30.0, "accel": 1.5, "decel": 3.0},
            "bus": {"length": 12.0, "maxSpeed": 25.0, "accel": 1.2, "decel": 2.5},
            "motorcycle": {"length": 2.5, "maxSpeed": 55.0, "accel": 5.0, "decel": 6.0}
        }
        for vtype, defaults in base_defaults.items():
            merged_vtypes[vtype] = defaults.copy()
            if isinstance(extracted_vtypes.get(vtype), dict):
                merged_vtypes[vtype].update(extracted_vtypes[vtype])
        for vtype, params in extracted_vtypes.items():
            if vtype not in merged_vtypes and isinstance(params, dict):
                merged_vtypes[vtype] = params.copy()
        st.session_state.vtype_params = merged_vtypes

def main():
    st.set_page_config(page_title="TopoGen: Multi-modal Simulation Agent", layout="wide")
    st.title(t("title"))

    if "step" not in st.session_state: st.session_state.step = 1
    if "net_data" not in st.session_state: st.session_state.net_data = None
    if "user_flows" not in st.session_state: st.session_state.user_flows = []
    if "chat_history" not in st.session_state: st.session_state.chat_history = []
    if "edge_custom_names" not in st.session_state: st.session_state.edge_custom_names = {}
    if "tls_config" not in st.session_state: st.session_state.tls_config = {"type": "actuated", "cycle": 90}
    if "tls_data" not in st.session_state: st.session_state.tls_data = {}
    if "tls_nodes" not in st.session_state: st.session_state.tls_nodes = {}
    if "selected_tls_id" not in st.session_state: st.session_state.selected_tls_id = None
    if "next_selected_tls_id" not in st.session_state: st.session_state.next_selected_tls_id = None
    if "removed_tls_ids" not in st.session_state: st.session_state.removed_tls_ids = set()
    if "vtype_params" not in st.session_state: st.session_state.vtype_params = {}
    if "ai_extracted_params" not in st.session_state: st.session_state.ai_extracted_params = empty_extracted_params()
    st.session_state.save_llm_conversations = False
    if "enable_ai_check" not in st.session_state: st.session_state.enable_ai_check = False
    if "ai_check_logs" not in st.session_state: st.session_state.ai_check_logs = []
    if "pending_selection" not in st.session_state: st.session_state.pending_selection = None
    if "pending_verify_failure" not in st.session_state: st.session_state.pending_verify_failure = None
    if "verification_messages" not in st.session_state: st.session_state.verification_messages = []
    if "uploaded_image_bytes" not in st.session_state: st.session_state.uploaded_image_bytes = None
    if "uploaded_image_name" not in st.session_state: st.session_state.uploaded_image_name = None

    with st.sidebar:
        st.header(t("settings"))

        st.session_state.lang = "en"

        model_options = ["Gemini", "Qwen"]
        selected_model = st.selectbox(t("select_model"), model_options)
        st.session_state.selected_model = selected_model
        api_key = st.text_input(t("input_api_key", model=selected_model), type="password")
        st.session_state.api_key = api_key

        temp = st.slider(
            t("temp_label"),
            min_value=0.0,
            max_value=1.0,
            value=0.1,
            step=0.1,
            help=t("temp_help")
        )
        st.session_state.temp = temp

        st.session_state.enable_ai_check = st.checkbox(
            t("ai_check_label"),
            value=st.session_state.get("enable_ai_check", False),
            help=t("ai_check_help")
        )

        api_key_auditor = ""
        if st.session_state.enable_ai_check:
            label_auditor = f"Auditor API Key ({selected_model})"
            api_key_auditor = st.text_input(label_auditor, type="password", key="auditor_key")
            st.session_state.api_key_Auditor = api_key_auditor

        if st.button(t("reset")):
            st.session_state.step = 1
            st.session_state.user_flows = []
            st.session_state.chat_history = []
            st.session_state.selected_model = "Gemini"
            st.session_state.api_key = ""
            st.session_state.net_data = None
            st.session_state.edge_custom_names = {}
            st.session_state.tls_config = {"type": "actuated", "cycle": 90}
            st.session_state.tls_data = {}
            st.session_state.tls_nodes = {}
            st.session_state.selected_tls_id = None
            st.session_state.next_selected_tls_id = None
            st.session_state.removed_tls_ids = set()
            st.session_state.vtype_params = {}
            st.session_state.ai_extracted_params = empty_extracted_params()
            st.session_state.save_llm_conversations = False
            st.session_state.ai_check_logs = []
            st.session_state.pending_selection = None
            st.session_state.pending_verify_failure = None
            st.session_state.verification_messages = []
            st.session_state.uploaded_image_bytes = None
            st.session_state.uploaded_image_name = None
            st.rerun()


    if st.session_state.step == 1:
        st.subheader(t("step1_title"))
        c1, c2 = st.columns([2, 1])
        with c1:
            desc = st.text_area(t("desc_label"), t("desc_default"))
        with c2:
            img = st.file_uploader(t("img_label"), type=["png", "jpg"])

        if st.button(t("gen_btn"), type="primary"):
            if not api_key:
                return st.warning(t("need_api"))

            if img is not None:
                cache_uploaded_image(img)
            generation_image = img if img is not None else rebuild_uploaded_image()

            with st.spinner("Generator is parsing multi-modal intent..."):
                prompt = build_multimodal_prompt(desc, generation_image is not None)
                res, history = call_google_ai_vision(
                    api_key,
                    prompt,
                    generation_image,
                    model_brand=st.session_state.get("selected_model", "Gemini"),
                    save_trace=False
                )
                initial_payload = extract_topogen_payload(res)
                if initial_payload:
                    save_ui_payload_snapshot(initial_payload, "initial_generation", raw_response=res)

                if res and history:
                    if st.session_state.enable_ai_check:
                        st.info("Initiating Dual-Agent Negotiation Protocol...")
                        final_coords, final_matrix, agreed, Generator_final, Auditor_final, logs, final_payload = ai_cross_verification(
                            api_key,
                            st.session_state.api_key_Auditor,
                            prompt,
                            res,
                            generation_image,
                            model_brand=st.session_state.get("selected_model", "Gemini")
                        )
                        st.session_state.ai_check_logs = logs

                        if logs:
                            with st.expander("📝 View chat log file"):
                                for log_file in logs:
                                    st.text(log_file)
                        if agreed and final_coords and final_matrix:
                            save_ui_payload_snapshot(final_payload or initial_payload, "dual_agent_final", raw_response=res)
                            adopt_ai_payload(final_payload or initial_payload, history)
                            st.session_state.step = 2
                            st.rerun()
                        elif Generator_final and Auditor_final:
                            st.warning("⚠️ Failed to reach an agreement, please choose a plan:")
                            st.session_state.pending_selection = {
                                "Generator": Generator_final,
                                "Auditor": Auditor_final,
                                "history": history,
                                "initial_payload": initial_payload
                            }
                            st.rerun()
                        else:
                            coords, matrix = clean_and_parse_json(res)
                            if coords and matrix:
                                st.session_state.pending_verify_failure = {
                                    "coords": coords,
                                    "matrix": matrix,
                                    "history": history,
                                    "payload": initial_payload,
                                    "reason": "The auditor failed to provide effective verification feedback or corrective measures."
                                }
                                st.rerun()
                    else:
                        coords, matrix = clean_and_parse_json(res)
                        if coords and matrix:
                            adopt_ai_payload(initial_payload, history)
                            st.session_state.step = 2
                            st.rerun()
        if st.session_state.verification_messages:
            with st.expander("📋 Validation Process Record", expanded=True):
                for msg_item in st.session_state.verification_messages:
                    msg_type = msg_item.get("type", "write")
                    msg_text = msg_item.get("msg", "")
                    if msg_type == "success":
                        st.success(msg_text)
                    elif msg_type == "warning":
                        st.warning(msg_text)
                    elif msg_type == "info":
                        st.info(msg_text)
                    else:
                        st.write(msg_text)
        if st.session_state.pending_verify_failure:
            st.divider()
            st.subheader(t("ai_verify_failed"))
            st.warning(t("ai_verify_failed_reason", reason=st.session_state.pending_verify_failure.get("reason", "")))
            st.info(t("ai_verify_using_Generator"))
            failure_data = st.session_state.pending_verify_failure
            if failure_data.get("coords") and failure_data.get("matrix"):
                fig_preview = skill_plot_with_edges(failure_data["coords"], failure_data["matrix"])
                st.pyplot(fig_preview)
            if st.button(t("ai_verify_continue_btn"), type="primary", key="verify_failure_continue"):
                adopt_ai_payload(failure_data.get("payload"), failure_data["history"])
                st.session_state.pending_verify_failure = None
                st.session_state.step = 2
                st.rerun()
        if st.session_state.pending_selection:
            st.divider()
            st.subheader("🔀 Choose a plan")

            col1, col2 = st.columns(2)

            with col1:
                st.write("### Plan A - Generator")
                try:
                    coords1, matrix1 = clean_and_parse_json(st.session_state.pending_selection["Generator"])
                    if coords1 and matrix1:
                        fig1 = skill_plot_with_edges(coords1, matrix1)
                        st.pyplot(fig1)
                        if st.button("✅ Choose Plan A", key="select_a"):
                            generator_payload = extract_topogen_payload(st.session_state.pending_selection["Generator"])
                            save_ui_payload_snapshot(generator_payload or st.session_state.pending_selection.get("initial_payload"), "manual_choose_generator", raw_response=st.session_state.pending_selection["Generator"])
                            adopt_ai_payload(generator_payload or st.session_state.pending_selection.get("initial_payload"), st.session_state.pending_selection["history"])
                            st.session_state.pending_selection = None
                            st.session_state.step = 2
                            st.rerun()
                except Exception as e:
                    st.error(f"Error parsing Generator scheme: {e}")

            with col2:
                st.write("### Choose Plan B - Auditor")
                try:
                    coords2, matrix2 = clean_and_parse_json(st.session_state.pending_selection["Auditor"])
                    if coords2 and matrix2:
                        fig2 = skill_plot_with_edges(coords2, matrix2)
                        st.pyplot(fig2)
                        if st.button("✅ Choose Plan B", key="select_b"):
                            auditor_payload = extract_topogen_payload(st.session_state.pending_selection["Auditor"])
                            save_ui_payload_snapshot(auditor_payload or st.session_state.pending_selection.get("initial_payload"), "manual_choose_auditor", raw_response=st.session_state.pending_selection["Auditor"])
                            adopt_ai_payload(auditor_payload or st.session_state.pending_selection.get("initial_payload"), st.session_state.pending_selection["history"])
                            st.session_state.pending_selection = None
                            st.session_state.step = 2
                            st.rerun()
                except Exception as e:
                    st.error(f"Error parsing Auditor scheme: {e}")
    elif st.session_state.step == 2:
        st.subheader(t("step2_title"))

        coords = st.session_state.net_data["coords"]
        matrix = st.session_state.net_data["matrix"]

        c_vis, c_fix = st.columns([1, 1])

        with c_vis:
            st.write(t("net_preview"))
            fig = skill_plot_with_edges(coords, matrix)
            st.pyplot(fig)
            st.caption(t("current_turns") + f": {len(st.session_state.chat_history) // 2}")
            with st.expander("AI Extracted Parameters", expanded=False):
                st.json(st.session_state.ai_extracted_params)

        st.write(t("edge_edit"))
        edge_list = []
        n_nodes = len(coords)
        for i in range(n_nodes):
            for j in range(n_nodes):
                if matrix[i][j]:
                    speed, lanes = matrix[i][j]
                    default_name = f"E_{i}_to_{j}"
                    current_name = st.session_state.edge_custom_names.get((i, j), default_name)
                    edge_list.append({
                        "From": i, "To": j,
                        "Name": current_name,
                        "Speed": float(speed),
                        "Lanes": int(lanes)
                    })

        if edge_list:
            edited_df = st.data_editor(
                edge_list,
                column_config={
                    "From": st.column_config.NumberColumn(disabled=True),
                    "To": st.column_config.NumberColumn(disabled=True),
                    "Name": "Edge Name",
                    "Speed": st.column_config.NumberColumn(t("col_speed"), min_value=1.0, max_value=100.0),
                    "Lanes": st.column_config.NumberColumn(t("col_lanes"), min_value=1, max_value=10)
                },
                hide_index=True,
                key="edge_editor"
            )
            for index, row in pandas.DataFrame(edited_df).iterrows():
                u, v = int(row["From"]), int(row["To"])
                st.session_state.edge_custom_names[(u, v)] = row["Name"]
                st.session_state.net_data["matrix"][u][v] = [row["Speed"], row["Lanes"]]

        with c_fix:
            st.info(t("check_hint"))

            feedback = st.text_area(t("feedback_label"), height=100)

            col_btn1, col_btn2 = st.columns(2)
            if col_btn1.button(t("fix_btn")):
                if not feedback:
                    st.warning(t("warn_input_feedback"))
                else:
                    with st.spinner(t("spinner_ai_fixing")):
                        fix_image = rebuild_uploaded_image()
                        new_res, new_hist = call_ai_to_fix(
                            api_key,
                            st.session_state.chat_history,
                            feedback,
                            image_file=fix_image,
                            model_brand=st.session_state.get("selected_model", "Gemini"),
                            save_trace=False
                        )
                        if new_res and new_hist:
                            new_payload = extract_topogen_payload(new_res)
                            new_coords, new_matrix = clean_and_parse_json(new_res)
                            if new_coords and new_matrix:
                                save_ui_payload_snapshot(new_payload, "manual_refine", raw_response=new_res)
                                adopt_ai_payload(new_payload, new_hist)
                                st.success(t("success_net_updated"))
                                st.rerun()
                            else:
                                st.error(t("err_ai_update_fail"))
                        else:
                            st.error(t("err_ai_call_fail"))

            if col_btn2.button(t("confirm_btn"), type="primary"):
                st.session_state.step = 3
                st.rerun()

        if st.button(t("back_btn")):
            st.session_state.step = 1
            st.rerun()
    elif st.session_state.step == 3:
        st.subheader(t("step3_title"))

        coords = st.session_state.net_data["coords"]
        matrix = st.session_state.net_data["matrix"]
        valid_edges = []
        n = len(coords)
        for i in range(n):
            for j in range(n):
                if matrix[i][j]:
                    e_name = st.session_state.edge_custom_names.get((i, j), f"E_{i}_to_{j}")
                    valid_edges.append(e_name)
        valid_edges.sort()

        extracted_flows = st.session_state.ai_extracted_params.get("traffic_flows", [])
        if extracted_flows:
            st.info(f"AI prefilled {len(st.session_state.user_flows)} traffic flow suggestion(s) from the text description.")
            with st.expander("Extracted Flow JSON", expanded=False):
                st.json(extracted_flows)

        col_map, col_input = st.columns([1, 1])
        with col_map:
            st.write(t("net_preview_lbl"))
            fig = skill_plot_with_edges(coords, matrix)
            st.pyplot(fig)
            skill_synthesis(coords, matrix, "ai_network.net.xml", edge_names=st.session_state.edge_custom_names)
        with col_input:
            st.write(t("flow_config"))

            with st.form("flow_form"):
                c_a, c_b = st.columns(2)
                src = c_a.selectbox(t("src_edge"), valid_edges)
                dst = c_b.selectbox(t("dst_edge"), valid_edges, index=len(valid_edges) - 1)

                c_c, c_d = st.columns(2)
                cnt = c_c.number_input(t("veh_count"), 1, 10000, 200)
                c_t1, c_t2 = st.columns(2)
                t_start = c_t1.number_input(t("start_time"), 0, 3600, 0)
                t_end = c_t2.number_input(t("end_time"), 0, 7200, 3600)
                st.write(t("veh_ratio"))
                c_v1, c_v2, c_v3, c_v4 = st.columns(4)
                r_car = c_v1.number_input(t("car"), 0.0, 1.0, 0.8, step=0.1)
                r_truck = c_v2.number_input(t("truck"), 0.0, 1.0, 0.1, step=0.1)
                r_bus = c_v3.number_input(t("bus"), 0.0, 1.0, 0.1, step=0.1)
                r_moto = c_v4.number_input(t("moto"), 0.0, 1.0, 0.0, step=0.1)
                if st.form_submit_button(t("add_flow")):
                    total_ratio = r_car + r_truck + r_bus + r_moto
                    if src == dst:
                        st.error(t("err_same_edge"))
                    elif t_end <= t_start:
                        st.error(t("err_time_order"))
                    elif abs(total_ratio - 1.0) > 0.01:
                        st.error(t("err_ratio_sum", val=total_ratio))
                    else:
                        st.session_state.user_flows.append({
                            "src": src, "dst": dst, "count": cnt,
                            "start_time": t_start, "end_time": t_end,
                            "ratios": {
                                "passenger": r_car, "truck": r_truck,
                                "bus": r_bus, "motorcycle": r_moto
                            }
                        })
                        st.success(t("success_add_flow", src=src, dst=dst))
            if st.session_state.user_flows:
                st.divider()
                st.write(t("flow_table_header"))
                st.caption(t("flow_table_hint"))
                flat_flows = []
                for f in st.session_state.user_flows:
                    r = f.get("ratios", {})
                    flat_flows.append({
                        "From": f["src"],
                        "To": f["dst"],
                        "Count": f["count"],
                        "Start (s)": f["start_time"],
                        "End (s)": f["end_time"],
                        "Car": r.get("passenger", 0.0),
                        "Truck": r.get("truck", 0.0),
                        "Bus": r.get("bus", 0.0),
                        "Moto": r.get("motorcycle", 0.0)
                    })
                df_flows = pandas.DataFrame(flat_flows)
                edited_df = st.data_editor(
                    df_flows,
                    num_rows="dynamic",
                    use_container_width=True,
                    key="flow_editor",
                    column_config={
                        "From": st.column_config.SelectboxColumn(t("col_from"), options=valid_edges, required=True),
                        "To": st.column_config.SelectboxColumn(t("col_to"), options=valid_edges, required=True),
                        "Count": st.column_config.NumberColumn(t("col_count"), min_value=1, max_value=10000),
                        "Start (s)": st.column_config.NumberColumn(t("col_start"), min_value=0),
                        "End (s)": st.column_config.NumberColumn(t("col_end"), min_value=1),
                        "Car": st.column_config.NumberColumn(t("col_car"), min_value=0.0, max_value=1.0, step=0.1),
                        "Truck": st.column_config.NumberColumn(t("col_truck"), min_value=0.0, max_value=1.0, step=0.1),
                        "Bus": st.column_config.NumberColumn(t("col_bus"), min_value=0.0, max_value=1.0, step=0.1),
                        "Moto": st.column_config.NumberColumn(t("col_moto"), min_value=0.0, max_value=1.0, step=0.1),
                    }
                )
                reconstructed_flows = []
                for _, row in edited_df.iterrows():
                    if not row["From"] or not row["To"]:
                        continue

                    reconstructed_flows.append({
                        "src": row["From"],
                        "dst": row["To"],
                        "count": int(row["Count"]),
                        "start_time": float(row["Start (s)"]),
                        "end_time": float(row["End (s)"]),
                        "ratios": {
                            "passenger": float(row["Car"]),
                            "truck": float(row["Truck"]),
                            "bus": float(row["Bus"]),
                            "motorcycle": float(row["Moto"])
                        }
                    })
                st.session_state.user_flows = reconstructed_flows

                if st.button(t("clear_flow"), key="btn_clear_flow"):
                    st.session_state.user_flows = []
                    st.rerun()

        st.divider()
        col_next, col_back = st.columns([3, 1])
        if col_next.button(t("next_step4"), type="primary"):
            if not st.session_state.user_flows:
                st.warning(t("warn_no_flow"))
                return
            st.session_state.step = 4
            st.rerun()
        if col_back.button(t("back_btn")):
            st.session_state.step = 2
            st.rerun()

    elif st.session_state.step == 4:
        st.subheader(t("step4_title"))
        st.write(t("veh_params"))
        v_types = ["passenger", "truck", "bus", "motorcycle"]
        selected_type = st.selectbox(t("select_type"), v_types)

        tab1, tab2, tab3, tab4 = st.tabs([t("tab_tls"), t("tab_phys"), t("tab_model"), t("tab_sim")])

        with tab4:
            st.write(t("global_sim"))
            sim_delay = st.slider(t("sim_delay"), 0, 1000, 50, help=t("help_sim_delay"))
            gen_det_logic = st.checkbox(t("gen_detectors"), value=True)

        with tab1:
            st.write(t("set_tls"))
            net_file = "ai_network.net.xml"
            if os.path.exists(net_file) and not st.session_state.tls_data:
                tls_data, tls_nodes = extract_tls_from_net(net_file)
                st.session_state.tls_data = apply_extracted_tls_hints(
                    st.session_state.ai_extracted_params.get("tls_settings", {}),
                    tls_data,
                    tls_nodes
                )
                st.session_state.tls_nodes = tls_nodes

            extracted_tls = st.session_state.ai_extracted_params.get("tls_settings", {})
            if extracted_tls:
                with st.expander("Extracted TLS JSON", expanded=False):
                    st.json(extracted_tls)

            if not st.session_state.tls_data:
                st.info(t("no_tls_data"))
            else:
                c_map, c_edit = st.columns([1, 1])
                with c_map:
                    st.write(t("tls_map"))
                    coords = st.session_state.net_data["coords"]
                    matrix = st.session_state.net_data["matrix"]
                    fig = skill_plot_with_tls(coords, matrix, st.session_state.tls_nodes)
                    st.pyplot(fig)

                with c_edit:
                    tls_ids = list(st.session_state.tls_data.keys())
                    if tls_ids:
                        if st.session_state.next_selected_tls_id in tls_ids:
                            st.session_state.selected_tls_id = st.session_state.next_selected_tls_id
                        st.session_state.next_selected_tls_id = None
                        if st.session_state.selected_tls_id not in tls_ids:
                            st.session_state.selected_tls_id = tls_ids[0]
                        selected_tls = st.selectbox(
                            t("select_tls"),
                            tls_ids,
                            index=tls_ids.index(st.session_state.selected_tls_id),
                            key="selected_tls_id"
                        )
                    else:
                        selected_tls = None

                    if selected_tls:
                        data = st.session_state.tls_data[selected_tls]
                        st.caption(f"{t('editing')} {selected_tls}")
                        if st.button("Delete Selected TLS", key="delete_selected_tls_btn"):
                            remaining_tls_ids = [tls_id for tls_id in tls_ids if tls_id != selected_tls]
                            st.session_state.removed_tls_ids.add(str(selected_tls))
                            st.session_state.tls_data.pop(selected_tls, None)
                            st.session_state.tls_nodes = {
                                node_id: tls_id for node_id, tls_id in st.session_state.tls_nodes.items()
                                if str(tls_id) != str(selected_tls)
                            }
                            for widget_key in (
                                f"type_{selected_tls}",
                                f"off_{selected_tls}",
                                f"ph_{selected_tls}",
                                f"save_btn_{selected_tls}"
                            ):
                                st.session_state.pop(widget_key, None)
                            st.session_state.next_selected_tls_id = remaining_tls_ids[0] if remaining_tls_ids else None
                            st.success(f"TLS {selected_tls} has been removed from the current plan.")
                            st.rerun()

                        c_t1, c_t2 = st.columns(2)
                        new_type = c_t1.selectbox(t("type"), ["actuated", "static"],
                                                  index=0 if data["type"] == "actuated" else 1,
                                                  key=f"type_{selected_tls}")
                        new_offset = c_t2.number_input(t("offset"), 0.0, 300.0, float(data["offset"]),
                                                       key=f"off_{selected_tls}")

                        st.session_state.tls_data[selected_tls]["type"] = new_type
                        st.session_state.tls_data[selected_tls]["offset"] = new_offset
                        if new_type == "actuated":
                            if "params" not in st.session_state.tls_data[selected_tls]:
                                st.session_state.tls_data[selected_tls]["params"] = {}

                            cur_max_gap = float(st.session_state.tls_data[selected_tls]["params"].get("max-gap", 3.0))
                            new_max_gap = st.number_input(t("max_gap"), 1.0, 10.0, cur_max_gap, help=t("help_max_gap"))
                            st.session_state.tls_data[selected_tls]["params"]["max-gap"] = new_max_gap

                        with st.expander(t("legend")):
                            st.markdown(f"""
                            - {t("tls_state_G")}
                            - {t("tls_state_g")}
                            - {t("tls_state_y")}
                            - {t("tls_state_r")}
                            """)

                        st.write(t("phases"))
                        phases = data["phases"]
                        df_phases = pandas.DataFrame(phases)

                        if "minDur" not in df_phases.columns:
                            df_phases["minDur"] = df_phases["duration"]
                        if "maxDur" not in df_phases.columns:
                            df_phases["maxDur"] = df_phases["duration"]

                        column_config = {
                            "duration": st.column_config.NumberColumn("Duration (s)", min_value=1.0, max_value=300.0),
                            "state": st.column_config.TextColumn("State (G/y/r)", help=t("help_state"))
                        }

                        if new_type == "actuated":
                            column_config["minDur"] = st.column_config.NumberColumn("MinDur (s)", min_value=1.0,
                                                                                    max_value=300.0)
                            column_config["maxDur"] = st.column_config.NumberColumn("MaxDur (s)", min_value=1.0,
                                                                                    max_value=300.0)

                        edited_df = st.data_editor(
                            df_phases,
                            column_config=column_config,
                            num_rows="dynamic",
                            key=f"ph_{selected_tls}"
                        )

                        if "connections" in data:
                            st.write(t("connections"))
                            conns = data["connections"]
                            sorted_indices = sorted(conns.keys())
                            conn_list = []
                            for idx in sorted_indices:
                                c = conns[idx]
                                dir_map = {
                                    "s": t("dir_s"),
                                    "l": t("dir_l"),
                                    "r": t("dir_r"),
                                    "t": t("dir_t"),
                                    "L": t("dir_L"),
                                    "R": t("dir_R")
                                }
                                conn_list.append({
                                    "Index": idx,
                                    "From": c["from"],
                                    "To": c["to"],
                                    "Dir": dir_map.get(c["dir"], c["dir"])
                                })
                            st.dataframe(conn_list, hide_index=True)
                        else:
                            st.caption(t("no_conn_info"))

                        new_phases = []
                        for idx, row in edited_df.iterrows():
                            new_phases.append({
                                "duration": float(row["duration"]),
                                "state": row["state"],
                                "minDur": float(row.get("minDur", row["duration"])),
                                "maxDur": float(row.get("maxDur", row["duration"]))
                            })

                        if st.button(t("apply_tls_changes"), key=f"save_btn_{selected_tls}"):
                            st.session_state.tls_data[selected_tls]["phases"] = new_phases
                            st.session_state.tls_data[selected_tls]["cycle"] = sum(p["duration"] for p in new_phases)
                            st.success(t("tls_saved_success"))
                            st.rerun()

                        total_cycle = sum(p["duration"] for p in new_phases)
                        st.caption(t("total_cycle", val=total_cycle))

                        total_cycle = sum(p["duration"] for p in new_phases)
                        st.caption(t("total_cycle", val=total_cycle))

                        if st.button(t("validate_btn")):
                            valid = True
                            error_msgs = []

                            expected_len = 0
                            if "connections" in data and data["connections"]:
                                expected_len = len(data["connections"])
                            elif phases:
                                expected_len = len(phases[0]["state"])

                            for i, p in enumerate(new_phases):
                                s = p["state"]
                                d = p["duration"]
                                if d <= 0:
                                    valid = False
                                    error_msgs.append(t("err_duration", i=i + 1))
                                if len(s) != expected_len:
                                    valid = False
                                    error_msgs.append(t("err_len", i=i + 1, len=len(s), exp=expected_len))
                                if not all(c in "Ggyr" for c in s):
                                    valid = False
                                    error_msgs.append(t("err_char", i=i + 1))

                            if valid:
                                st.success(t("valid_phases"))
                            else:
                                st.error(t("invalid_phases"))
                                for msg in error_msgs:
                                    st.write(f"- {msg}")

        with tab2:
            st.caption(f"{t('editing')} {selected_type}")
            extracted_vtype_params = st.session_state.ai_extracted_params.get("vtype_params", {})
            if extracted_vtype_params:
                with st.expander("Extracted Vehicle/Model JSON", expanded=False):
                    st.json(extracted_vtype_params)

            defaults = {
                "passenger": {"length": 5.0, "maxSpeed": 50.0, "accel": 2.6, "decel": 4.5},
                "truck": {"length": 7.0, "maxSpeed": 30.0, "accel": 1.5, "decel": 3.0},
                "bus": {"length": 12.0, "maxSpeed": 25.0, "accel": 1.2, "decel": 2.5},
                "motorcycle": {"length": 2.5, "maxSpeed": 55.0, "accel": 5.0, "decel": 6.0}
            }

            current_params = defaults[selected_type].copy()
            if isinstance(st.session_state.vtype_params.get(selected_type), dict):
                current_params.update(st.session_state.vtype_params[selected_type])

            c1, c2 = st.columns(2)
            new_len = c1.number_input(t("lbl_veh_len"), 1.0, 30.0, float(current_params["length"]),
                                      key=f"len_{selected_type}")
            new_speed = c2.number_input(t("lbl_max_speed"), 1.0, 100.0, float(current_params["maxSpeed"]),
                                        key=f"spd_{selected_type}")
            new_accel = c1.number_input(t("lbl_max_accel"), 0.1, 10.0, float(current_params["accel"]),
                                        key=f"acc_{selected_type}")
            new_decel = c2.number_input(t("lbl_max_decel"), 0.1, 10.0, float(current_params["decel"]),
                                        key=f"dec_{selected_type}")

            if selected_type not in st.session_state.vtype_params:
                st.session_state.vtype_params[selected_type] = {}
            st.session_state.vtype_params[selected_type].update({
                "length": new_len, "maxSpeed": new_speed, "accel": new_accel, "decel": new_decel
            })

        with tab3:
            st.caption(f"{t('editing')} {selected_type}")

            cur_cf = st.session_state.vtype_params.get(selected_type, {}).get("carFollowModel", "Krauss")
            cur_gap = st.session_state.vtype_params.get(selected_type, {}).get("minGap", 2.5)
            cur_tau = st.session_state.vtype_params.get(selected_type, {}).get("tau", 1.0)
            cur_lc = st.session_state.vtype_params.get(selected_type, {}).get("lcStrategic", 1.0)

            cf_model = st.selectbox(t("lbl_cf_model"), ["Krauss", "IDM", "Wiedemann"],
                                    index=["Krauss", "IDM", "Wiedemann"].index(cur_cf) if cur_cf in ["Krauss", "IDM",
                                                                                                     "Wiedemann"] else 0,
                                    key=f"cf_{selected_type}")

            c_cf1, c_cf2 = st.columns(2)
            min_gap = c_cf1.number_input(t("lbl_min_gap"), 0.0, 10.0, float(cur_gap), key=f"gap_{selected_type}")
            tau = c_cf2.number_input(t("lbl_tau"), 0.1, 3.0, float(cur_tau), key=f"tau_{selected_type}")

            cf_params = {}
            if cf_model == "Krauss":
                cur_sigma = st.session_state.vtype_params.get(selected_type, {}).get("sigma", 0.5)
                sigma = st.slider(t("lbl_sigma"), 0.0, 1.0, float(cur_sigma), help=t("help_sigma"),
                                  key=f"sigma_{selected_type}")
                cf_params["sigma"] = sigma

            elif cf_model == "IDM":
                cur_delta = st.session_state.vtype_params.get(selected_type, {}).get("delta", 4.0)
                cur_step = st.session_state.vtype_params.get(selected_type, {}).get("stepping", 0.25)

                c_idm1, c_idm2 = st.columns(2)
                delta = c_idm1.number_input(t("lbl_delta"), 1.0, 10.0, float(cur_delta), help=t("help_delta"),
                                            key=f"delta_{selected_type}")
                stepping = c_idm2.number_input(t("lbl_stepping"), 0.01, 1.0, float(cur_step), help=t("help_stepping"),
                                               key=f"step_{selected_type}")

                cf_params["delta"] = delta
                cf_params["stepping"] = stepping

            elif cf_model == "Wiedemann":
                cur_sec = st.session_state.vtype_params.get(selected_type, {}).get("security", 0.5)
                cur_est = st.session_state.vtype_params.get(selected_type, {}).get("estimation", 0.5)

                c_w1, c_w2 = st.columns(2)
                security = c_w1.number_input(t("lbl_security"), 0.1, 10.0, float(cur_sec), key=f"sec_{selected_type}")
                estimation = c_w2.number_input(t("lbl_estimation"), 0.1, 10.0, float(cur_est),
                                               key=f"est_{selected_type}")

                cf_params["security"] = security
                cf_params["estimation"] = estimation

            st.divider()
            st.write(t("header_lc_params"))

            # Lane-changing model parameters.
            cur_lc_coop = st.session_state.vtype_params.get(selected_type, {}).get("lcCooperative", 1.0)
            cur_lc_gain = st.session_state.vtype_params.get(selected_type, {}).get("lcSpeedGain", 1.0)
            cur_lc_right = st.session_state.vtype_params.get(selected_type, {}).get("lcKeepRight", 1.0)
            cur_lc_assert = st.session_state.vtype_params.get(selected_type, {}).get("lcAssertive", 1.0)

            c_lc1, c_lc2 = st.columns(2)
            lc_strat = c_lc1.slider(t("lbl_lc_strat"), 0.0, 10.0, float(cur_lc), help=t("help_lc_strat"),
                                    key=f"lc_{selected_type}")
            lc_coop = c_lc2.slider(t("lbl_lc_coop"), 0.0, 1.0, float(cur_lc_coop), help=t("help_lc_coop"),
                                   key=f"lccoop_{selected_type}")

            c_lc3, c_lc4 = st.columns(2)
            lc_gain = c_lc3.number_input(t("lbl_lc_gain"), 0.0, 10.0, float(cur_lc_gain), help=t("help_lc_gain"),
                                         key=f"lcgain_{selected_type}")
            lc_right = c_lc4.number_input(t("lbl_lc_right"), 0.0, 10.0, float(cur_lc_right), help=t("help_lc_right"),
                                          key=f"lcright_{selected_type}")

            lc_assert = st.slider(t("lbl_lc_assert"), 1.0, 10.0, float(cur_lc_assert), help=t("help_lc_assert"),
                                  key=f"lcassert_{selected_type}")

            update_dict = {
                "carFollowModel": cf_model,
                "minGap": min_gap,
                "tau": tau,
                "lcStrategic": lc_strat,
                "lcCooperative": lc_coop,
                "lcSpeedGain": lc_gain,
                "lcKeepRight": lc_right,
                "lcAssertive": lc_assert
            }
            update_dict.update(cf_params)

            st.session_state.vtype_params[selected_type].update(update_dict)

        st.divider()
        col_start, col_back = st.columns([3, 1])

        if col_start.button(t("start_sim"), type="primary"):
            # 1. Prepare Validated GIR (Graph-based Intermediate Representation)
            coords = st.session_state.net_data["coords"]
            matrix = st.session_state.net_data["matrix"]

            # 2. Execution Orchestration (Algorithm 3 in the paper)
            with st.status("TopoGen Agent: Orchestrating Acting Layer Skills...", expanded=True) as status:

                # --- Skill 1: Topological Synthesis ---
                st.write("Invoking Skill: topological-synthesis...")
                skill_synthesis(
                    coords,
                    matrix,
                    output_filename="ai_network.net.xml",
                    edge_names=st.session_state.edge_custom_names,
                    tls_config=st.session_state.tls_config
                )
                strip_removed_tls_from_network("ai_network.net.xml", st.session_state.removed_tls_ids)

                # --- Skill 2: Traffic Demand Mapping ---
                st.write("Invoking Skill: demand-mapping...")
                rou_file, det_file = skill_demand(
                    "ai_network.net.xml",
                    st.session_state.user_flows,
                    vtype_params=st.session_state.vtype_params,
                    generate_detectors=gen_det_logic
                )

                # --- Skill 3: Temporal Logic Serialization & Merging ---
                final_net_file = "ai_network.net.xml"
                add_tls = None

                if st.session_state.tls_data:
                    st.write("Invoking Skill: temporal-logic-serialization...")
                    add_tls = skill_serialize_tls(
                        st.session_state.tls_data,
                        filename="tls.add.xml"
                    )

                    # Orchestration: Merging TLS artifacts into physical network
                    if add_tls:
                        st.write("Orchestration: Injecting temporal logic into network artifacts...")
                        try:
                            merged_net_file = "ai_network_merged.net.xml"
                            final_net_file = inject_tls_into_network(
                                "ai_network.net.xml",
                                st.session_state.tls_data,
                                merged_net_file
                            )
                            add_tls = None
                        except Exception as e:
                            st.error(f"Orchestration Error during merge: {e}")

                # 3. Consolidation of Supplementary Artifacts
                add_files = []
                if det_file: add_files.append(det_file)
                if add_tls: add_files.append(add_tls)
                final_add_file = ",".join(add_files) if add_files else None

                # --- Skill 4: Simulation Execution ---
                if rou_file:
                    st.write("Invoking Skill: simulation-orchestration...")
                    skill_execute_sim(
                        final_net_file,
                        rou_file,
                        final_add_file,
                        delay=sim_delay
                    )

                # Complete the Agent workflow
                status.update(label="Acting Layer Orchestration Complete!", state="complete")

        # UI Navigation
        if col_back.button(t("back_btn")):
            st.session_state.step = 3
            st.rerun()

    st.divider()
    st.subheader(t("results_title"))
    if st.button(t("refresh_det")):
        det_file = "det_out.xml"

        if os.path.exists(det_file):
            try:
                tree = ET.parse(det_file)
                root = tree.getroot()
                data = []
                for interval in root.findall('interval'):
                    data.append({
                        "Edge/Lane ID": interval.get('id'),
                        "Time Start": float(interval.get('begin')),
                        "Time End": float(interval.get('end')),
                        "Vehicle Count": int(interval.get('nVehContrib')),
                        "Avg Speed (m/s)": float(interval.get('speed')),
                        "Occupancy (%)": float(interval.get('occupancy'))
                    })

                if data:
                    st.success(t("success_read", count=len(data)))
                    st.dataframe(data)

                    import pandas as pd
                    df = pd.DataFrame(data)
                    active_df = df[df["Vehicle Count"] > 0]

                    if not active_df.empty:
                        st.write(t("chart_title"))
                        st.bar_chart(active_df.set_index("Edge/Lane ID")["Avg Speed (m/s)"])
                    else:
                        st.info(t("no_veh"))

                else:
                    st.warning(t("wait_data"))

            except Exception as e:
                st.error(t("err_read_file", e=e))
        else:
            st.warning(t("no_det_file"))


if __name__ == "__main__":
    main()
