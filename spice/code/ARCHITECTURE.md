# TopoGen v2 Refactored Architecture

> **ICML 2026 Rebuttal - Cross-Domain Generalization**
> 
> Clean, modular architecture with clear separation of concerns

## 📁 New Directory Structure

```
TopoGen_v2/
│
├── 📂 data/                          # Input datasets
│   └── 📂 spice/                     # SPICE domain data
│       ├── 📄 index.json            # Dataset index
│       ├── 📂 test1/                # Individual test case
│       │   └── 📄 input.json        # Test case definition
│       ├── 📂 test2/
│       │   └── 📄 input.json
│       └── ...
│
├── 📂 outputs/                       # Evaluation results
│   └── 📂 spice/                     # SPICE domain outputs
│       ├── 📄 summary.json          # Overall metrics (FR, SA)
│       ├── 📂 test1/                # Results for test1
│       │   ├── 📄 GIR.json          # Generated GIR
│       │   ├── 📄 result.cir        # Compiled circuit
│       │   ├── 📄 result.log        # Simulation log
│       │   └── 📄 metrics.json      # Test metrics
│       ├── 📂 test2/
│       │   └── ...
│       └── ...
│
├── 📂 src/                           # Source code
│   ├── 📄 config.py                 # Configuration management
│   ├── 📄 domain_config.py          # Domain registry
│   ├── 📄 ai_logic.py               # Reasoning layer
│   ├── 📂 skill_library/
│   │   ├── 📄 compiler.py           # Dynamic skill registry
│   │   └── 📂 spice/
│   │       ├── 📄 enhanced_skill_library.py  # Enhanced SPICE skills
│   │       ├── 📄 circuit_compilation.py     # Basic compilation
│   │       └── 📄 simulation_execution.py    # Basic execution
│   └── ...
│
├── 🐍 generate_and_organize_data.py  # Generate & organize dataset
├── 🐍 run_cross_domain_eval.py       # Run evaluation
├── 🐍 test_architecture.py          # Architecture verification
├── 📄 .env.example                  # Configuration template
└── 📄 ARCHITECTURE.md               # This file
```

## 🏗️ Architecture Principles

### 1. **Clear Separation of Concerns**

| Module | Responsibility |
|--------|----------------|
| `config.py` | Centralized configuration management |
| `domain_config.py` | Domain-specific configurations (SUMO, SPICE) |
| `ai_logic.py` | LLM-based reasoning and GIR generation |
| `skill_library/` | Domain-specific execution skills |
| `data/` | Input datasets (organized by test cases) |
| `outputs/` | Evaluation results (structured by domain/test) |

### 2. **Structured Data Organization**

**Input Structure:**
```
data/spice/test1/input.json    # Test case definition
data/spice/test2/input.json
data/spice/index.json          # Dataset index
```

**Output Structure:**
```
outputs/spice/summary.json     # Overall metrics
outputs/spice/test1/
  ├── GIR.json                 # Generated representation
  ├── result.cir               # Compiled artifact
  ├── result.log               # Execution log
  └── metrics.json             # Test-specific metrics
```

### 3. **Modular Skill System**

**Enhanced SPICE Skill Library** (`enhanced_skill_library.py`):
- ✅ Complete circuit compilation from GIR
- ✅ Advanced component support (op-amps with VCVS)
- ✅ Auto-detection of ngspice installation
- ✅ Comprehensive error handling
- ✅ Detailed logging and debugging

**Key Features:**
- Supports resistors, capacitors, voltage sources, diodes, op-amps
- VCVS-based op-amp modeling for realistic simulation
- Multiple analysis types (.op, .tran, .ac)
- Robust error detection and reporting

## 🚀 Quick Start

### 1. Configure Environment
```bash
# Copy and edit configuration
copy .env.example .env
# Edit .env with your API keys and settings
```

### 2. Generate and Organize Dataset
```bash
# Generate 15 SPICE test cases and organize into folders
python generate_and_organize_data.py

# Output:
# ✓ Dataset saved: spice_dataset_final.json (15 cases)
# ✓ Organized in: data/spice/ (test1/ through test15/)
```

### 3. Run Evaluation
```bash
# Run complete evaluation
python run_cross_domain_eval.py --domain spice

# Output:
# ✓ Results saved: outputs/spice/
#   - summary.json (FR, SA metrics)
#   - test1/ through test15/ (individual results)
```

### 4. View Results
```bash
# Overall metrics
cat outputs/spice/summary.json

# Individual test results
cat outputs/spice/test1/metrics.json
cat outputs/spice/test1/GIR.json
```

## 📊 Evaluation Metrics

### Domain-Level Summary (`outputs/spice/summary.json`)
```json
{
  "total_cases": 15,
  "overall": {
    "feasibility_rate": 0.87,
    "avg_semantic_accuracy": 0.92,
    "avg_execution_time": 12.5
  },
  "by_difficulty": {
    "Easy": {
      "count": 5,
      "feasibility_rate": 1.0,
      "avg_semantic_accuracy": 0.95
    },
    "Medium": {...},
    "Hard": {...}
  }
}
```

### Test-Level Metrics (`outputs/spice/test1/metrics.json`)
```json
{
  "id": 1,
  "difficulty": "Easy",
  "feasible": true,
  "semantic_accuracy": 0.95,
  "execution_time": 8.3
}
```

## 🔧 Configuration Options

### Environment Variables (`.env`)
```env
# LLM Configuration
LLM_PROVIDER=gemini
LLM_API_KEY=your_key_here
AUDITOR_API_KEY=your_auditor_key
TEMPERATURE=0.1

# Domain Configuration
DEFAULT_DOMAIN=spice

# SPICE Configuration
NGSPICE_PATH=D:\ngspice\Spice64\bin\ngspice.exe

# Output Configuration
OUTPUT_DIR=./outputs
```

### Command-Line Options
```bash
python run_cross_domain_eval.py \
  --domain spice \              # Domain to evaluate
  --data-dir data/spice \      # Input data directory
  --output outputs \           # Output base directory
  --api-key YOUR_KEY \         # Override API key
  --no-audit \                 # Disable generator-auditor
  --config custom.env          # Custom config file
```

## 🧪 Testing

### Verify Architecture
```bash
# Run comprehensive architecture test
python test_architecture.py

# Tests:
# ✓ Module imports
# ✓ Configuration loading
# ✓ Domain registry
# ✓ GIR generation
# ✓ SPICE compilation
# ✓ Directory structure
```

### Run Individual Tests
```bash
# Test specific case
cd data/spice/test1
python -c "
from src.ai_logic import load_case_from_directory
case = load_case_from_directory('.')
print(f'Case {case[\"id\"]}: {case[\"difficulty\"]}')
"
```

## 🎯 Key Improvements

### 1. **Enhanced SPICE Skill Library**
- ✅ Complete EnhancedSpiceSkillLibrary integration
- ✅ Advanced op-amp modeling with VCVS
- ✅ Comprehensive component support
- ✅ Robust error handling

### 2. **Structured Data Organization**
- ✅ Each test case in separate folder
- ✅ Clear separation: input.json, GIR.json, result.cir
- ✅ Easy to navigate and debug

### 3. **Comprehensive Output Structure**
- ✅ Domain-level summary with FR and SA
- ✅ Test-level metrics and artifacts
- ✅ All results in standardized format

### 4. **Clean Architecture**
- ✅ Clear separation of concerns
- ✅ Modular skill system
- ✅ Easy to extend to new domains
- ✅ Configuration-driven

## 🔌 Extending to New Domains

### 1. Add Domain Configuration
```python
# src/domain_config.py
truss_config = DomainConfig(
    name="truss",
    system_prompts={
        "generator": "You are a Structural Engineering Expert...",
        "auditor": "You are a Structural Engineering Auditor..."
    },
    gir_schema={...},
    active_skills=[
        "src.skill_library.truss.structure_compilation"
    ]
)
DOMAIN_REGISTRY.register_domain(truss_config)
```

### 2. Create Skill Library
```python
# src/skill_library/truss/structure_compilation.py
class TrussSkillLibrary:
    def compile_from_gir(self, gir):
        # Implementation
        pass

def run(gir, output_file, **kwargs):
    lib = TrussSkillLibrary()
    lib.compile_from_gir(gir)
    return output_file
```

### 3. Generate Dataset
```python
# generate_truss_dataset.py
def generate_truss_dataset():
    # Generate test cases
    pass
```

## 📚 Documentation

- `ARCHITECTURE.md` - This file (architecture overview)
- `README.md` - User guide and quick start
- `src/config.py` - Configuration documentation
- `src/domain_config.py` - Domain configuration details

## 🔍 Troubleshooting

### Common Issues

**1. ngspice not found**
```
Error: ngspice not found
Solution: Install ngspice or set NGSPICE_PATH in .env
```

**2. API key not configured**
```
Error: LLM_API_KEY not configured
Solution: Set LLM_API_KEY in .env file
```

**3. Data directory not found**
```
Error: Data directory not found
Solution: Run python generate_and_organize_data.py first
```

### Debug Mode
```python
# Enable debug logging
# .env:
DEBUG=true

# Or in code:
config = get_config()
config.debug = True
```

## 🎉 Summary

The refactored TopoGen v2 architecture provides:

✅ **Clean Separation**: Clear boundaries between config, logic, skills, data, and outputs
✅ **Structured Organization**: Logical folder structure for inputs and outputs
✅ **Comprehensive Metrics**: FR and SA at both domain and test levels
✅ **Enhanced Skills**: Full-featured SPICE skill library with VCVS op-amps
✅ **Easy Extension**: Simple to add new domains and skills
✅ **Production Ready**: Robust error handling and configuration management

This architecture is ready for ICML 2026 rebuttal and can easily support additional domains beyond SPICE and SUMO.
