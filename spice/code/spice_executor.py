import os
import subprocess
import json
# import numpy as np
from typing import List, Dict, Any


class EnhancedSpiceSkillLibrary:
    def __init__(self, sim_name="Circuit_Simulation", ngspice_path=None):
        self.netlist = [f"* {sim_name}"]
        self.components = []
        self.analysis = ".op"  # 默认直流工作点分析
        self.ngspice_path = ngspice_path or r"D:\ngspice\Spice64\bin\ngspice.exe"

    # --- 基础元件技能 ---
    def add_resistor(self, name, node1, node2, value):
        """添加电阻"""
        self.components.append(f"{name} {node1} {node2} {value}")

    def add_voltage_source(self, name, node_pos, node_neg, value):
        """添加电压源"""
        self.components.append(f"V{name} {node_pos} {node_neg} {value}V")

    def add_capacitor(self, name, node1, node2, value):
        """添加电容"""
        self.components.append(f"C{name} {node1} {node2} {value}")

    def add_inductor(self, name, node1, node2, value):
        """添加电感"""
        self.components.append(f"L{name} {node1} {node2} {value}")

    def add_diode(self, name, node_anode, node_cathode, model="D"):
        """添加二极管"""
        self.components.append(f"D{name} {node_anode} {node_cathode} {model}")

    # --- 高级技能：运算放大器 ---
    def add_opamp(self, name, in_plus, in_minus, out, vcc, vee, model="uA741"):
        """
        添加运算放大器
        引脚: 1-in_plus, 2-in_minus, 3-out, 4-vcc, 5-vee
        模型: 假设uA741模型已定义
        """
        self.components.append(f"X{name} {in_plus} {in_minus} {vcc} {vee} {out} {model}")

    def add_current_source(self, name, node_pos, node_neg, value):
        """添加电流源"""
        self.components.append(f"I{name} {node_pos} {node_neg} {value}A")

    # --- 电路分析设置 ---
    def set_dc_analysis(self):
        """设置直流工作点分析"""
        self.analysis = ".op"

    def set_transient_analysis(self, tstop, tstep=None):
        """设置瞬态分析"""
        if tstep:
            self.analysis = f".tran {tstep} {tstop}"
        else:
            self.analysis = f".tran {tstop / 1000} {tstop}"

    def set_ac_analysis(self, freq_start, freq_stop, points_per_decade=10):
        """设置交流分析"""
        self.analysis = f".ac dec {points_per_decade} {freq_start} {freq_stop}"

    # --- 编译和执行 ---
    def compile_from_gir(self, gir_json):
        """从GIR编译电路"""
        tier1 = gir_json.get("explicit_entity_tensor", [])
        tier2 = gir_json.get("logical_dependency_tensor", {})

        for entity in tier1:
            comp_id = entity["id"]
            comp_type = entity["type"]
            val = entity.get("value", "")
            nodes = tier2.get(comp_id, [])

            if comp_type == "Resistor":
                if len(nodes) >= 2:
                    self.add_resistor(comp_id, nodes[0], nodes[1], val)
            elif comp_type == "Voltage":
                if len(nodes) >= 2:
                    self.add_voltage_source(comp_id, nodes[0], nodes[1], val)
            elif comp_type == "Capacitor":
                if len(nodes) >= 2:
                    self.add_capacitor(comp_id, nodes[0], nodes[1], val)
            elif comp_type == "Inductor":
                if len(nodes) >= 2:
                    self.add_inductor(comp_id, nodes[0], nodes[1], val)
            elif comp_type == "Diode":
                if len(nodes) >= 2:
                    self.add_diode(comp_id, nodes[0], nodes[1], val)
            elif comp_type == "OpAmp":
                if len(nodes) >= 5:
                    self.add_opamp(comp_id, nodes[0], nodes[1], nodes[2], nodes[3], nodes[4])
            elif comp_type == "Current":
                if len(nodes) >= 2:
                    self.add_current_source(comp_id, nodes[0], nodes[1], val)

    def execute(self, output_file="temp_circuit.cir"):
        """执行仿真"""
        # 添加运放模型定义（如果需要）
        if any("uA741" in comp for comp in self.components):
            opamp_model = """
* uA741 Operational Amplifier Model
.subckt uA741 1 2 3 4 5
* Pinout: 1: non-inv input, 2: inv input, 4: VCC, 5: VEE, 3: output
Eopamp 6 0 1 2 100k
Rout 6 3 75
Ccomp 6 0 30pF
Vlimit 3 0 0.89*V(4,5)
.ends
"""
            full_netlist = self.netlist + [opamp_model] + self.components + [self.analysis, ".end", ""]
        else:
            full_netlist = self.netlist + self.components + [self.analysis, ".end", ""]

        with open(output_file, "w") as f:
            f.write("\n".join(full_netlist))

        try:
            result = subprocess.run(
                [self.ngspice_path, '-b', output_file],
                capture_output=True, text=True, timeout=5
            )
            output = result.stdout + result.stderr
            if "fatal error" in output.lower() or "aborted" in output.lower() or "error" in output.lower():
                return False, output
            return True, output
        except Exception as e:
            return False, str(e)

# 测试沙盒是否连通
if __name__ == "__main__":
    # 模拟 TopoGen 生成了一个合法的 GIR
    mock_gir = {
        "explicit_entity_tensor": [
            {"id": "V1", "type": "Voltage", "value": "10"},
            {"id": "R1", "type": "Resistor", "value": "1k"},
            {"id": "R2", "type": "Resistor", "value": "1k"}
        ],
        "logical_dependency_tensor": {
            "V1": ["1", "0"],
            "R1": ["1", "2"],
            "R2": ["2", "0"]
        }
    }

    executor = EnhancedSpiceSkillLibrary()
    executor.compile_from_gir(mock_gir)
    is_feasible, log = executor.execute()
    print(f"执行是否成功 (Feasibility): {is_feasible}")
    if not is_feasible:
        print(f"错误日志: {log}")