"""
SPICE Prompt Templates for Baseline Methods
Contains complete SPICE skills for CoT, E2E, and ReAct baselines
"""

# Complete SPICE skill reference for baseline prompts
SPICE_SKILLS_REFERENCE = """
# SPICE Component Reference:

## 1. Resistors
Format: R<name> <node1> <node2> <value>
Example: R1 1 2 1k
- Units: ohms (e.g., 1k, 2.2k, 1Meg)
- Nodes: Two connection nodes

## 2. Capacitors
Format: C<name> <node1> <node2> <value>
Example: C1 2 0 10u
- Units: farads (e.g., 10u, 100n, 1p)
- Nodes: Two connection nodes

## 3. Voltage Sources
Format: V<name> <node+> <node-> DC <value>
Example: V1 1 0 DC 10V
- DC value in volts (e.g., 5V, 12V, 3.3V)
- Positive and negative connection nodes

## 4. Diodes
Format: D<name> <anode> <cathode> <model>
Example: D1 2 3 D
- Requires .model definition: .model D D(Is=1e-14)
- Anode (positive) and cathode (negative) nodes

## 5. Operational Amplifiers (Op-Amps)
Modeled using VCVS (Voltage-Controlled Voltage Source):
Format: E<name> <out+> <out-> <in+> <in-> <gain>
Example: Eopamp1 4 0 2 3 1e6
- Very high gain (1e6 typical)
- Input nodes (in+, in-), output node
- Can be used with voltage supplies

## 6. SPICE Analysis Types
- .op  : DC operating point analysis (default)
- .tran <tstep> <tstop> : Transient analysis over time
- .ac <type> <points> <fstart> <fstop> : AC frequency analysis

## 7. Netlist Structure
```
* Circuit title
.model D D(Is=1e-14)  [if using diodes]
<component definitions>
.analysis
.end
```

## 8. Component Value Units
- Resistance: ohms (k=1e3, Meg=1e6)
- Capacitance: farads (u=1e-6, n=1e-9, p=1e-12)
- Voltage: volts (V)
- Time: seconds (s)
- Frequency: hertz (Hz)
"""


def get_spice_skills_section():
    """Get the complete SPICE skills section for prompts"""
    return """
### Available Skill Library API:
You have access to a pre-verified Python class `SpiceSkillLibrary`. You must instantiate it and call its methods sequentially to build the circuit.

```python
class EnhancedSpiceSkillLibrary:
    def __init__(self, sim_name="Circuit_Simulation"):
        \"\"\"Initializes the simulation environment.\"\"\"
        pass

    def add_voltage_source(self, name: str, node_pos: str, node_neg: str, value: str):
        \"\"\"
        Adds a DC voltage source.
        Example: agent.add_voltage_source("V1", "1", "0", "12") # 12V between node 1 and 0
        \"\"\"
        pass

    def add_resistor(self, name: str, node1: str, node2: str, value: str):
        \"\"\"
        Adds a resistor.
        Example: agent.add_resistor("R1", "1", "2", "1k") # 1k ohm between node 1 and 2
        \"\"\"
        pass

    def add_capacitor(self, name: str, node1: str, node2: str, value: str):
        \"\"\"
        Adds a capacitor.
        Example: agent.add_capacitor("C1", "2", "0", "10u") # 10uF between node 2 and 0
        \"\"\"
        pass
        
    def add_diode(self, name: str, node_pos: str, node_neg: str, model: str = "D"):
        \"\"\"
        Adds a diode from anode (pos) to cathode (neg).
        Example: agent.add_diode("D1", "2", "3")
        \"\"\"
        pass

    def add_opamp(self, name: str, out_pos: str, out_neg: str, in_pos: str, in_neg: str, gain: str = "1e6"):
        \"\"\"
        Adds an Operational Amplifier using a Voltage-Controlled Voltage Source (VCVS).
        Example: agent.add_opamp("E1", "3", "0", "2", "0", "1e6")
        \"\"\"
        pass

    def execute(self, output_file="result.cir"):
        \"\"\"Compiles the API calls into a netlist and runs the simulation.\"\"\"
        pass
"""


def get_spice_examples_section():
    """Get SPICE examples for prompts"""
    return """
## Example: Voltage Divider Circuit

### User Input:
"Create a simple voltage divider. A 10V DC source V_in is connected between node 1 and ground. 
A 2k resistor R1 connects node 1 to node 2. A 3k resistor R2 connects node 2 to ground."

### Response:
<thinking>
**Step 1: Identify components and topology.**
- Source V_in: 10V. Connects positive to node "1", negative to ground (node "0").
- Resistor R1: 2k ohm. Connects node "1" to node "2".
- Resistor R2: 3k ohm. Connects node "2" to ground (node "0").

**Step 2: Map to Skill Library API.**
- agent.add_voltage_source("V_in", "1", "0", "10")
- agent.add_resistor("R1", "1", "2", "2k")
- agent.add_resistor("R2", "2", "0", "3k")
</thinking>
```python
from spice_executor import EnhancedSpiceSkillLibrary

# Initialize agent
agent = EnhancedSpiceSkillLibrary(sim_name="Voltage_Divider")

# Add components
agent.add_voltage_source("V_in", "1", "0", "10")
agent.add_resistor("R1", "1", "2", "2k")
agent.add_resistor("R2", "2", "0", "3k")

# Execute simulation
agent.execute("result.cir")
```
"""
