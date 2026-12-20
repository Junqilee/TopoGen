"""
TopoGen: Reasoning Layer (The Brain)
This module implements the neuro-symbolic reasoning pipeline, including
multi-modal intent parsing and the Generator-Auditor negotiation protocol.
"""

import re
import json
import datetime
import os
import base64
import time
from pathlib import Path
from openai import OpenAI
import streamlit as st


def empty_extracted_params():
    """Canonical empty structure for auxiliary parameters extracted from user intent."""
    return {
        "traffic_flows": [],
        "tls_settings": {},
        "vtype_params": {}
    }


def normalize_extracted_params(params):
    """Normalizes optional parameter blocks so downstream UI can consume them safely."""
    normalized = empty_extracted_params()
    if not isinstance(params, dict):
        return normalized

    if isinstance(params.get("traffic_flows"), list):
        normalized["traffic_flows"] = params["traffic_flows"]
    if isinstance(params.get("tls_settings"), dict):
        normalized["tls_settings"] = params["tls_settings"]
    if isinstance(params.get("vtype_params"), dict):
        normalized["vtype_params"] = params["vtype_params"]
    return normalized


def normalize_edge_record(edge):
    """Normalizes a single directed edge item into a canonical sparse format."""
    if not isinstance(edge, dict):
        return None

    src = edge.get("from", edge.get("src", edge.get("u")))
    dst = edge.get("to", edge.get("dst", edge.get("v")))
    if not isinstance(src, int) or not isinstance(dst, int):
        return None

    speed = edge.get("speed_mps", edge.get("speed", 13.9))
    lanes = edge.get("num_lanes", edge.get("lanes", 1))
    if not isinstance(speed, (int, float)) or not isinstance(lanes, (int, float)):
        return None

    return {
        "from": src,
        "to": dst,
        "speed_mps": float(speed),
        "num_lanes": float(lanes)
    }



def build_adjacency_matrix_from_edges(coords, edges):
    """Builds the legacy N x N adjacency matrix from a sparse edge list."""
    if not isinstance(coords, list) or not coords:
        return None
    if not isinstance(edges, list):
        return None

    n = len(coords)
    matrix = [[None for _ in range(n)] for _ in range(n)]
    seen = set()

    for raw_edge in edges:
        edge = normalize_edge_record(raw_edge)
        if edge is None:
            return None
        src = edge["from"]
        dst = edge["to"]
        if src < 0 or dst < 0 or src >= n or dst >= n or src == dst:
            return None
        key = (src, dst)
        if key in seen:
            return None
        seen.add(key)
        matrix[src][dst] = [edge["speed_mps"], edge["num_lanes"]]

    for idx in range(n):
        row_has = any(cell is not None for cell in matrix[idx])
        col_has = any(matrix[r][idx] is not None for r in range(n))
        if not row_has and not col_has:
            return None
    return matrix



def extract_graph_payload(raw_text):
    """Parses either the new node_coordinates+edges schema or the legacy matrix schema."""
    if not raw_text or str(raw_text).lower() == "null":
        return None

    try:
        text = re.sub(r"```(?:json)?", "", raw_text, flags=re.IGNORECASE)
        text = text.replace("```", "").strip()

        match = re.search(r"(\{[\s\S]*\})", text)
        if not match:
            return None

        data = json.loads(match.group(1), strict=False)
        if not data or not isinstance(data, dict):
            return None

        if isinstance(data.get("final_solution"), dict):
            data = data["final_solution"]

        coords = data.get("node_coordinates")
        matrix = data.get("adjacency_matrix")
        edges = data.get("edges")

        if coords is None:
            return None

        if matrix is None and isinstance(edges, list):
            matrix = build_adjacency_matrix_from_edges(coords, edges)
        if coords is None or matrix is None:
            return None
        if not is_valid_topology(coords, matrix):
            return None

        payload = {
            "node_coordinates": coords,
            "adjacency_matrix": matrix,
            "edges": edges if isinstance(edges, list) else [],
            "traffic_flows": data.get("traffic_flows", []),
            "tls_settings": data.get("tls_settings", {}),
            "vtype_params": data.get("vtype_params", {})
        }
        payload.update(normalize_extracted_params(payload))
        return payload
    except Exception:
        return None



def is_valid_topology(coords, matrix):
    """Checks whether the topology is a usable N x N graph payload."""
    if not isinstance(coords, list) or not coords:
        return False
    if not isinstance(matrix, list):
        return False

    n = len(coords)
    if len(matrix) != n:
        return False

    for coord in coords:
        if not isinstance(coord, (list, tuple)) or len(coord) != 2:
            return False
        if not all(isinstance(v, (int, float)) for v in coord):
            return False

    for row in matrix:
        if not isinstance(row, list) or len(row) != n:
            return False
        for cell in row:
            if cell is None:
                continue
            if not isinstance(cell, (list, tuple)) or len(cell) != 2:
                return False
            speed, lanes = cell
            if not isinstance(speed, (int, float)):
                return False
            if not isinstance(lanes, (int, float)):
                return False

    return True


def encode_image_to_base64(image_file):
    """Converts Streamlit uploaded image to Base64 for MLLM ingestion."""
    try:
        if image_file is None:
            return None
        if hasattr(image_file, "getvalue"):
            raw_bytes = image_file.getvalue()
        elif isinstance(image_file, (bytes, bytearray)):
            raw_bytes = bytes(image_file)
        else:
            with open(image_file, "rb") as f:
                raw_bytes = f.read()
        return base64.b64encode(raw_bytes).decode("utf-8")
    except Exception:
        return None


def detect_image_mime_type(image_file):
    """Best-effort MIME detection for local/offline experiment images."""
    try:
        name = getattr(image_file, "name", None)
        if name is None and isinstance(image_file, (str, os.PathLike)):
            name = str(image_file)
        suffix = Path(name).suffix.lower() if name else ""
        if suffix == ".png":
            return "image/png"
        if suffix in {".jpg", ".jpeg"}:
            return "image/jpeg"
        if suffix == ".webp":
            return "image/webp"
    except Exception:
        pass
    return "image/jpeg"


def get_runtime_setting(key, default):
    """Safely reads a runtime setting in both Streamlit and CLI contexts."""
    try:
        return st.session_state.get(key, default)
    except Exception:
        return default


def report_runtime_error(message):
    """Reports an error in Streamlit when available, otherwise prints to stdout."""
    try:
        st.error(message)
    except Exception:
        print(message)


def report_runtime_status(level, message, ui_feedback=True):
    """Reports status messages in both Streamlit and CLI contexts."""
    if not ui_feedback:
        print(message)
        return
    try:
        if level == "success":
            st.success(message)
        elif level == "warning":
            st.warning(message)
        elif level == "info":
            st.info(message)
        else:
            st.write(message)
    except Exception:
        print(message)


def save_structured_payload(
    payload,
    output_path=None,
    output_dir="structured_outputs",
    file_prefix="payload",
    metadata=None,
    raw_response=None
):
    """Saves a parsed structured payload plus optional metadata to JSON."""
    if payload is None:
        return None

    if output_path is None:
        os.makedirs(output_dir, exist_ok=True)
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_prefix = re.sub(r"[^A-Za-z0-9_.-]", "_", file_prefix or "payload")
        output_path = os.path.join(output_dir, f"{safe_prefix}_{timestamp}.json")
    else:
        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)

    record = {
        "timestamp": str(datetime.datetime.now()),
        "payload": payload
    }
    if isinstance(metadata, dict):
        record["metadata"] = metadata

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=2)
    return output_path



def save_iteration_payload_records(iteration_records, output_json_path=None, file_prefix="prediction"):
    """Saves every recorded negotiation payload, including invalid/empty payload snapshots."""
    if not iteration_records:
        return []

    if output_json_path:
        output_dir = Path(output_json_path).parent / "iteration_payloads"
    else:
        output_dir = Path("structured_outputs") / f"{re.sub(r'[^A-Za-z0-9_.-]', '_', file_prefix or 'prediction')}_iterations"
    output_dir.mkdir(parents=True, exist_ok=True)

    saved_paths = []
    for idx, record in enumerate(iteration_records, start=1):
        scheme_label = re.sub(r"[^A-Za-z0-9_.-]", "_", record.get("scheme_label") or f"scheme_{idx}")
        output_path = output_dir / f"{idx:02d}_{scheme_label}.json"
        payload_wrapper = {
            "timestamp": str(datetime.datetime.now()),
            "payload": record.get("payload"),
            "metadata": record.get("metadata", {})
        }
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(payload_wrapper, f, ensure_ascii=False, indent=2)
        saved_paths.append(str(output_path))
    return saved_paths


def build_multimodal_prompt(user_text=None, has_image=False):
    """Extended prompt that extracts topology plus supplementary simulation parameters."""
    prompt_parts = []

    if has_image:
        prompt_parts.append(
            "You are a Traffic Engineering Expert specializing in extracting topological road network structures from sketches or maps. "
            "Analyze the provided visual and textual inputs to identify all intersections (nodes) and sparse directed road connections (edges)."
        )
    else:
        prompt_parts.append(
            "You are a Traffic Simulation Assistant. Transform the following natural language requirements into a structured sparse road network graph."
        )

    prompt_parts.append(
        """Return strict JSON with these fields:
1. `node_coordinates`: [[x1,y1], [x2,y2], ...]
2. `edges`: [{"from": i, "to": j, "speed_mps": 13.9, "num_lanes": 1}, ...]
3. `traffic_flows`: array
4. `tls_settings`: object
5. `vtype_params`: object

Topology rules:
- Preserve node numbering from the image when labels exist.
- Maintain geometric proportions.
- Every node must connect to at least one other node; do not leave isolated nodes.
- Each edge object represents one directed road from `from` to `to`.
- Use valid node ids only.
- Do not output duplicate directed edges.
- Do not output extra topology fields such as adjacency_matrix.
- Default speed is 13.9 and default lanes is 1 unless the input clearly specifies otherwise.

Supplementary parameter rules:
- If traffic demand, signal settings, or vehicle/model parameters are missing or uncertain, return empty arrays/objects instead of inventing them.
- `traffic_flows` items should use edge references in the form `{ "node_id": i, "to": j }` for both `from` and `to`.
- Each directional demand should be represented by a single flow object, not split into separate objects by vehicle type.
- For each flow, return `count`, `start_time`, `end_time`, and a `ratios` object such as `{ "passenger": 0.75, "truck": 0.15, "bus": 0.08, "motorcycle": 0.02 }`.
- Do not use per-type records such as separate items with `vtype` and `vehsPerHour` unless absolutely unavoidable.
- `tls_settings` may contain `global` and `junctions`. `global` may include `type`, `cycle`, `offset`, and `params`. Each entry in `junctions` may include `node_id`, `tl_id`, `type`, `cycle`, `offset`, `params`, and `phases`.
- Put `cycle` at the top level of `global` or each junction item. Do not nest `cycle` inside `params`.
- Reserve `params` for SUMO TLS parameters such as `max-gap`.
- `vtype_params` should use SUMO-style keys such as `length`, `maxSpeed`, `accel`, `decel`, `carFollowModel`, `minGap`, `tau`, `sigma`, `delta`, `stepping`, `security`, `estimation`, `lcStrategic`, `lcCooperative`, `lcSpeedGain`, `lcKeepRight`, and `lcAssertive`.

Example:
{
  "node_coordinates": [[0, 0], [100, 0], [50, 87]],
  "edges": [{"from": 0, "to": 1, "speed_mps": 13.9, "num_lanes": 2}, {"from": 1, "to": 0, "speed_mps": 13.9, "num_lanes": 2}, {"from": 0, "to": 2, "speed_mps": 13.9, "num_lanes": 1}, {"from": 2, "to": 0, "speed_mps": 13.9, "num_lanes": 1}],
  "traffic_flows": [{"from": {"node_id": 0, "to": 1}, "to": {"node_id": 1, "to": 0}, "count": 900, "start_time": 0, "end_time": 3600, "ratios": {"passenger": 0.75, "truck": 0.15, "bus": 0.08, "motorcycle": 0.02}}],
  "tls_settings": {"global": {}, "junctions": []},
  "vtype_params": {}
}

Return only pure JSON."""
    )

    if user_text:
        prompt_parts.append(f'### USER SUPPLEMENTARY REQUIREMENTS: "{user_text}"')
    return "\n".join(prompt_parts)


def save_full_llm_trace(model_brand, model_name, prompt, messages, response_text, image_file=None, log_label="llm_call"):
    """No-op in the public release; full LLM transcripts are not saved."""
    return None


def call_llm_engine(
    model_brand,
    api_key,
    prompt,
    history=None,
    image_file=None,
    log_label="llm_call",
    temperature=None,
    save_trace=None
):
    if history is None:
        history = []
    temp = get_runtime_setting("temp", 0.1) if temperature is None else temperature

    provider = model_brand or "Gemini"
    b_url = "https://us.novaiapi.com/v1"
    if provider == "Gemini":
        m_name = "gemini-2.5-pro"
    elif provider == "DeepSeek":
        m_name = "deepseek-chat"
    elif provider == "Qwen":
        m_name = "qwen3.5"
    elif provider in {"Qwen-Open", "QwenOpen", "Qwen_Open"}:
        b_url = "https://dashscope.aliyuncs.com/compatible-mode/v1"
        m_name = "qwen3.5-35b-a3b"
    elif provider == "GPT":
        m_name = "gpt-image-2"
    elif provider == "Grok":
        m_name = "grok-4.2"
    else:
        # Allow passing an exact provider/model id directly from automation scripts.
        m_name = provider

    import httpx
    custom_http_client = httpx.Client(proxies={}, verify=True)

    client = OpenAI(
        api_key=api_key,
        base_url=b_url,
        http_client=custom_http_client
    )

    messages = []
    for h in history:
        role = "user" if h["role"] == "user" else "assistant"
        content = h["parts"][0] if isinstance(h["parts"][0], str) else str(h["parts"][0])
        messages.append({"role": role, "content": content})

    current_content = []
    if image_file and provider != "DeepSeek":
        base64_str = encode_image_to_base64(image_file)
        if base64_str:
            mime_type = detect_image_mime_type(image_file)
            current_content.append({
                "type": "image_url",
                "image_url": {"url": f"data:{mime_type};base64,{base64_str}"}
            })

    current_content.append({"type": "text", "text": prompt})
    messages.append({"role": "user", "content": current_content})

    request_kwargs = {
        "model": m_name,
        "messages": messages,
        "temperature": temp,
        "stream": False,
    }

    try:
        response = client.chat.completions.create(**request_kwargs)
        ans_text = response.choices[0].message.content

        should_save_trace = get_runtime_setting("save_llm_conversations", False) if save_trace is None else save_trace
        if should_save_trace:
            save_full_llm_trace(
                model_brand=provider,
                model_name=m_name,
                prompt=prompt,
                messages=messages,
                response_text=ans_text,
                image_file=image_file,
                log_label=log_label
            )

        new_history = history + [
            {"role": "user", "parts": [prompt]},
            {"role": "model", "parts": [ans_text]}
        ]
        return ans_text.strip(), new_history

    except Exception as e:
        print(f"LLM API Call Failed: {e}")
        report_runtime_error(f"API call failed: {e}")
        return None, history

def call_google_ai_vision(api_key, text_prompt=None, image_file=None, model_brand=None, temperature=None, save_trace=None):
    """Entry point for initial Generator synthesis."""
    brand = model_brand or get_runtime_setting("selected_model", "Gemini")
    return call_llm_engine(
        brand,
        api_key,
        text_prompt,
        image_file=image_file,
        log_label="generator_initial",
        temperature=temperature,
        save_trace=save_trace
    )


def call_ai_to_fix(api_key, history, user_feedback, image_file=None, model_brand=None, temperature=None, save_trace=None):
    """Handles linguistic intervention for topological refinement."""
    brand = model_brand or get_runtime_setting("selected_model", "Gemini")
    prompt = (
        f"User Refinement Instruction: {user_feedback}\n"
        "Update the GIR (JSON) accordingly while maintaining overall topological consistency. "
        "Use the same sparse output schema with `node_coordinates` + `edges`, and also preserve/update `traffic_flows`, `tls_settings`, and `vtype_params` whenever they are still valid. "
        "If the instruction does not mention them and they cannot be inferred, keep them empty."
    )
    return call_llm_engine(
        brand,
        api_key,
        prompt,
        history=history,
        image_file=image_file,
        log_label="generator_refine",
        temperature=temperature,
        save_trace=save_trace
    )


def run_generation_once(
    model_brand,
    api_key,
    user_text,
    image_file=None,
    temperature=0.1,
    save_trace=False,
    output_json_path=None,
    file_prefix="prediction",
    extra_metadata=None,
    enable_ai_check=False,
    auditor_api_key=None,
    ui_feedback=False
):
    """CLI-friendly one-shot generation helper for automated experiments."""
    prompt = build_multimodal_prompt(user_text, image_file is not None)
    started = time.perf_counter()
    raw_response, history = call_llm_engine(
        model_brand,
        api_key,
        prompt,
        image_file=image_file,
        log_label=file_prefix,
        temperature=temperature,
        save_trace=save_trace
    )
    initial_elapsed = time.perf_counter() - started
    payload = extract_topogen_payload(raw_response)
    final_payload = payload
    iteration_records = [{
        "scheme_label": "initial_generator",
        "payload": payload,
        "raw_response": raw_response,
        "metadata": {
            "scheme_label": "initial_generator",
            "agent": "generator",
            "round_num": 0,
            "response_time_sec": initial_elapsed,
            "time_scope": "step",
            "is_final_total": False,
            "valid_payload": payload is not None
        }
    }]
    ai_check = {
        "enabled": enable_ai_check,
        "agreed": False,
        "used_payload_source": "initial",
        "logs": []
    }
    ai_check_elapsed = 0.0

    if enable_ai_check:
        if not auditor_api_key:
            raise ValueError("auditor_api_key is required when enable_ai_check=True")
        ai_check_started = time.perf_counter()
        final_coords, final_matrix, agreed, generator_final, auditor_final, logs, verified_payload = ai_cross_verification(
            api_key,
            auditor_api_key,
            prompt,
            raw_response,
            image_file=image_file,
            model_brand=model_brand,
            ui_feedback=ui_feedback,
            iteration_records=iteration_records
        )
        ai_check_elapsed = time.perf_counter() - ai_check_started
        ai_check = {
            "enabled": True,
            "agreed": agreed,
            "logs": logs,
            "generator_final": generator_final,
            "auditor_final": auditor_final
        }
        if agreed and verified_payload:
            final_payload = verified_payload
            ai_check["used_payload_source"] = "verified_final"
        else:
            final_payload = None
            ai_check["used_payload_source"] = "none"

    total_elapsed = time.perf_counter() - started
    iteration_records.append({
        "scheme_label": "final_total",
        "payload": final_payload,
        "raw_response": raw_response,
        "metadata": {
            "scheme_label": "final_total",
            "agent": "system",
            "round_num": -1,
            "response_time_sec": total_elapsed,
            "time_scope": "total",
            "is_final_total": True,
            "valid_payload": final_payload is not None
        }
    })
    metadata = {
        "model_brand": model_brand,
        "response_time_sec": total_elapsed,
        "initial_generation_time_sec": initial_elapsed,
        "ai_check_time_sec": ai_check_elapsed,
        "prompt": prompt,
        "has_image": image_file is not None,
        "ai_check": ai_check
    }
    if isinstance(extra_metadata, dict):
        metadata.update(extra_metadata)

    iteration_saved_paths = save_iteration_payload_records(iteration_records, output_json_path=output_json_path, file_prefix=file_prefix)

    saved_path = None
    if final_payload is not None:
        saved_path = save_structured_payload(
            final_payload,
            output_path=output_json_path,
            file_prefix=file_prefix,
            metadata=metadata,
            raw_response=raw_response
        )

    return {
        "prompt": prompt,
        "raw_response": raw_response,
        "payload": final_payload,
        "initial_payload": payload,
        "history": history,
        "response_time_sec": total_elapsed,
        "initial_generation_time_sec": initial_elapsed,
        "ai_check_time_sec": ai_check_elapsed,
        "saved_path": saved_path,
        "iteration_records": iteration_records,
        "iteration_saved_paths": iteration_saved_paths,
        "ai_check": ai_check
    }


def extract_topogen_payload(raw_text):
    """Parses the full model payload including optional extracted parameters."""
    return extract_graph_payload(raw_text)



def clean_and_parse_json(raw_text):
    """Compatibility wrapper returning only topology while allowing richer payloads."""
    payload = extract_graph_payload(raw_text)
    if payload is None:
        return None, None
    return payload.get("node_coordinates"), payload.get("adjacency_matrix")


def save_ai_conversation_to_txt(agent_name, round_num, prompt, response):
    """No-op in the public release; negotiation transcripts are not saved."""
    return None


def ai_cross_verification(api_key, api_key_auditor, original_prompt, initial_proposal, image_file=None, model_brand=None, ui_feedback=True, iteration_records=None):
    """
    Implements the core Generator-Auditor Negotiation Protocol.
    This facilitates iterative refinement of the topological graph (GIR).
    """
    verification_msgs = []

    def add_msg(msg_type, msg):
        report_runtime_status(msg_type, msg, ui_feedback=ui_feedback)
        verification_msgs.append({"type": msg_type, "msg": msg})

    def extract_json_from_text(text):
        """Internal helper for preference-based JSON extraction."""
        if not text:
            return None
        try:
            t_clean = re.sub(r'^```(?:json)?\s*', '', text.strip(), flags=re.IGNORECASE)
            t_clean = re.sub(r'\s*```$', '', t_clean.strip())
            match = re.search(r'(\{[\s\S]*\})', t_clean)
            json_str = match.group(1) if match else t_clean
            return json.loads(json_str, strict=False)
        except Exception:
            lowered = text.lower()
            if "not correct" in lowered or '"is_correct": false' in lowered:
                return None
            if "correct" in lowered or "is_correct" in lowered:
                return {"is_correct": True, "evaluation": "Implicit approval detected."}
            return None

    def payload_from_obj(obj):
        if obj is None:
            return None
        if isinstance(obj, str):
            return extract_graph_payload(obj)
        try:
            return extract_graph_payload(json.dumps(obj, ensure_ascii=False))
        except Exception:
            return None

    def solution_text_from_obj(obj):
        if obj is None:
            return None
        if isinstance(obj, str):
            return obj
        try:
            return json.dumps(obj, ensure_ascii=False)
        except Exception:
            return None

    def has_material_solution_change(base_payload, candidate_payload):
        if not isinstance(base_payload, dict) or not isinstance(candidate_payload, dict):
            return False
        keys_to_compare = [
            "node_coordinates",
            "edges",
            "traffic_flows",
            "tls_settings",
            "vtype_params"
        ]
        for key in keys_to_compare:
            if base_payload.get(key) != candidate_payload.get(key):
                return True
        return False

    def record_scheme(scheme_label, agent, round_num, payload, raw_response, elapsed_sec, time_scope="step", is_final_total=False):
        if iteration_records is None:
            return
        iteration_records.append({
            "scheme_label": scheme_label,
            "payload": payload,
            "raw_response": raw_response,
            "metadata": {
                "scheme_label": scheme_label,
                "agent": agent,
                "round_num": round_num,
                "response_time_sec": elapsed_sec,
                "time_scope": time_scope,
                "is_final_total": is_final_total,
                "valid_payload": payload is not None
            }
        })

    brand = model_brand or get_runtime_setting("selected_model", "Gemini")
    generator_history = [
        {"role": "user", "parts": [original_prompt]},
        {"role": "model", "parts": [initial_proposal]}
    ]

    current_gen_solution = initial_proposal
    last_gen_rationale = "Initial synthesis proposal."
    last_auditor_solution = None
    log_files = []
    max_rounds = 3

    gen_payload = extract_graph_payload(current_gen_solution)
    gen_coords = gen_payload.get("node_coordinates") if gen_payload else None
    gen_matrix = gen_payload.get("adjacency_matrix") if gen_payload else None

    for round_num in range(1, max_rounds + 1):
        add_msg("write", f"Negotiation Cycle: {round_num}/{max_rounds}")

        gen_context = f"Generator's Previous Rationale: {last_gen_rationale}"
        audit_prompt = f"""
        You are a Traffic Engineering Auditor. Verify the road network GIR proposed by the Generator.
        ### Original Intent: {original_prompt}
        ### Generator's Proposal: {current_gen_solution}
        {gen_context}
        Audit the coordinates, sparse edge logic, lane consistency, and node-id validity.
        Describe the visual layout as seen in the image to verify your grounding.
        Return strict JSON: {{"is_correct": bool, "evaluation": "str", "corrected_solution": {{...}}}}
        The corrected_solution must use the schema: node_coordinates + edges (+ optional traffic_flows/tls_settings/vtype_params).
        Only set `is_correct` to false when your corrected_solution makes at least one concrete structural or parameter correction relative to the Generator's Proposal.
        If there is no material change, return `is_correct` as true.
        """
        try:
            auditor_started = time.perf_counter()
            auditor_text, _ = call_llm_engine(
                brand, api_key_auditor, audit_prompt, image_file=image_file, log_label=f"auditor_round_{round_num}"
            )
            auditor_elapsed = time.perf_counter() - auditor_started
            log_file = save_ai_conversation_to_txt("Auditor", round_num, audit_prompt, auditor_text)
            if log_file:
                log_files.append(log_file)

            audit_result = extract_json_from_text(auditor_text)
            if audit_result is None:
                add_msg("warning", "Auditor response corrupted. Defaulting to Generator consensus.")
                break

            if audit_result.get("is_correct", False):
                record_scheme(f"auditor_round_{round_num}", "auditor", round_num, gen_payload, auditor_text, auditor_elapsed)
                if is_valid_topology(gen_coords, gen_matrix):
                    add_msg("success", "Auditor Consensus Reached: Topological Integrity Verified.")
                    return gen_coords, gen_matrix, True, None, None, log_files, gen_payload
                add_msg("warning", "Auditor reported consensus, but the cached Generator topology is invalid. Continuing negotiation.")

            aud_correction = audit_result.get("corrected_solution")
            aud_payload = payload_from_obj(aud_correction)
            if not audit_result.get("is_correct", False):
                if not has_material_solution_change(gen_payload, aud_payload):
                    add_msg("warning", "Auditor marked the proposal incorrect but did not provide a materially different correction. Treating this as Auditor consensus on the Generator proposal.")
                    record_scheme(f"auditor_round_{round_num}", "auditor", round_num, gen_payload, auditor_text, auditor_elapsed)
                    if is_valid_topology(gen_coords, gen_matrix):
                        return gen_coords, gen_matrix, True, None, None, log_files, gen_payload
                    add_msg("warning", "The Generator proposal remained invalid after the Auditor's non-material critique. Continuing negotiation.")
                    continue
            last_auditor_solution = solution_text_from_obj(aud_correction)
            record_scheme(f"auditor_round_{round_num}", "auditor", round_num, aud_payload, auditor_text, auditor_elapsed)
            add_msg("info", f"Auditor Critique: {audit_result.get('evaluation', 'Structural flaws detected.')}")
        except Exception as e:
            add_msg("warning", f"Auditor Communication Failure: {e}")
            break

        refine_prompt = f"""
        The Auditor has identified errors in your proposal.
        ### Auditor Critique: {audit_result.get('evaluation')}
        ### Suggested Correction: {json.dumps(aud_correction, ensure_ascii=False)}
        Evaluate the critique. If you agree, return the corrected graph in `final_solution`.
        If you disagree, provide your technical rationale and the intended graph.
        Return strict JSON: {{"agree": bool, "reason": "str", "final_solution": {{...}}}}
        The final_solution must use the schema: node_coordinates + edges (+ optional traffic_flows/tls_settings/vtype_params).
        """
        try:
            generator_started = time.perf_counter()
            gen_refine_text, generator_history = call_llm_engine(
                brand, api_key, refine_prompt, history=generator_history, image_file=image_file,
                log_label=f"generator_round_{round_num}"
            )
            generator_elapsed = time.perf_counter() - generator_started
            log_file = save_ai_conversation_to_txt("Generator", round_num, refine_prompt, gen_refine_text)
            if log_file:
                log_files.append(log_file)

            gen_refine_res = extract_json_from_text(gen_refine_text)
            if gen_refine_res is None:
                raise Exception("Generator response syntax error.")

            final_solution_obj = gen_refine_res.get("final_solution")
            gen_returned_payload = payload_from_obj(final_solution_obj)
            record_scheme(f"generator_round_{round_num}", "generator", round_num, gen_returned_payload, gen_refine_text, generator_elapsed)
            last_gen_rationale = gen_refine_res.get("reason", "Persistent structural intent.")

            if gen_refine_res.get("agree", False):
                final_payload = payload_from_obj(final_solution_obj)
                if final_payload and is_valid_topology(
                    final_payload.get("node_coordinates"),
                    final_payload.get("adjacency_matrix")
                ):
                    add_msg("success", "Generator accepted Auditor's refinement.")
                    return (
                        final_payload.get("node_coordinates"),
                        final_payload.get("adjacency_matrix"),
                        True,
                        None,
                        None,
                        log_files,
                        final_payload
                    )

                if aud_payload and is_valid_topology(
                    aud_payload.get("node_coordinates"),
                    aud_payload.get("adjacency_matrix")
                ):
                    add_msg("success", "Generator agreed, and the Auditor correction is structurally valid. Using the Auditor topology.")
                    return (
                        aud_payload.get("node_coordinates"),
                        aud_payload.get("adjacency_matrix"),
                        True,
                        None,
                        None,
                        log_files,
                        aud_payload
                    )

                add_msg("warning", "Generator agreed with the refinement, but no valid topology was returned. Keeping the previous valid proposal.")
                continue

            add_msg("warning", f"Generator Dispute: {last_gen_rationale}")
            candidate_payload = payload_from_obj(final_solution_obj)
            if candidate_payload and is_valid_topology(
                candidate_payload.get("node_coordinates"),
                candidate_payload.get("adjacency_matrix")
            ):
                current_gen_solution = solution_text_from_obj(final_solution_obj)
                gen_payload = candidate_payload
                gen_coords = candidate_payload.get("node_coordinates")
                gen_matrix = candidate_payload.get("adjacency_matrix")
            else:
                add_msg("warning", "Generator dispute response did not include a valid final_solution. Retaining the previous Generator proposal.")

        except Exception as e:
            add_msg("warning", f"Generator Refinement Failure: {e}")
            break

    try:
        st.session_state.verification_messages = verification_msgs
    except Exception:
        pass
    return gen_coords, gen_matrix, False, current_gen_solution, last_auditor_solution, log_files, gen_payload
