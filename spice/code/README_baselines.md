# Baseline Evaluation Scripts for SPICE Domain

This directory contains three baseline evaluation scripts for the SPICE domain:
- **CoT (Chain of Thought)**: Step-by-step reasoning approach
- **E2E (End-to-End)**: Direct generation approach
- **ReAct**: Internal reasoning-acting approach

## Quick Start

### 1. Configure Environment

Ensure your `.env` file is set up:
```bash
copy .env.example .env
```

Edit `.env`:
```env
LLM_PROVIDER=qwen
LLM_API_KEY=your_api_key_here
# Optional: AUDITOR_API_KEY=your_auditor_key_here
```

### 2. Run Baselines

**CoT Baseline:**
```bash
python run_cot_baseline_spice.py
```

**E2E Baseline:**
```bash
python run_e2e_baseline_spice.py
```

**ReAct Baseline:**
```bash
python run_react_baseline_spice.py
```

### 3. View Results

Results are saved in:
```
outputs/spice/
├── CoT/
│   ├── summary.json
│   ├── test1/
│   │   ├── text/
│   │   │   ├── result.cir
│   │   │   ├── result.log
│   │   │   └── trace.json
│   │   └── image/
│   │       ├── result.cir
│   │       ├── result.log
│   │       └── trace.json
│   └── ...
├── E2E/
│   └── ... (same structure)
└── ReAct/
    └── ... (same structure)
```

## Output Files

Each test case generates:
- `result.cir` - Generated SPICE netlist
- `result.log` - SPICE simulation log
- `trace.json` - Complete trace with prompts, responses, and metrics
- `summary.json` - Aggregated metrics across all test cases

## Architecture

### CoT (Chain of Thought)

**Key Features:**
- Explicit step-by-step reasoning
- Prompt emphasizes analytical thinking
- Good for complex circuits requiring reasoning

**Prompt Structure:**
```
Think step by step to analyze the circuit requirements and then write a complete Python script...
```

**Use Case:** Complex circuits with multiple components requiring careful analysis

### E2E (End-to-End)

**Key Features:**
- Direct generation without explicit reasoning steps
- Faster and more direct
- Good for simple to medium complexity circuits

**Prompt Structure:**
```
Directly write a complete Python script that generates a SPICE netlist...
```

**Use Case:** Simple circuits where direct pattern matching works well

### ReAct

**Key Features:**
- Internal reasoning-acting process
- Alternates between observation and reasoning
- Balances explicit reasoning with direct generation

**Prompt Structure:**
```
Use an internal ReAct-style process to analyze the circuit requirements...
Internally alternate between Observation and Reasoning as needed...
```

**Use Case:** Circuits requiring both analysis and direct component identification

## Comparison Metrics

All three methods report:
- **Feasibility Rate**: Percentage of circuits that compile and simulate successfully
- **Semantic Accuracy**: Accuracy compared to ground truth (0-1.0)
- **Execution Time**: Average time per test case
- **Success Rate**: Combination of feasibility and accuracy

## Implementation Details

### Core Components

1. **LocalImageAdapter**: Adapts local image files for LLM consumption
2. **BaselineRunResult**: Data class storing evaluation results
3. **Prompt Builders**: Domain-specific prompt construction for each method
4. **Evaluators**: Main evaluation classes handling batch processing

### Prompt Differences

**CoT:**
```python
def build_cot_spice_prompt(user_text, has_image):
    intro = "Think step by step to analyze the circuit requirements..."
    # Includes step-by-step reasoning instructions
```

**E2E:**
```python
def build_e2e_spice_prompt(user_text, has_image):
    intro = "Directly write a complete Python script..."
    # Direct generation without reasoning steps
```

**ReAct:**
```python
def build_react_spice_prompt(user_text, has_image):
    intro = "Use an internal ReAct-style process..."
    # Internal reasoning with external direct output
```

### Evaluation Flow

1. **Load Test Case**: Read input.json and optional image
2. **Build Prompt**: Create method-specific prompt
3. **Call LLM**: Generate Python script using call_llm_engine
4. **Extract Code**: Parse Python code from response
5. **Execute Script**: Run generated script to create circuit.cir
6. **Simulate**: Run ngspice simulation
7. **Calculate Metrics**: Compute feasibility and semantic accuracy
8. **Save Results**: Store all artifacts in structured directories

## Testing

Run comprehensive tests:
```bash
python test_baselines.py
```

This tests:
- Module imports
- Prompt building
- Evaluator initialization
- Directory structure
- Code extraction
- Single case evaluation

## Expected Performance

Based on preliminary testing:

| Method | Text Input | Image Input | Strengths |
|--------|-----------|-------------|-----------|
| CoT    | Good      | Good        | Complex reasoning, interpretability |
| E2E    | Very Good | Good        | Speed, simple circuits |
| ReAct  | Good      | Very Good   | Balance, image understanding |

**Note**: Actual performance depends on:
- LLM model used (Gemini, Qwen, etc.)
- Image quality (for image inputs)
- Circuit complexity
- Prompt engineering

## Troubleshooting

### Import Errors
```bash
# Ensure you're in the correct directory
cd E:\00 我的科研\09 2026ICML_TopoGen\TopoGen_v2

# Check Python path
python -c "import sys; print(sys.path)"
```

### API Key Issues
```bash
# Test API key
python -c "from src.config import get_config; print(get_config().api_key[:8] + '...')"

# Test LLM connection
python test_ai_logic_fix.py
```

### Image Loading Issues
```bash
# Check images exist
ls data/spice/test*/picture.jpg

# Test image loading
python test_image_input.py
```

### SPICE Simulation Issues
```bash
# Check ngspice
which ngspice
# or
D:\ngspice\Spice64\bin\ngspice.exe -v

# Update .env
NGSPICE_PATH=D:\\ngspice\\Spice64\\bin\\ngspice.exe
```

## Integration with TopoGen

These baselines complement the main TopoGen framework:

**TopoGen v2** (run_cross_domain_eval.py):
- Generator-Auditor negotiation
- Domain-agnostic architecture
- Advanced error handling
- Cross-domain generalization

**Baselines** (run_*_baseline_spice.py):
- Simple, reproducible methods
- Controlled comparison
- Different reasoning strategies
- Standardized metrics

## Citation

If you use these baselines in your research:

```bibtex
@software{topogen_baselines,
  title={TopoGen v2 Baselines: CoT, E2E, and ReAct for SPICE Domain},
  author={TopoGen Team},
  year={2026},
  url={https://github.com/your-repo/topogen-v2}
}
```

## Contributing

To add new baselines:

1. Create new script: `run_newmethod_baseline_spice.py`
2. Implement:
   - `build_newmethod_spice_prompt()`
   - `NewMethodEvaluator` class
   - `evaluate_single_case()` and `run_evaluation()` methods
3. Follow the same directory structure
4. Add tests to `test_baselines.py`

## License

MIT License - see LICENSE file for details.

---

**Version**: 1.0.0
**Last Updated**: March 28, 2026
**Maintainer**: TopoGen Development Team
