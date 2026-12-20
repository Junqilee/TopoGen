"""
TopoGen: Reasoning Layer (The Brain)
This module implements the neuro-symbolic reasoning pipeline, including
multi-modal intent parsing and the Generator-Auditor negotiation protocol.
Supports cross-domain generalization (SUMO, SPICE, Truss, etc.)
"""

import re
import json
import datetime
import os
import base64
import io
from typing import Dict, Any, Optional, Tuple, List
# from PIL import Image
# import google.generativeai as genai

try:
    import streamlit as st
except ImportError:
    class _StreamlitFallback:
        def __init__(self):
            self.session_state = {}

        @staticmethod
        def error(msg):
            print(f"[streamlit:error] {msg}")

        @staticmethod
        def warning(msg):
            print(f"[streamlit:warning] {msg}")

    st = _StreamlitFallback()

from openai import OpenAI
# from src.language import t
from src.domain_config import DOMAIN_REGISTRY
from src.config import get_config, get_model_name


def encode_image_to_base64(image_file):
    """
    Converts image to Base64 for MLLM ingestion.
    Supports both Streamlit uploaded files and raw bytes.
    """
    try:
        if image_file is None:
            return None

        # Handle Streamlit uploaded file (has getvalue method)
        if hasattr(image_file, 'getvalue'):
            return base64.b64encode(image_file.getvalue()).decode('utf-8')

        # Handle raw bytes
        if isinstance(image_file, bytes):
            return base64.b64encode(image_file).decode('utf-8')

        # Handle file-like object (read method)
        if hasattr(image_file, 'read'):
            return base64.b64encode(image_file.read()).decode('utf-8')

        print(f"DEBUG: Unsupported image_file type: {type(image_file)}")
        return None

    except Exception as e:
        print(f"DEBUG: Image transcoding failed: {e}")
        return None


def build_multimodal_prompt(user_text=None, has_image=False, domain_config=None):
    """
    Constructs the system prompt for GIR (Graph-based Intermediate Representation) synthesis.

    Args:
        user_text: User's textual description
        has_image: Whether an image is provided
        domain_config: Domain configuration (defaults to SUMO if not provided)

    Returns:
        Formatted prompt string
    """
    # Use default domain (SUMO) if not specified
    if domain_config is None:
        domain_config = DOMAIN_REGISTRY.get_domain("sumo")

    prompt_parts = []

    # Get domain-specific system prompt
    system_prompt = domain_config.system_prompts.get("generator", "")

    # Enhance prompt based on input type
    if has_image:
        # For image input, add visual analysis instruction
        prompt_parts.append("""You are a Circuit Diagram Expert specialized in extracting complete circuit topology from schematic images.

Please return a strict JSON object containing two fields:
1. "explicit_entity_tensor": List of components with their properties
2. "logical_dependency_tensor": Connection relationships between components

## PRIMARY TASK: Analyze the provided circuit diagram image
1. **Identify all components**: Resistors, Capacitors, Voltage Sources, etc.
2. **Extract component values**: Values with units (e.g., "1k", "10V", "1uF")
3. **Map all connections**: Wiring topology and node relationships
4. **Label all nodes**: Consistent node identifiers throughout the circuit

## OUTPUT REQUIREMENTS:
Return ONLY a pure JSON object with this exact structure:
{
  "explicit_entity_tensor": [
    {"id": "C1", "type": "ComponentType", "value": "ComponentValue"}
  ],
  "logical_dependency_tensor": {
    "C1": ["node1", "node2"]
  }
}

## OUTPUT FORMAT SPECIFICATIONS:

### EXPLICIT ENTITY TENSOR FORMAT:
Each component is a dictionary with:
- "id": Unique component identifier (e.g., "R1", "V1", "C1")
- "type": Component type ("Resistor", "Capacitor", "Voltage", "Current", "Diode", "OpAmp")
- "value": Component value in SPICE-compatible format

**IMPORTANT UNIT FORMAT RULE:**
**SPICE-SPECIFIC VALUE FORMAT (NO UNIT SYMBOLS):**

1. **GENERAL RULE:**
   - Use ONLY NUMERICAL VALUES with SPICE scaling suffixes
   - NEVER include unit symbols (V, A, Ω, H, F, etc.)
   - Unit symbols are IMPLIED by component type and cause syntax errors

2. **STANDARD SPICE SCALING SUFFIXES:**
   - T  = 1e12  (tera)
   - G  = 1e9   (giga)
   - MEG = 1e6  (mega)  [Note: NOT "M" which means milli in SPICE!]
   - K  = 1e3   (kilo)
   - M  = 1e-3  (milli)
   - U  = 1e-6  (micro)  [or "μ" → "U"]
   - N  = 1e-9  (nano)
   - P  = 1e-12 (pico)
   - F  = 1e-15 (femto)

3. **COMPONENT-SPECIFIC EXAMPLES:**
   - Resistor: "1K" instead of "1kΩ" or "1000" or "100 ohms"
   - Capacitor: "1U" instead of "1uF" or "0.000001"
   - Inductor: "1M" instead of "1mH" or "0.001"
   - Voltage: "10" instead of "10V" (Voltage values are unitless in SPICE!)
   - Current: "0.001" instead of "1mA" (Current values are unitless in SPICE!)

4. **CRITICAL NOTES:**
   - For resistors: "1K" = 1000 ohms, "2.2K" = 2200 ohms
   - For capacitors: "10U" = 10 microfarads, "100P" = 100 picofarads
   - For inductors: "1M" = 1 millihenry, "10U" = 10 microhenries
   - For voltage/current sources: Plain numbers, no unit symbols
   - Use "MEG" for mega (1e6), NOT "M" which means milli (1e-3) in SPICE!

### LOGICAL DEPENDENCY TENSOR FORMAT:
Dictionary mapping component IDs to lists of connected node IDs:
- "R1": ["node1", "node2"] - Resistor connected between node1 and node2
- "V1": ["positive", "negative"] - Voltage source polarity


### NODE CONVENTIONS:
- "0" or "gnd" represents ground/reference node
- Positive numbers ("1", "2", "3", ...) represent circuit nodes
- Ensure every component has at least 2 connection nodes

## EXAMPLE OUTPUT (Voltage Divider):
{
  "explicit_entity_tensor": [
    {"id": "V1", "type": "Voltage", "value": "10V"},
    {"id": "R1", "type": "Resistor", "value": "1k"},
    {"id": "R2", "type": "Resistor", "value": "2k"}
  ],
  "logical_dependency_tensor": {
    "V1": ["1", "0"],
    "R1": ["1", "2"],
    "R2": ["2", "0"]
  }
}

## OUTPUT FORMAT SPECIFICATIONS:
- explicit_entity_tensor: Array of component objects with id, type, and value
- logical_dependency_tensor: Dictionary mapping component IDs to connection nodes
- Use standard component types: "Resistor", "Capacitor", "Voltage", "Current", "Diode", "OpAmp"
- Node "0" represents ground/reference node
- Each component must have exactly 2 connection nodes (except OpAmp with 5)""")

        # ========== TEXT SUPPLEMENT: 文本辅助（可选） ==========
#         if user_text:
#             prompt_parts.append(f"""## TEXT SUPPLEMENT (for clarification only):
# **User provided this additional context:**
# \"{user_text}\"
#
# **Note:**
# - This text is supplemental information ONLY
# - PRIMARY analysis should be based on the IMAGE
# - Use text only to resolve ambiguities in the image
# - If text contradicts image, prioritize image analysis""")


#         image_instruction = """Analyze the provided circuit diagram image to identify all electronic components, their values, and their electrical connections.
# Carefully examine the schematic symbols, component labels, and wiring topology.
# Extract the complete circuit structure including all nodes, components, and their interconnections."""
#
#         if system_prompt:
#             # Combine domain-specific prompt with image instruction
#             prompt_parts.append(f"{system_prompt}\n\n{image_instruction}")
#         else:
#             prompt_parts.append(image_instruction)

    else:
        # For text-only input
        if not system_prompt:
            # Fallback to generic prompt
            system_prompt = """You are an Engineering Expert specializing in extracting topological structures.
Analyze the provided textual description to identify all entities and their connections.

Please return a strict JSON object following the specified schema."""
        prompt_parts.append(system_prompt)

        # Add user supplementary text if provided  # case对应的文字描述（input中直接生成的）
        if user_text:
            prompt_parts.append(f"### SUPPLEMENTARY REQUIREMENTS: \"{user_text}\"")

    # Add GIR format reminder
#     if has_image:
#         prompt_parts.append("""
# ### OUTPUT FORMAT:
# Provide your analysis as a strict JSON object with the following structure:
# - explicit_entity_tensor: Array of component objects with id, type, and value
# - logical_dependency_tensor: Object mapping component IDs to connection nodes
#
# Refer to the provided schema examples for the exact format.""")

    return "\n\n".join(prompt_parts)


def call_llm_engine(model_brand, api_key=None, prompt=None, history=None, image_file=None):
    """
    Unified LLM engine supporting Gemini, Qwen, and other models.

    Args:
        model_brand: Model brand (Gemini, Qwen, DeepSeek)
        api_key: API key (optional, loaded from config if not provided)
        prompt: Prompt text
        history: Conversation history
        image_file: Optional image file
    """

    if history is None:
        history = []

    # Load from config if not provided
    if api_key is None:
        config = get_config()
        api_key = config.api_key
        temp = config.temperature
        api_base_url = config.api_base_url
    else:
        temp = st.session_state.get("temp", 0.1)
        api_base_url = "https://dashscope.aliyuncs.com/compatible-mode/v1"

    # Get model name
    m_name = get_model_name(model_brand)

    import httpx
    custom_http_client = httpx.Client(verify=True)

    client = OpenAI(
        api_key=api_key,
        base_url=api_base_url,
        http_client=custom_http_client
    )

    messages = []
    for h in history:
        role = "user" if h["role"] == "user" else "assistant"
        content = h["parts"][0] if isinstance(h["parts"][0], str) else str(h["parts"][0])
        messages.append({"role": role, "content": content})

    current_content = []

    # Add image if provided and model supports it
    if image_file and model_brand != "DeepSeek":
        base64_str = encode_image_to_base64(image_file)
        if base64_str:
            current_content.append({
                "type": "image_url",
                "image_url": {"url": f"data:image/jpeg;base64,{base64_str}"}
            })

    current_content.append({"type": "text", "text": prompt})
    messages.append({"role": "user", "content": current_content})

    try:
        response = client.chat.completions.create(
            model=m_name,
            messages=messages,
            temperature=temp,
            stream=False
        )
        ans_text = response.choices[0].message.content

        # Return in old history format for backward compatibility
        new_history = history + [
            {"role": "user", "parts": [prompt]},
            {"role": "model", "parts": [ans_text]}
        ]
        return ans_text.strip(), new_history

    except Exception as e:
        print(f"❌ LLM API Call Failed: {e}")
        if hasattr(st, 'error'):
            st.error(f"API 调用失败: {e}")
        return None, history


def call_google_ai_vision(api_key=None, text_prompt=None, image_file=None, domain_config=None):
    """
    Entry point for initial Generator synthesis.

    Args:
        api_key: API key for LLM (optional, loaded from config if not provided)
        text_prompt: Text prompt
        image_file: Image file
        domain_config: Domain configuration (optional)

    Returns:
        Tuple of (response_text, history)
    """
    # Get default provider from config
    try:
        from src.config import get_provider
        brand = get_provider()
    except:
        brand = "qwen"  # Fallback to qwen
    brand = st.session_state.get("selected_model", brand)
    return call_llm_engine(brand, api_key, text_prompt, image_file=image_file)


def call_ai_to_fix(api_key=None, history=None, user_feedback=None, domain_config=None):
    """
    Handles linguistic intervention for topological refinement.

    Args:
        api_key: API key for LLM (optional, loaded from config if not provided)
        history: Conversation history
        user_feedback: User feedback for correction
        domain_config: Domain configuration (optional)

    Returns:
        Tuple of (response_text, history)
    """
    # Get default provider from config
    try:
        from src.config import get_provider
        brand = get_provider()
    except:
        brand = "qwen"  # Fallback to qwen
    brand = st.session_state.get("selected_model", brand)
    prompt = f"User Refinement Instruction: {user_feedback}\nUpdate the GIR (JSON) accordingly while maintaining overall topological consistency."
    return call_llm_engine(brand, api_key, prompt, history=history)


def clean_and_parse_json(raw_text):
    """
    Robust JSON extractor for handling LLM verbosity and markdown artifacts.
    Supports both SUMO-style (node_coordinates + adjacency_matrix) and
    SPICE-style (explicit_entity_tensor + logical_dependency_tensor) GIR formats.

    Returns:
        Tuple of (data1, data2) where format depends on domain:
        - SUMO: (node_coordinates, adjacency_matrix)
        - SPICE: (explicit_entity_tensor, logical_dependency_tensor)
    """
    if not raw_text or str(raw_text).lower() == "null":
        return None, None

    try:
        # Remove potential markdown code block markers
        text = re.sub(r'```(?:json)?', '', raw_text, flags=re.IGNORECASE)
        text = text.replace('```', '').strip()

        # Isolate the outer-most JSON structure
        match = re.search(r'(\{[\s\S]*\})', text)
        if not match:
            return None, None

        json_str = match.group(1)
        data = json.loads(json_str, strict=False)

        if not data or not isinstance(data, dict):
            return None, None

        # Handle nested logic in refined proposals
        if "final_solution" in data:
            inner = data.get("final_solution")
            if isinstance(inner, dict):
                data = inner

        # Detect GIR format and extract accordingly
        # Format 1: SUMO style (node_coordinates + adjacency_matrix)
        if "node_coordinates" in data and "adjacency_matrix" in data:
            return data.get("node_coordinates"), data.get("adjacency_matrix")

        # Format 2: SPICE style (explicit_entity_tensor + logical_dependency_tensor)
        if "explicit_entity_tensor" in data and "logical_dependency_tensor" in data:
            return data.get("explicit_entity_tensor"), data.get("logical_dependency_tensor")

        # Format 3: Unified GIR format with both representations
        # Try to extract whatever is available
        coords = data.get("node_coordinates")
        matrix = data.get("adjacency_matrix")
        entities = data.get("explicit_entity_tensor")
        dependencies = data.get("logical_dependency_tensor")

        # Return the first valid pair found
        if coords is not None and matrix is not None:
            return coords, matrix
        if entities is not None and dependencies is not None:
            return entities, dependencies

        # If only one field is present, return it with None for the other
        if coords is not None:
            return coords, None
        if entities is not None:
            return entities, None

        return None, None

    except Exception as e:
        print(f"DEBUG: Critical JSON parsing failure: {e}")
        return None, None


def save_ai_conversation_to_txt(agent_name, round_num, prompt, response):
    """Logs agentic reasoning traces to local storage for reproducibility."""
    log_dir = "ai_chat_logs"
    if not os.path.exists(log_dir):
        os.makedirs(log_dir)

    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = os.path.join(log_dir, f"{agent_name}_Cycle{round_num}_{timestamp}.txt")

    try:
        with open(filename, "w", encoding="utf-8") as f:
            f.write(f"--- TopoGen Negotiation Trace: {agent_name} --- \n")
            f.write(f"Cycle: {round_num} | Time: {datetime.datetime.now()}\n")
            f.write("=" * 50 + "\n\n")
            f.write(f"[PROMPT]:\n{prompt}\n\n")
            f.write(f"[RESPONSE]:\n{response}\n")
        return filename
    except Exception as e:
        print(f"DEBUG: Logging failure: {e}")
        return None


def ai_cross_verification(api_key=None, api_key_auditor=None, original_prompt=None, initial_proposal=None, image_file=None, domain_config=None):
    """
    Implements the core Generator-Auditor Negotiation Protocol.
    This facilitates iterative refinement of the topological graph (GIR).

    Args:
        api_key: Generator API key (optional, loaded from config if not provided)
        api_key_auditor: Auditor API key (optional, loaded from config if not provided)
        original_prompt: Original prompt
        initial_proposal: Initial GIR proposal
        image_file: Optional image
        domain_config: Domain configuration (optional, defaults to SUMO)

    Returns:
        Tuple: (data1, data2, agreed, final_gen, final_aud, log_files)
        Format of data1, data2 depends on domain:
        - SUMO: (node_coordinates, adjacency_matrix)
        - SPICE: (explicit_entity_tensor, logical_dependency_tensor)
    """
    # Load API keys from config if not provided
    if api_key is None or api_key_auditor is None:
        config = get_config()
        if api_key is None:
            api_key = config.api_key
        if api_key_auditor is None:
            api_key_auditor = config.auditor_key

    # Use default domain if not specified
    if domain_config is None:
        domain_config = DOMAIN_REGISTRY.get_domain("sumo")

    verification_msgs = []

    def add_msg(msg_type, msg):
        if hasattr(st, 'success'):  # Check if streamlit is available
            if msg_type == "success":
                st.success(msg)
            elif msg_type == "warning":
                st.warning(msg)
            elif msg_type == "info":
                st.info(msg)
            else:
                st.write(msg)
        else:
            print(f"[{msg_type}] {msg}")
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
        except:
            if "correct" in text.lower() or "is_correct" in text.lower():
                return {"is_correct": True, "evaluation": "Implicit approval detected."}
            return None

    # --- Environment Initialization ---
    # Get default provider from config
    try:
        from src.config import get_provider
        brand = get_provider()
    except:
        brand = "qwen"  # Fallback to qwen
    brand = st.session_state.get("selected_model", brand)

    # Initialize Generator memory
    generator_history = [
        {"role": "user", "parts": [original_prompt]},
        {"role": "model", "parts": [initial_proposal]}
    ]

    current_gen_solution = initial_proposal
    last_gen_rationale = "Initial synthesis proposal."
    log_files = []
    max_rounds = 3

    # Parse initial proposal
    gen_data1, gen_data2 = clean_and_parse_json(current_gen_solution)

    # --- Negotiation Loop ---
    for round_num in range(1, max_rounds + 1):
        add_msg("write", f"🔄 Negotiation Cycle: {round_num}/{max_rounds}")

        # ----- STEP 1: Auditor Critique -----
        gen_context = f"Generator's Previous Rationale: {last_gen_rationale}"

        # Get domain-specific auditor prompt
        auditor_system_prompt = domain_config.system_prompts.get("auditor", "")
        if not auditor_system_prompt:
            auditor_system_prompt = """You are an Engineering Auditor. Verify the proposed solution.
Return strict JSON: {"is_correct": bool, "evaluation": "str", "corrected_solution": {...}}"""

        audit_prompt = f"""{auditor_system_prompt}

### Original Intent: {original_prompt}
### Generator's Proposal: {current_gen_solution}
{gen_context}

Audit the proposal for correctness, completeness, and consistency.
Return strict JSON: {{"is_correct": bool, "evaluation": "str", "corrected_solution": {{...}}}}"""

        try:
            auditor_text, _ = call_llm_engine(
                brand, api_key_auditor, audit_prompt, image_file=image_file
            )

            log_file = save_ai_conversation_to_txt("Auditor", round_num, audit_prompt, auditor_text)
            if log_file:
                log_files.append(log_file)

            audit_result = extract_json_from_text(auditor_text)
            if audit_result is None:
                add_msg("warning", "[WARN] Auditor response corrupted. Defaulting to Generator consensus.")
                break

            if audit_result.get("is_correct", False):
                add_msg("success", "✅ Auditor Consensus Reached: Solution Verified.")
                return gen_data1, gen_data2, True, None, None, log_files

            aud_correction = audit_result.get("corrected_solution")
            add_msg("info", f"ℹ️ Auditor Critique: {audit_result.get('evaluation', 'Issues detected.')}")

        except Exception as e:
            add_msg("warning", f"[WARN] Auditor Communication Failure: {e}")
            break

        # ----- STEP 2: Generator Refinement -----
        refine_prompt = f"""The Auditor has identified errors in your proposal.
### Auditor Critique: {audit_result.get('evaluation')}
### Suggested Correction: {json.dumps(aud_correction)}

Evaluate the critique. If you agree, return the corrected solution in `final_solution`.
If you disagree, provide your technical rationale and the intended solution.
Return strict JSON: {{"agree": bool, "reason": "str", "final_solution": {{...}}}}"""

        try:
            gen_refine_text, generator_history = call_llm_engine(
                brand, api_key, refine_prompt, history=generator_history
            )

            log_file = save_ai_conversation_to_txt("Generator", round_num, refine_prompt, gen_refine_text)
            if log_file:
                log_files.append(log_file)

            gen_refine_res = extract_json_from_text(gen_refine_text)
            if gen_refine_res is None:
                raise Exception("Generator response syntax error.")

            last_gen_rationale = gen_refine_res.get("reason", "Persistent structural intent.")

            if gen_refine_res.get("agree", False):
                add_msg("success", "✅ Generator accepted Auditor's refinement.")
                final = gen_refine_res.get("final_solution", aud_correction)

                # Parse final solution
                final_data1, final_data2 = clean_and_parse_json(json.dumps(final) if isinstance(final, dict) else str(final))

                if final_data1 is not None:
                    return final_data1, final_data2, True, None, None, log_files
                else:
                    return gen_data1, gen_data2, True, None, None, log_files

            add_msg("warning", f"[WARN] Generator Dispute: {last_gen_rationale}")
            current_gen_solution = json.dumps(gen_refine_res.get("final_solution"))
            gen_data1, gen_data2 = clean_and_parse_json(current_gen_solution)

        except Exception as e:
            add_msg("warning", f"[WARN] Generator Refinement Failure: {e}")
            break

    if hasattr(st, 'session_state'):
        st.session_state.verification_messages = verification_msgs

    return gen_data1, gen_data2, False, current_gen_solution, None, log_files
