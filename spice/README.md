# TopoGen v2

This directory contains the SPICE code tree supplied alongside the traffic code in this TopoGen release staging package. It is included as a separate component; its exact correspondence to the AAAI 2027 paper experiments remains under review. See the repository root README for release status.

The core idea is a domain-agnostic **GIR (Graph-based Intermediate Representation)**: multi-modal intent is first mapped to a structured graph, which is then compiled into domain-specific simulation artifacts via a modular skill library.

- **Input:** multi-modal intent (text + sketch/image)
- **Output:** domain-specific simulation files (`.cir`, `.net.xml`, …)
- **Intermediate representation:** GIR (Graph-based Intermediate Representation)
- **Core mechanism:** Generator–Auditor negotiation
- **Supported domains:** SPICE (circuit simulation), SUMO (traffic simulation); easily extensible to Truss, ANSYS, etc.

The usage instructions below were carried over with the source tree and should be checked against the final paper and release configuration before relying on them for reproduction.

---

## 1. Project Introduction (项目简介)

TopoGen addresses the problem of *topology hallucination* in LLM-generated simulation artifacts. A Generator LLM proposes a candidate GIR; an Auditor LLM cross-checks it against the design intent; the two negotiate until the representation is consistent. The verified GIR is then executed by a skill registry that binds parameters and runs domain skills in topological (dependency) order, producing a simulation-ready file.

Key capabilities:

- **Cross-domain generalization** from a single framework — switch domains purely via configuration.
- **Multi-modal input** — optional circuit diagram images are detected automatically and fed to vision-language models.
- **Zero-code simulation** — from natural language to a runnable simulation, no manual config writing.
- **Modular skill system** — add a new domain by registering a `DomainConfig` and a skill module.

---

## 2. Environment & Dependencies (环境依赖)

| Dependency | Version | Purpose |
|------------|---------|---------|
| Python | ≥ 3.9 | Runtime |
| openai | 2.30.0 | Unified LLM API client |
| pydantic | 2.12.5 | Configuration validation |
| httpx | 0.28.1 | HTTP client |
| tqdm | 4.67.3 | Progress display |
| numpy | ≥ 1.24.0 | Numerical computation |
| ngspice | ≥ 40 (system install) | SPICE simulation engine |
| SUMO | ≥ 1.24.0 (system install) | Traffic simulation engine (optional) |

> The full pinned list is in [`requirements.txt`](requirements.txt). Python packages are installed via `pip`; `ngspice` and `SUMO` must be installed system-wide (or their executable paths set in `.env`).

---

## 3. Installation (安装步骤)

All source code lives in the [`code/`](code) directory.

```bash
# 1. Clone / unzip this repository
# 2. Enter the code directory
cd code

# 3. (Recommended) create and activate a virtual environment
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate

# 4. Install Python dependencies
pip install -r ../requirements.txt

# 5. Configure your API keys
cp .env.example .env
#   then edit .env and fill in LLM_API_KEY (and optionally AUDITOR_API_KEY)
```

Verify the installation:

```bash
cd code
python test_imports.py
```

---

## 4. Usage (使用说明)

### 4.1 Configure environment (`.env`)

```env
LLM_PROVIDER=gemini
LLM_API_KEY=your_api_key_here
AUDITOR_API_KEY=                 # optional, falls back to LLM_API_KEY
TEMPERATURE=0.1
DEFAULT_DOMAIN=spice
NGSPICE_PATH=                    # e.g. D:\ngspice\Spice64\bin\ngspice.exe (Windows) or /usr/bin/ngspice (Linux/macOS)
```

### 4.2 Run the main SPICE evaluation

```bash
cd code
python run_cross_domain_eval.py --domain spice --output outputs
```

Provide an API key directly (overrides `.env`):

```bash
python run_cross_domain_eval.py --domain spice --api-key YOUR_KEY --output outputs
```

Disable the Generator–Auditor negotiation (faster, single-agent):

```bash
python run_cross_domain_eval.py --domain spice --no-audit
```

### 4.3 Run baselines

```bash
python run_cot_baseline_spice.py       # Chain-of-Thought baseline
python run_e2e_baseline_spice.py       # End-to-End baseline
python run_react_baseline_spice.py     # ReAct baseline
python run_all_baselines.py            # run all baselines together
```

### 4.4 Image-input (multi-modal) support

Test cases under `code/data/spice/<testN>/` may include a circuit diagram image
(`picture.jpg`, `circuit.jpg`, or `circuit_diagram.jpg`). When present, it is
automatically detected and sent to a vision-capable model:

```bash
python demo_image_input.py
```

### 4.5 Generate / organize the dataset

```bash
python generate_and_organize_data.py   # produces spice_dataset_final.json and data/spice/testN/
```

### 4.6 Extend to a new domain

1. Register a `DomainConfig` in `code/src/domain_config.py`.
2. Implement the skill module under `code/src/skill_library/<domain>/`.
3. Place test data in `code/data/<domain>/`.
4. Run `python run_cross_domain_eval.py --domain <domain>`.

### 4.7 Run tests

```bash
cd code
python test_imports.py        # imports + GIR + SPICE compilation smoke test
python test_config.py         # configuration management
python test_image_input.py    # image-input pipeline
python test_architecture.py   # architecture verification
```

---

## 5. Project Structure (项目结构说明)

```
TopoGen_v2/
├── README.md                 # This file
├── LICENSE                   # MIT License
├── .gitignore
├── requirements.txt          # Python dependencies
└── code/                     # All source code (working directory for all commands)
    ├── src/                  # Core framework package
    │   ├── __init__.py
    │   ├── config.py         # Centralized (.env-driven) configuration
    │   ├── domain_config.py  # Domain registry (DomainConfig / DomainRegistry)
    │   ├── ai_logic.py       # Reasoning layer: multimodal prompt, LLM call, negotiation
    │   └── skill_library/
    │       ├── compiler.py   # Skill registry + task decomposition + execution
    │       └── spice/
    │           ├── circuit_compilation.py     # SPICE circuit compilation skill
    │           ├── simulation_execution.py    # ngspice execution skill
    │           ├── enhanced_skill_library.py   # Enhanced SPICE skills (op-amp / VCVS)
    │           └── spice_prompts.py            # SPICE domain prompts
    ├── run_cross_domain_eval.py    # Main cross-domain evaluation entry point
    ├── generate_and_organize_data.py  # Dataset generation / organization
    ├── run_cot_baseline_spice.py    # CoT baseline
    ├── run_cot_baseline_spice_v2.py # CoT baseline (v2)
    ├── run_e2e_baseline_spice.py    # End-to-End baseline
    ├── run_react_baseline_spice.py  # ReAct baseline
    ├── run_all_baselines.py         # Run all baselines
    ├── batch_evaluate_spice.py      # Batch evaluation utility
    ├── spice_executor.py            # Standalone SPICE netlist executor
    ├── data_generator.py            # Dataset helper
    ├── organize_spice_dataset.py    # Dataset helper
    ├── reorganize_results.py        # Results helper
    ├── demo_image_input.py          # Multi-modal input demo
    ├── quick_visualize.py           # Quick visualization
    ├── draw_pictures.py             # Figure drawing
    ├── utimate_circuit_visualizer.py# Circuit visualizer
    ├── figures/                     # Figure scripts (e.g., spice_draw.py)
    ├── test_*.py                    # Test / smoke-test scripts
    ├── data/                        # Evaluation dataset (SPICE test cases + images)
    │   └── spice/
    │       ├── index.json
    │       └── testN/  (input.json + optional picture*.jpg / circuit*.jpg)
    ├── spice_dataset_final.json     # Raw SPICE dataset (used by generators)
    ├── spice_test_dataset.json      # Alternative test dataset
    ├── spice_source_cir_files/      # Reference SPICE source netlists (incl. a KiCad project)
    ├── temp_circuit.cir             # Example netlist used by spice_executor.py
    ├── .env.example                 # Configuration template (copy to .env)
    ├── ARCHITECTURE.md              # Architecture overview
    └── README_baselines.md          # Baseline documentation
```

> **Note:** All commands are run from inside `code/`. The `src/` package and the
> scripts that import it are kept at the same directory level so that
> `from src ...` imports resolve without modifying the code.

---

## 6. Evaluation Metrics

| Metric | Meaning |
|--------|---------|
| **FR** (Feasibility Rate) | Fraction of generated artifacts that compile and simulate successfully |
| **SA** (Semantic Accuracy) | Semantic similarity to the ground truth (0–1) |
| **Success Rate** | Fraction of cases with FR = 1 and SA > 0.8 |

Results are written to `code/outputs/<domain>/` (generated at runtime, not included in this release).

---

## 7. License & Citation

This project is released under the **MIT License** — see [`LICENSE`](LICENSE).

If you use this software, please cite the associated paper after its final bibliographic details are available:

```bibtex
@software{topogen_v2,
  title     = {TopoGen: Topological Reasoning Before Execution for Topology-Constrained Simulation Generation},
  author    = {TopoGen Authors},
  year      = {2026},
  note      = {Preprint}
}
```
