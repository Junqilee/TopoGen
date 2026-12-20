# TopoGen AAAI Code Release

This repository contains the runnable code release for the AAAI submission of TopoGen, a neuro-symbolic framework for topology-constrained traffic simulation generation. TopoGen converts multimodal user intent into a graph intermediate representation, verifies the graph with a Generator-Auditor loop, and compiles the verified topology into executable SUMO artifacts through a skill library.

The package is intentionally minimal. It contains only the files needed to run the Streamlit demo and reproduce the traffic-generation experiments. Precomputed results, raw model responses, development logs, documentation drafts, and local development metadata are not included.

## Contents

- `main.py`: Streamlit application entry point.
- `src/ai_logic.py`: prompt construction, model calls, response parsing, graph normalization, and Generator-Auditor verification.
- `src/language.py`: English UI labels used by the demo.
- `src/skill_library/`: SUMO-oriented execution skills for topology synthesis, demand mapping, signal serialization, visual grounding, metadata ingestion, and simulation orchestration.
- `dataset/`: Traffic-TopoBench inputs and ground-truth artifacts used by the paper experiments.
- `scripts/backfill_ground_truth_json.py`: utility for deriving ground-truth JSON files from the dataset artifacts.
- `scripts/run_batch_experiments.py`: single-backbone traffic experiment runner.
- `scripts/run_multi_model_experiments.py`: multi-backbone portability experiment runner.
- `scripts/run_code_generation_ablation.py`: direct-code ablation runner.
- `scripts/code_generation_ablation_runtime.py`: runtime helper imported by the direct-code ablation.
- `scripts/evaluate_predictions.py`: evaluation script for topology and execution metrics.

## Environment

Install Python dependencies:

```bash
pip install -r requirements.txt
```

Install SUMO separately and set `SUMO_HOME` before running compilation or simulation:

```bash
set SUMO_HOME=C:\path\to\sumo
```

On Linux or macOS, use:

```bash
export SUMO_HOME=/path/to/sumo
```

The Streamlit demo and experiment scripts require an API key for the selected multimodal model provider. The demo asks for the key in the sidebar. The experiment scripts read `TOPOGEN_API_KEY` and, when needed, `TOPOGEN_AUDITOR_API_KEY`; otherwise they fall back to the placeholder `YOUR_API_KEY`.

## Run The Demo

From the repository root:

```bash
streamlit run main.py
```

The demo supports natural-language, visual, and combined inputs. It produces a structured topology, lets the user inspect or refine it, and then compiles SUMO network, route, signal, detector, and configuration files.

## Reproduce Traffic Experiments

Run a single-backbone batch experiment:

```bash
python scripts/run_batch_experiments.py
```

Run the multi-backbone portability experiment:

```bash
python scripts/run_multi_model_experiments.py
```

Run the direct-code ablation:

```bash
python scripts/run_code_generation_ablation.py
```

Evaluate an existing experiment directory:

```bash
python scripts/evaluate_predictions.py
```

The scripts are configured through constants near the top of each file. Generated outputs are written locally to `experiment_results/`; this directory is not shipped in the release package.

## Dataset Layout

Traffic-TopoBench is organized by graph size:

```text
dataset/
  nodes_10/
  nodes_20/
  nodes_30/
  nodes_40/
  nodes_50/
```

Each size tier contains modality-specific inputs:

- `Combined Modalities`
- `Digital Schematics`
- `Manual Sketches`
- `Natural Language`

The ground-truth artifacts include structured JSON, SUMO XML, and generation scripts where applicable.

### Inventory observed in this staged package

The current files contain five seeds for each of the 10-, 20-, 30-, 40-, and 50-node tiers for Natural Language (25 text files total) and Digital Schematics (25 images total). Combined Modalities contains 25 paired text/image cases. Manual Sketches contains 15 images, with five seeds each at 10, 20, and 30 nodes; no Manual Sketches files were present for the 40- or 50-node tiers. These counts describe files in this package and do not by themselves establish the paper's intended meaning of a “scenario.” Reconcile the paper's reported total of 120 scenarios with this inventory before publication.

## Evaluation metric notes

`scripts/evaluate_predictions.py` defaults to `REQUIRE_SUCCESS = True`. In that mode, unsuccessful runs are excluded from the Node F1, Edge F1, and exact-topology denominators. Missing prediction/metadata pairs and missing ground truth are also skipped. The generated `evaluation_summary.json` reports the total number of sample directories, included sample count (the F1 denominator), successful samples evaluated, skipped counts, and whether the success filter was enabled. Always report these counts alongside F1 and executability-related results.

The field historically named `accessibility` computes `1 / attempt_count` for a successful parsed result and zero otherwise. It is a retry-weighted parse/availability score; it does not measure native SUMO compilation or simulation success. New output also labels this value `retry_weighted_parse_score`; the old field remains as a compatibility alias for existing analysis scripts. Do not describe it as simulator executability.

The evaluator currently compares node coordinates by array index and then scores directed adjacency entries. It does not implement the minimum-cost one-to-one coordinate assignment described in the rebuttal. Therefore, confirm which evaluator version produced the paper's reported scores before using or comparing this script.

## Notes For Reviewers

This code package does not include raw model conversations or precomputed results. Running the scripts will regenerate outputs under `experiment_results/`. API keys are not stored in the repository, and any placeholder key string should be replaced through environment variables or local configuration before execution.
