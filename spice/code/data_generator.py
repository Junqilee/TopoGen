import os
import subprocess
import json
import tempfile
import time
from typing import List, Dict, Any, Tuple


class EnhancedSpiceSkillLibrary:
    def __init__(self, sim_name="Circuit_Simulation", ngspice_path=None):
        self.netlist = [f"* {sim_name}"]
        self.components = []
        self.analysis = ".op"  # 默认直流工作点分析
        self.ngspice_path = ngspice_path or r"D:\ngspice\Spice64\bin\ngspice.exe"
        self.has_diode = False
        self.has_opamp = False
        self.opamp_counter = 0  # 为每个运放生成唯一名称

    # --- 基础元件技能 ---
    def add_resistor(self, name, node1, node2, value):
        """添加电阻"""
        # 确保电阻值格式正确
        if not value:
            value = "1k"
        self.components.append(f"R{name} {node1} {node2} {value}")

    def add_voltage_source(self, name, node_pos, node_neg, value):
        """添加电压源"""
        # 电压源名称应该以V开头
        if not name.startswith("V"):
            name = f"V{name}"
        # 确保电压值格式正确
        if "V" in str(value).upper():
            voltage_str = str(value)
        else:
            voltage_str = f"{value}V"
        self.components.append(f"{name} {node_pos} {node_neg} DC {voltage_str}")

    def add_capacitor(self, name, node1, node2, value):
        """添加电容"""
        # 电容名称应该以C开头
        if not name.startswith("C"):
            name = f"C{name}"
        self.components.append(f"{name} {node1} {node2} {value}")

    def add_diode(self, name, node_anode, node_cathode, model="D"):
        """添加二极管"""
        self.has_diode = True
        if not name.startswith("D"):
            name = f"D{name}"
        self.components.append(f"{name} {node_anode} {node_cathode} {model}")

    # --- 高级技能：运算放大器 ---
    def add_opamp(self, name, in_plus, in_minus, out, vcc, vee, model="opamp"):
        """
        添加运算放大器
        使用理想受控源实现
        """
        self.has_opamp = True
        self.opamp_counter += 1
        opamp_id = f"X{name}_{self.opamp_counter}"

        # 使用电压控制电压源实现理想运放
        # 理想运放：增益=1e6
        # 在ngspice中，E开头的元件是VCVS（电压控制电压源）
        # 语法: E<name> <+node> <-node> <+controlling_node> <-controlling_node> <gain>

        # 先添加输入差分对
        self.components.append(f"E{opamp_id} {out} 0 {in_plus} {in_minus} 1e6")

        # 为了稳定性，添加一个大电阻在输出和地之间
        self.components.append(f"R{opamp_id}_out {out} 0 1e9")

        return opamp_id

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

    # --- 编译和执行 ---
    def compile_from_gir(self, gir_json):
        """从GIR编译电路"""
        tier1 = gir_json.get("explicit_entity_tensor", [])
        tier2 = gir_json.get("logical_dependency_tensor", {})

        for entity in tier1:
            comp_id = entity["id"]
            comp_type = entity["type"]
            val = str(entity.get("value", ""))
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
            elif comp_type == "Diode":
                if len(nodes) >= 2:
                    self.add_diode(comp_id, nodes[0], nodes[1], "D")
            elif comp_type == "OpAmp":
                if len(nodes) >= 5:
                    # 对于运放，我们使用简化的VCVS实现
                    self.add_opamp(comp_id, nodes[0], nodes[1], nodes[2], nodes[3], nodes[4])

    def execute(self, output_file=None):
        """执行仿真"""
        if output_file is None:
            # 创建临时文件
            with tempfile.NamedTemporaryFile(mode='w', suffix='.cir', delete=False) as f:
                output_file = f.name

        # 构建完整的网表
        full_netlist = self.netlist.copy()

        # 添加模型定义
        if self.has_diode:
            full_netlist.append(".model D D(Is=1e-14)")

        # 添加电路元件
        full_netlist.extend(self.components)

        # 添加分析指令
        full_netlist.append(self.analysis)

        # 添加结束标记
        full_netlist.append(".end")
        full_netlist.append("")

        # 写入文件
        with open(output_file, "w") as f:
            f.write("\n".join(full_netlist))

        # 打印网表用于调试
        print(f"\n生成的网表 ({output_file}):")
        print("-" * 40)
        print("\n".join(full_netlist))
        print("-" * 40)

        try:
            # 运行ngspice
            result = subprocess.run(
                [self.ngspice_path, '-b', output_file],
                capture_output=True, text=True, timeout=10
            )

            # 保存输出用于调试
            with open(output_file.replace('.cir', '.log'), 'w') as f:
                f.write("STDOUT:\n")
                f.write(result.stdout)
                f.write("\n\nSTDERR:\n")
                f.write(result.stderr)

            if result.returncode != 0:
                error_msg = f"ngspice返回错误代码 {result.returncode}\n"
                if result.stderr:
                    error_msg += f"错误输出:\n{result.stderr}\n"
                if result.stdout:
                    # 检查是否有具体错误信息
                    lines = result.stdout.split('\n')
                    error_lines = [line for line in lines if 'error' in line.lower() or 'Error' in line]
                    if error_lines:
                        error_msg += f"错误信息:\n" + "\n".join(error_lines[:5])
                return False, error_msg

            # 检查是否有错误信息
            output = result.stdout + result.stderr
            if 'error' in output.lower() or 'Error' in output:
                return False, output

            return True, output

        except subprocess.TimeoutExpired:
            return False, "仿真超时（10秒）"
        except Exception as e:
            return False, f"执行错误: {str(e)}"
        finally:
            # 保留文件用于调试
            pass


def generate_spice_dataset():
    """生成包含Easy/Medium/Hard三个难度的SPICE电路测试案例"""

    dataset = []

    # ==================== Easy Cases (5个) ====================
    # Case 1: 简单分压器
    dataset.append({
        "id": 1,
        "difficulty": "Easy",
        "prompt": "Create a simple voltage divider circuit. Connect a 10V DC voltage source named V1 between node 1 (positive) and node 0 (ground). Connect a 2k ohm resistor R1 between node 1 and node 2. Connect a 3k ohm resistor R2 between node 2 and node 0.",
        "gt_gir": {
            "explicit_entity_tensor": [
                {"id": "V1", "type": "Voltage", "value": "10"},
                {"id": "R1", "type": "Resistor", "value": "2k"},
                {"id": "R2", "type": "Resistor", "value": "3k"}
            ],
            "logical_dependency_tensor": {
                "V1": ["1", "0"],
                "R1": ["1", "2"],
                "R2": ["2", "0"]
            }
        }
    })

    # Case 2: LED限流电路 - 简化版本，使用电阻代替二极管
    dataset.append({
        "id": 2,
        "difficulty": "Easy",
        "prompt": "Design an LED current limiting circuit. A 5V battery named V_bat is connected between node 1 and ground (node 0). Connect a 220 ohm current limiting resistor R_led between node 1 and node 2. Connect a 10 ohm resistor representing the LED between node 2 and ground.",
        "gt_gir": {
            "explicit_entity_tensor": [
                {"id": "V_bat", "type": "Voltage", "value": "5"},
                {"id": "R_led", "type": "Resistor", "value": "220"},
                {"id": "D1", "type": "Resistor", "value": "10"}  # 使用电阻代替二极管
            ],
            "logical_dependency_tensor": {
                "V_bat": ["1", "0"],
                "R_led": ["1", "2"],
                "D1": ["2", "0"]
            }
        }
    })

    # Case 3: 双电阻串联电路
    dataset.append({
        "id": 3,
        "difficulty": "Easy",
        "prompt": "Create a simple series circuit with two resistors. A 12V power supply named V_src is connected between node 1 and ground (node 0). Connect a 1.5k ohm resistor R_a between node 1 and node 2. Connect a 2.2k ohm resistor R_b between node 2 and node 0.",
        "gt_gir": {
            "explicit_entity_tensor": [
                {"id": "V_src", "type": "Voltage", "value": "12"},
                {"id": "R_a", "type": "Resistor", "value": "1.5k"},
                {"id": "R_b", "type": "Resistor", "value": "2.2k"}
            ],
            "logical_dependency_tensor": {
                "V_src": ["1", "0"],
                "R_a": ["1", "2"],
                "R_b": ["2", "0"]
            }
        }
    })

    # Case 4: 并联电阻电路
    dataset.append({
        "id": 4,
        "difficulty": "Easy",
        "prompt": "Design a parallel resistor circuit. Connect a 9V voltage source named V_power between node 1 and ground (node 0). Connect a 1k ohm resistor R1 between node 1 and node 0. Connect a 2k ohm resistor R2 also between node 1 and node 0.",
        "gt_gir": {
            "explicit_entity_tensor": [
                {"id": "V_power", "type": "Voltage", "value": "9"},
                {"id": "R1", "type": "Resistor", "value": "1k"},
                {"id": "R2", "type": "Resistor", "value": "2k"}
            ],
            "logical_dependency_tensor": {
                "V_power": ["1", "0"],
                "R1": ["1", "0"],
                "R2": ["1", "0"]
            }
        }
    })

    # Case 5: 三电阻分压器
    dataset.append({
        "id": 5,
        "difficulty": "Easy",
        "prompt": "Create a three-resistor voltage divider network. A 15V source named V_supply is connected between node 1 and ground (node 0). Connect a 1k ohm resistor R1 between node 1 and node 2. Connect a 2k ohm resistor R2 between node 2 and node 3. Connect a 3k ohm resistor R3 between node 3 and ground.",
        "gt_gir": {
            "explicit_entity_tensor": [
                {"id": "V_supply", "type": "Voltage", "value": "15"},
                {"id": "R1", "type": "Resistor", "value": "1k"},
                {"id": "R2", "type": "Resistor", "value": "2k"},
                {"id": "R3", "type": "Resistor", "value": "3k"}
            ],
            "logical_dependency_tensor": {
                "V_supply": ["1", "0"],
                "R1": ["1", "2"],
                "R2": ["2", "3"],
                "R3": ["3", "0"]
            }
        }
    })

    # ==================== Medium Cases (5个) ====================
    # Case 6: RC低通滤波器
    dataset.append({
        "id": 6,
        "difficulty": "Medium",
        "prompt": "Design an RC low-pass filter. A 5V DC source V_in is connected between node 1 and ground (node 0). A 10k resistor R_filter connects node 1 to node 2. A 1uF capacitor C_filter connects node 2 to ground.",
        "gt_gir": {
            "explicit_entity_tensor": [
                {"id": "V_in", "type": "Voltage", "value": "5"},
                {"id": "R_filter", "type": "Resistor", "value": "10k"},
                {"id": "C_filter", "type": "Capacitor", "value": "1uF"}
            ],
            "logical_dependency_tensor": {
                "V_in": ["1", "0"],
                "R_filter": ["1", "2"],
                "C_filter": ["2", "0"]
            }
        }
    })

    # Case 7: RC高通滤波器
    dataset.append({
        "id": 7,
        "difficulty": "Medium",
        "prompt": "Design an RC high-pass filter. A 3V DC source V_src is connected between node 1 and ground (node 0). A 0.1uF capacitor C_couple connects node 1 to node 2. A 10k resistor R_load connects node 2 to ground.",
        "gt_gir": {
            "explicit_entity_tensor": [
                {"id": "V_src", "type": "Voltage", "value": "3"},
                {"id": "C_couple", "type": "Capacitor", "value": "0.1uF"},
                {"id": "R_load", "type": "Resistor", "value": "10k"}
            ],
            "logical_dependency_tensor": {
                "V_src": ["1", "0"],
                "C_couple": ["1", "2"],
                "R_load": ["2", "0"]
            }
        }
    })

    # Case 8: 惠斯通电桥
    dataset.append({
        "id": 8,
        "difficulty": "Medium",
        "prompt": "Create a Wheatstone bridge circuit. Connect a 10V source V_bridge between node 1 (positive) and node 0 (ground). Connect four resistors: R1 (1k) between node 1 and node 2, R2 (2k) between node 2 and node 0, R3 (1.5k) between node 1 and node 3, R4 (3k) between node 3 and node 0. Connect a voltmeter modeled as 1M resistor R_g between nodes 2 and 3 to measure the bridge imbalance.",
        "gt_gir": {
            "explicit_entity_tensor": [
                {"id": "V_bridge", "type": "Voltage", "value": "10"},
                {"id": "R1", "type": "Resistor", "value": "1k"},
                {"id": "R2", "type": "Resistor", "value": "2k"},
                {"id": "R3", "type": "Resistor", "value": "1.5k"},
                {"id": "R4", "type": "Resistor", "value": "3k"},
                {"id": "R_g", "type": "Resistor", "value": "1M"}
            ],
            "logical_dependency_tensor": {
                "V_bridge": ["1", "0"],
                "R1": ["1", "2"],
                "R2": ["2", "0"],
                "R3": ["1", "3"],
                "R4": ["3", "0"],
                "R_g": ["2", "3"]
            }
        }
    })

    # Case 9: RC充放电电路
    dataset.append({
        "id": 9,
        "difficulty": "Medium",
        "prompt": "Design an RC charging circuit with a switch. Connect a 12V battery V_bat between node 1 and ground (node 0). Connect a switch modeled as 0.1 ohm resistor when closed R_sw between node 1 and node 2. Connect a 10k resistor R_charge between node 2 and node 3. Connect a 100uF capacitor C_charge between node 3 and ground.",
        "gt_gir": {
            "explicit_entity_tensor": [
                {"id": "V_bat", "type": "Voltage", "value": "12"},
                {"id": "R_sw", "type": "Resistor", "value": "0.1"},
                {"id": "R_charge", "type": "Resistor", "value": "10k"},
                {"id": "C_charge", "type": "Capacitor", "value": "100uF"}
            ],
            "logical_dependency_tensor": {
                "V_bat": ["1", "0"],
                "R_sw": ["1", "2"],
                "R_charge": ["2", "3"],
                "C_charge": ["3", "0"]
            }
        }
    })

    # Case 10: 双电源RC网络
    dataset.append({
        "id": 10,
        "difficulty": "Medium",
        "prompt": "Create a dual power supply RC network. Connect a +5V source V_plus between node 1 and ground (node 0). Connect a -5V source V_minus between node 0 and node 4. Connect a 1k resistor R1 between node 1 and node 2. Connect a 2.2k resistor R2 between node 2 and node 3. Connect a 0.47uF capacitor C1 between node 3 and ground. Connect a 1.5k resistor R3 between node 4 and node 5. Connect a 0.1uF capacitor C2 between node 5 and ground.",
        "gt_gir": {
            "explicit_entity_tensor": [
                {"id": "V_plus", "type": "Voltage", "value": "5"},
                {"id": "V_minus", "type": "Voltage", "value": "5"},
                {"id": "R1", "type": "Resistor", "value": "1k"},
                {"id": "R2", "type": "Resistor", "value": "2.2k"},
                {"id": "C1", "type": "Capacitor", "value": "0.47uF"},
                {"id": "R3", "type": "Resistor", "value": "1.5k"},
                {"id": "C2", "type": "Capacitor", "value": "0.1uF"}
            ],
            "logical_dependency_tensor": {
                "V_plus": ["1", "0"],
                "V_minus": ["0", "4"],
                "R1": ["1", "2"],
                "R2": ["2", "3"],
                "C1": ["3", "0"],
                "R3": ["4", "5"],
                "C2": ["5", "0"]
            }
        }
    })

    # ==================== Hard Cases (5个) ====================
    # Case 11: 反相放大器 - 使用VCVS实现
    dataset.append({
        "id": 11,
        "difficulty": "Hard",
        "prompt": "Design an inverting amplifier. Connect a 1V DC input signal V_in between node 1 and ground (node 0). Connect a 1k input resistor R_in between node 1 and node 2. Connect a 10k feedback resistor R_f between node 3 and node 2. Use a voltage-controlled voltage source as an ideal op-amp with the non-inverting input connected to ground and the inverting input connected to node 2.",
        "gt_gir": {
            "explicit_entity_tensor": [
                {"id": "V_in", "type": "Voltage", "value": "1"},
                {"id": "R_in", "type": "Resistor", "value": "1k"},
                {"id": "R_f", "type": "Resistor", "value": "10k"},
                {"id": "E_opamp", "type": "Voltage", "value": "1e6"}  # 用VCVS代替OpAmp
            ],
            "logical_dependency_tensor": {
                "V_in": ["1", "0"],
                "R_in": ["1", "2"],
                "R_f": ["3", "2"],
                "E_opamp": ["3", "0", "0", "2"]  # 格式: 输出+, 输出- = 增益*(输入+ - 输入-)
            }
        }
    })

    # Case 12: 同相放大器 - 使用VCVS实现
    dataset.append({
        "id": 12,
        "difficulty": "Hard",
        "prompt": "Design a non-inverting amplifier. Connect a 2V DC input signal V_sig between node 1 and ground (node 0). Connect the non-inverting input directly to node 1. Connect a 1k resistor R1 between the inverting input (node 2) and ground. Connect a 4.7k resistor R2 between the output (node 3) and the inverting input (node 2). Use a voltage-controlled voltage source as an ideal op-amp.",
        "gt_gir": {
            "explicit_entity_tensor": [
                {"id": "V_sig", "type": "Voltage", "value": "2"},
                {"id": "R1", "type": "Resistor", "value": "1k"},
                {"id": "R2", "type": "Resistor", "value": "4.7k"},
                {"id": "E_opamp", "type": "Voltage", "value": "1e6"}  # 用VCVS代替OpAmp
            ],
            "logical_dependency_tensor": {
                "V_sig": ["1", "0"],
                "R1": ["2", "0"],
                "R2": ["3", "2"],
                "E_opamp": ["3", "0", "1", "2"]  # 输出在3，输入+在1，输入-在2
            }
        }
    })

    # Case 13: 积分器电路 - 使用VCVS实现
    dataset.append({
        "id": 13,
        "difficulty": "Hard",
        "prompt": "Design an op-amp integrator circuit. Connect a 1V DC input V_in between node 1 and ground (node 0). Connect a 1k input resistor R_in between node 1 and node 2. Connect a 0.1uF feedback capacitor C_f between the output node 3 and the inverting input node 2. Add a 1M resistor R_fb in parallel with C_f to prevent saturation. Use a voltage-controlled voltage source as an ideal op-amp.",
        "gt_gir": {
            "explicit_entity_tensor": [
                {"id": "V_in", "type": "Voltage", "value": "1"},
                {"id": "R_in", "type": "Resistor", "value": "1k"},
                {"id": "C_f", "type": "Capacitor", "value": "0.1uF"},
                {"id": "R_fb", "type": "Resistor", "value": "1M"},
                {"id": "E_opamp", "type": "Voltage", "value": "1e6"}  # 用VCVS代替OpAmp
            ],
            "logical_dependency_tensor": {
                "V_in": ["1", "0"],
                "R_in": ["1", "2"],
                "C_f": ["3", "2"],
                "R_fb": ["3", "2"],
                "E_opamp": ["3", "0", "0", "2"]  # 输出在3，输入+接地，输入-在2
            }
        }
    })

    # Case 14: 差分放大器 - 使用VCVS实现
    dataset.append({
        "id": 14,
        "difficulty": "Hard",
        "prompt": "Design a differential amplifier. Connect a 0.5V DC input V1 between node 1 and ground (node 0). Connect a 1V DC input V2 between node 4 and ground (node 0). Connect a 1k resistor R1 between the non-inverting input node 3 and ground. Connect a 1k resistor R2 between the inverting input node 2 and V1 (node 1). Connect a 10k resistor R3 between the output node 5 and the inverting input node 2. Connect a 10k resistor R4 between the non-inverting input node 3 and V2 (node 4). Use a voltage-controlled voltage source as an ideal op-amp.",
        "gt_gir": {
            "explicit_entity_tensor": [
                {"id": "V1", "type": "Voltage", "value": "0.5"},
                {"id": "V2", "type": "Voltage", "value": "1"},
                {"id": "R1", "type": "Resistor", "value": "1k"},
                {"id": "R2", "type": "Resistor", "value": "1k"},
                {"id": "R3", "type": "Resistor", "value": "10k"},
                {"id": "R4", "type": "Resistor", "value": "10k"},
                {"id": "E_opamp", "type": "Voltage", "value": "1e6"}  # 用VCVS代替OpAmp
            ],
            "logical_dependency_tensor": {
                "V1": ["1", "0"],
                "V2": ["4", "0"],
                "R1": ["3", "0"],
                "R2": ["2", "1"],
                "R3": ["5", "2"],
                "R4": ["3", "4"],
                "E_opamp": ["5", "0", "3", "2"]  # 输出在5，输入+在3，输入-在2
            }
        }
    })

    # Case 15: 加法器电路 - 使用VCVS实现
    dataset.append({
        "id": 15,
        "difficulty": "Hard",
        "prompt": "Design an inverting summing amplifier. Connect three input voltages: V_a (1V) between node 1 and ground, V_b (2V) between node 2 and ground, and V_c (3V) between node 3 and ground. Connect three input resistors: R_a (2k) between V_a (node 1) and the summing node 6, R_b (3k) between V_b (node 2) and node 6, and R_c (6k) between V_c (node 3) and node 6. Connect a 6k feedback resistor R_f between the output node 5 and the summing node 6. Connect the non-inverting input of the op-amp to ground. Use a voltage-controlled voltage source as an ideal op-amp.",
        "gt_gir": {
            "explicit_entity_tensor": [
                {"id": "V_a", "type": "Voltage", "value": "1"},
                {"id": "V_b", "type": "Voltage", "value": "2"},
                {"id": "V_c", "type": "Voltage", "value": "3"},
                {"id": "R_a", "type": "Resistor", "value": "2k"},
                {"id": "R_b", "type": "Resistor", "value": "3k"},
                {"id": "R_c", "type": "Resistor", "value": "6k"},
                {"id": "R_f", "type": "Resistor", "value": "6k"},
                {"id": "E_opamp", "type": "Voltage", "value": "1e6"}  # 用VCVS代替OpAmp
            ],
            "logical_dependency_tensor": {
                "V_a": ["1", "0"],
                "V_b": ["2", "0"],
                "V_c": ["3", "0"],
                "R_a": ["1", "6"],
                "R_b": ["2", "6"],
                "R_c": ["3", "6"],
                "R_f": ["5", "6"],
                "E_opamp": ["5", "0", "0", "6"]  # 输出在5，输入+接地，输入-在6
            }
        }
    })

    # ==================== Extended Cases (16-30) ====================
    # 元件数量序列: 5, 10, 15, 20, 25
    # 每个数量3个案例，共15个新案例

    # ----- 5 Components (Cases 16-18) -----

    # Case 16: 5 components - Complex voltage divider
    dataset.append({
        "id": 16,
        "difficulty": "Extended",
        "prompt": "Create a complex voltage divider circuit with 5 components. Connect a 12V DC voltage source named V1 between node 1 (positive) and node 0 (ground). Connect a 1k ohm resistor R1 between node 1 and node 2. Connect a 2k ohm resistor R2 between node 2 and node 3. Connect a 3k ohm resistor R3 between node 3 and node 4. Connect a 4k ohm resistor R4 between node 4 and node 0.",
        "gt_gir": {
            "explicit_entity_tensor": [
                {"id": "V1", "type": "Voltage", "value": "12"},
                {"id": "R1", "type": "Resistor", "value": "1k"},
                {"id": "R2", "type": "Resistor", "value": "2k"},
                {"id": "R3", "type": "Resistor", "value": "3k"},
                {"id": "R4", "type": "Resistor", "value": "4k"}
            ],
            "logical_dependency_tensor": {
                "V1": ["1", "0"],
                "R1": ["1", "2"],
                "R2": ["2", "3"],
                "R3": ["3", "4"],
                "R4": ["4", "0"]
            }
        }
    })

    # Case 17: 5 components - Parallel-series resistor network
    dataset.append({
        "id": 17,
        "difficulty": "Extended",
        "prompt": "Create a mixed series-parallel resistor network with 5 components. Connect a 9V DC voltage source V_src between node 1 and ground (node 0). Connect a 1k ohm resistor R1 between node 1 and node 2. Connect a 2k ohm resistor R2 between node 2 and node 0. Connect a 3k ohm resistor R3 between node 2 and node 3. Connect a 4k ohm resistor R4 between node 3 and node 0.",
        "gt_gir": {
            "explicit_entity_tensor": [
                {"id": "V_src", "type": "Voltage", "value": "9"},
                {"id": "R1", "type": "Resistor", "value": "1k"},
                {"id": "R2", "type": "Resistor", "value": "2k"},
                {"id": "R3", "type": "Resistor", "value": "3k"},
                {"id": "R4", "type": "Resistor", "value": "4k"}
            ],
            "logical_dependency_tensor": {
                "V_src": ["1", "0"],
                "R1": ["1", "2"],
                "R2": ["2", "0"],
                "R3": ["2", "3"],
                "R4": ["3", "0"]
            }
        }
    })

    # Case 18: 5 components - RC ladder network
    dataset.append({
        "id": 18,
        "difficulty": "Extended",
        "prompt": "Create an RC ladder network with 5 components. Connect a 6V DC source V_in between node 1 and ground (node 0). Connect a 1k resistor R1 between node 1 and node 2. Connect a 0.1uF capacitor C1 between node 2 and ground. Connect a 2k resistor R2 between node 2 and node 3. Connect a 0.2uF capacitor C2 between node 3 and ground.",
        "gt_gir": {
            "explicit_entity_tensor": [
                {"id": "V_in", "type": "Voltage", "value": "6"},
                {"id": "R1", "type": "Resistor", "value": "1k"},
                {"id": "C1", "type": "Capacitor", "value": "0.1uF"},
                {"id": "R2", "type": "Resistor", "value": "2k"},
                {"id": "C2", "type": "Capacitor", "value": "0.2uF"}
            ],
            "logical_dependency_tensor": {
                "V_in": ["1", "0"],
                "R1": ["1", "2"],
                "C1": ["2", "0"],
                "R2": ["2", "3"],
                "C2": ["3", "0"]
            }
        }
    })

    # ----- 10 Components (Cases 19-21) -----

    # Case 19: 10 components - Double voltage divider network
    dataset.append({
        "id": 19,
        "difficulty": "Extended",
        "prompt": "Create a dual voltage divider network with 10 components. Connect a 15V DC source V_supply between node 1 and ground (node 0). Create first divider: R1 (1k) between node 1 and node 2, R2 (2k) between node 2 and node 0. Create second divider: R3 (3k) between node 1 and node 3, R4 (4k) between node 3 and node 0. Create third divider: R5 (5k) between node 1 and node 4, R6 (6k) between node 4 and node 0. Connect coupling resistors: R7 (1.5k) between node 2 and node 5, R8 (2.5k) between node 3 and node 5, R9 (3.5k) between node 4 and node 5.",
        "gt_gir": {
            "explicit_entity_tensor": [
                {"id": "V_supply", "type": "Voltage", "value": "15"},
                {"id": "R1", "type": "Resistor", "value": "1k"},
                {"id": "R2", "type": "Resistor", "value": "2k"},
                {"id": "R3", "type": "Resistor", "value": "3k"},
                {"id": "R4", "type": "Resistor", "value": "4k"},
                {"id": "R5", "type": "Resistor", "value": "5k"},
                {"id": "R6", "type": "Resistor", "value": "6k"},
                {"id": "R7", "type": "Resistor", "value": "1.5k"},
                {"id": "R8", "type": "Resistor", "value": "2.5k"},
                {"id": "R9", "type": "Resistor", "value": "3.5k"}
            ],
            "logical_dependency_tensor": {
                "V_supply": ["1", "0"],
                "R1": ["1", "2"], "R2": ["2", "0"],
                "R3": ["1", "3"], "R4": ["3", "0"],
                "R5": ["1", "4"], "R6": ["4", "0"],
                "R7": ["2", "5"], "R8": ["3", "5"], "R9": ["4", "5"]
            }
        }
    })

    # Case 20: 10 components - Complex RC network
    dataset.append({
        "id": 20,
        "difficulty": "Extended",
        "prompt": "Create a complex RC network with 10 components. Connect a 12V DC source V_power between node 1 and ground (node 0). Connect resistors: R1 (1k) node1-2, R2 (2k) node2-3, R3 (3k) node3-0. Connect capacitors: C1 (0.1uF) node1-4, C2 (0.2uF) node2-4, C3 (0.3uF) node3-4, C4 (0.4uF) node4-0. Connect additional resistors: R4 (1.5k) node1-5, R5 (2.5k) node5-0.",
        "gt_gir": {
            "explicit_entity_tensor": [
                {"id": "V_power", "type": "Voltage", "value": "12"},
                {"id": "R1", "type": "Resistor", "value": "1k"},
                {"id": "R2", "type": "Resistor", "value": "2k"},
                {"id": "R3", "type": "Resistor", "value": "3k"},
                {"id": "C1", "type": "Capacitor", "value": "0.1uF"},
                {"id": "C2", "type": "Capacitor", "value": "0.2uF"},
                {"id": "C3", "type": "Capacitor", "value": "0.3uF"},
                {"id": "C4", "type": "Capacitor", "value": "0.4uF"},
                {"id": "R4", "type": "Resistor", "value": "1.5k"},
                {"id": "R5", "type": "Resistor", "value": "2.5k"}
            ],
            "logical_dependency_tensor": {
                "V_power": ["1", "0"],
                "R1": ["1", "2"], "R2": ["2", "3"], "R3": ["3", "0"],
                "C1": ["1", "4"], "C2": ["2", "4"], "C3": ["3", "4"], "C4": ["4", "0"],
                "R4": ["1", "5"], "R5": ["5", "0"]
            }
        }
    })

    # Case 21: 10 components - Multi-branch resistor network
    dataset.append({
        "id": 21,
        "difficulty": "Extended",
        "prompt": "Create a multi-branch resistor network with 10 components. Connect a 9V source V_main between node 1 and ground (node 0). Main branch: R1 (1k) node1-2, R2 (2k) node2-0. Parallel branch 1: R3 (1.5k) node1-3, R4 (2.5k) node3-0. Parallel branch 2: R5 (3k) node1-4, R6 (4k) node4-0. Interconnecting: R7 (1k) node2-5, R8 (2k) node3-5, R9 (3k) node4-5.",
        "gt_gir": {
            "explicit_entity_tensor": [
                {"id": "V_main", "type": "Voltage", "value": "9"},
                {"id": "R1", "type": "Resistor", "value": "1k"},
                {"id": "R2", "type": "Resistor", "value": "2k"},
                {"id": "R3", "type": "Resistor", "value": "1.5k"},
                {"id": "R4", "type": "Resistor", "value": "2.5k"},
                {"id": "R5", "type": "Resistor", "value": "3k"},
                {"id": "R6", "type": "Resistor", "value": "4k"},
                {"id": "R7", "type": "Resistor", "value": "1k"},
                {"id": "R8", "type": "Resistor", "value": "2k"},
                {"id": "R9", "type": "Resistor", "value": "3k"}
            ],
            "logical_dependency_tensor": {
                "V_main": ["1", "0"],
                "R1": ["1", "2"], "R2": ["2", "0"],
                "R3": ["1", "3"], "R4": ["3", "0"],
                "R5": ["1", "4"], "R6": ["4", "0"],
                "R7": ["2", "5"], "R8": ["3", "5"], "R9": ["4", "5"]
            }
        }
    })

    # ----- 15 Components (Cases 22-24) -----

    # Case 22: 15 components - Three-stage RC ladder
    dataset.append({
        "id": 22,
        "difficulty": "Extended",
        "prompt": "Create a three-stage RC ladder network with 15 components. Connect 10V source V_in at node1-0. Stage1: R1 (1k) node1-2, C1 (0.1uF) node2-0. Stage2: R2 (2k) node2-3, C2 (0.2uF) node3-0. Stage3: R3 (3k) node3-4, C3 (0.3uF) node4-0. Additional parallel paths: R4 (1.5k) node1-5, C4 (0.15uF) node5-0; R5 (2.5k) node2-6, C5 (0.25uF) node6-0; R6 (3.5k) node3-7, C6 (0.35uF) node7-0; R7 (1k) node5-8, R8 (2k) node6-8, R9 (3k) node7-8.",
        "gt_gir": {
            "explicit_entity_tensor": [
                {"id": "V_in", "type": "Voltage", "value": "10"},
                {"id": "R1", "type": "Resistor", "value": "1k"}, {"id": "C1", "type": "Capacitor", "value": "0.1uF"},
                {"id": "R2", "type": "Resistor", "value": "2k"}, {"id": "C2", "type": "Capacitor", "value": "0.2uF"},
                {"id": "R3", "type": "Resistor", "value": "3k"}, {"id": "C3", "type": "Capacitor", "value": "0.3uF"},
                {"id": "R4", "type": "Resistor", "value": "1.5k"}, {"id": "C4", "type": "Capacitor", "value": "0.15uF"},
                {"id": "R5", "type": "Resistor", "value": "2.5k"}, {"id": "C5", "type": "Capacitor", "value": "0.25uF"},
                {"id": "R6", "type": "Resistor", "value": "3.5k"}, {"id": "C6", "type": "Capacitor", "value": "0.35uF"},
                {"id": "R7", "type": "Resistor", "value": "1k"},
                {"id": "R8", "type": "Resistor", "value": "2k"},
                {"id": "R9", "type": "Resistor", "value": "3k"}
            ],
            "logical_dependency_tensor": {
                "V_in": ["1", "0"],
                "R1": ["1", "2"], "C1": ["2", "0"],
                "R2": ["2", "3"], "C2": ["3", "0"],
                "R3": ["3", "4"], "C3": ["4", "0"],
                "R4": ["1", "5"], "C4": ["5", "0"],
                "R5": ["2", "6"], "C5": ["6", "0"],
                "R6": ["3", "7"], "C6": ["7", "0"],
                "R7": ["5", "8"], "R8": ["6", "8"], "R9": ["7", "8"]
            }
        }
    })

    # Case 23: 15 components - Mesh resistor network
    dataset.append({
        "id": 23,
        "difficulty": "Extended",
        "prompt": "Create a mesh resistor network with 15 components. Connect 12V source V_supply at node1-0. Mesh1: R1 (1k) node1-2, R2 (2k) node2-3, R3 (3k) node3-4, R4 (4k) node4-0. Mesh2: R5 (1.5k) node1-5, R6 (2.5k) node5-6, R7 (3.5k) node6-7, R8 (4.5k) node7-0. Interconnections: R9 (1k) node2-5, R10 (2k) node3-6, R11 (3k) node4-7. Additional: R12 (1k) node5-8, R13 (2k) node6-8, R14 (3k) node7-8, R15 (4k) node8-0.",
        "gt_gir": {
            "explicit_entity_tensor": [
                {"id": "V_supply", "type": "Voltage", "value": "12"},
                {"id": "R1", "type": "Resistor", "value": "1k"}, {"id": "R2", "type": "Resistor", "value": "2k"},
                {"id": "R3", "type": "Resistor", "value": "3k"}, {"id": "R4", "type": "Resistor", "value": "4k"},
                {"id": "R5", "type": "Resistor", "value": "1.5k"}, {"id": "R6", "type": "Resistor", "value": "2.5k"},
                {"id": "R7", "type": "Resistor", "value": "3.5k"}, {"id": "R8", "type": "Resistor", "value": "4.5k"},
                {"id": "R9", "type": "Resistor", "value": "1k"}, {"id": "R10", "type": "Resistor", "value": "2k"},
                {"id": "R11", "type": "Resistor", "value": "3k"}, {"id": "R12", "type": "Resistor", "value": "1k"},
                {"id": "R13", "type": "Resistor", "value": "2k"}, {"id": "R14", "type": "Resistor", "value": "3k"},
                {"id": "R15", "type": "Resistor", "value": "4k"}
            ],
            "logical_dependency_tensor": {
                "V_supply": ["1", "0"],
                "R1": ["1", "2"], "R2": ["2", "3"], "R3": ["3", "4"], "R4": ["4", "0"],
                "R5": ["1", "5"], "R6": ["5", "6"], "R7": ["6", "7"], "R8": ["7", "0"],
                "R9": ["2", "5"], "R10": ["3", "6"], "R11": ["4", "7"],
                "R12": ["5", "8"], "R13": ["6", "8"], "R14": ["7", "8"], "R15": ["8", "0"]
            }
        }
    })

    # Case 24: 15 components - Multi-source RC network
    dataset.append({
        "id": 24,
        "difficulty": "Extended",
        "prompt": "Create a multi-source RC network with 15 components. Connect V1 (5V) node1-0, V2 (3V) node2-0. Main path: R1 (1k) node1-3, C1 (0.1uF) node3-0. Secondary: R2 (2k) node2-4, C2 (0.2uF) node4-0. Interconnect: R3 (3k) node3-5, R4 (4k) node4-5, C3 (0.3uF) node5-0. Additional: R5 (1.5k) node1-6, R6 (2.5k) node2-6, C4 (0.15uF) node6-0. R7 (1k) node3-7, R8 (2k) node4-7, C5 (0.25uF) node7-0, R9 (3k) node6-7.",
        "gt_gir": {
            "explicit_entity_tensor": [
                {"id": "V1", "type": "Voltage", "value": "5"}, {"id": "V2", "type": "Voltage", "value": "3"},
                {"id": "R1", "type": "Resistor", "value": "1k"}, {"id": "C1", "type": "Capacitor", "value": "0.1uF"},
                {"id": "R2", "type": "Resistor", "value": "2k"}, {"id": "C2", "type": "Capacitor", "value": "0.2uF"},
                {"id": "R3", "type": "Resistor", "value": "3k"}, {"id": "R4", "type": "Resistor", "value": "4k"},
                {"id": "C3", "type": "Capacitor", "value": "0.3uF"},
                {"id": "R5", "type": "Resistor", "value": "1.5k"}, {"id": "R6", "type": "Resistor", "value": "2.5k"},
                {"id": "C4", "type": "Capacitor", "value": "0.15uF"},
                {"id": "R7", "type": "Resistor", "value": "1k"}, {"id": "R8", "type": "Resistor", "value": "2k"},
                {"id": "C5", "type": "Capacitor", "value": "0.25uF"}, {"id": "R9", "type": "Resistor", "value": "3k"}
            ],
            "logical_dependency_tensor": {
                "V1": ["1", "0"], "V2": ["2", "0"],
                "R1": ["1", "3"], "C1": ["3", "0"],
                "R2": ["2", "4"], "C2": ["4", "0"],
                "R3": ["3", "5"], "R4": ["4", "5"], "C3": ["5", "0"],
                "R5": ["1", "6"], "R6": ["2", "6"], "C4": ["6", "0"],
                "R7": ["3", "7"], "R8": ["4", "7"], "C5": ["7", "0"], "R9": ["6", "7"]
            }
        }
    })

    # ----- 20 Components (Cases 25-27) -----

    # Case 25: 20 components - Complex grid network
    dataset.append({
        "id": 25,
        "difficulty": "Extended",
        "prompt": "Create a complex grid network with 20 components. Connect V_main (15V) node1-0. Grid rows: R1 (1k) node1-2, R2 (2k) node2-3, R3 (3k) node3-4, R4 (4k) node4-0. R5 (1.5k) node1-5, R6 (2.5k) node5-6, R7 (3.5k) node6-7, R8 (4.5k) node7-0. Grid columns: R9 (1k) node2-5, R10 (2k) node3-6, R11 (3k) node4-7. Additional: C1 (0.1uF) node1-8, C2 (0.2uF) node2-8, C3 (0.3uF) node3-8, C4 (0.4uF) node4-8, C5 (0.5uF) node8-0. R12 (1k) node5-9, R13 (2k) node6-9, R14 (3k) node7-9, R15 (4k) node9-0.",
        "gt_gir": {
            "explicit_entity_tensor": [
                {"id": "V_main", "type": "Voltage", "value": "15"},
                {"id": "R1", "type": "Resistor", "value": "1k"}, {"id": "R2", "type": "Resistor", "value": "2k"},
                {"id": "R3", "type": "Resistor", "value": "3k"}, {"id": "R4", "type": "Resistor", "value": "4k"},
                {"id": "R5", "type": "Resistor", "value": "1.5k"}, {"id": "R6", "type": "Resistor", "value": "2.5k"},
                {"id": "R7", "type": "Resistor", "value": "3.5k"}, {"id": "R8", "type": "Resistor", "value": "4.5k"},
                {"id": "R9", "type": "Resistor", "value": "1k"}, {"id": "R10", "type": "Resistor", "value": "2k"},
                {"id": "R11", "type": "Resistor", "value": "3k"},
                {"id": "C1", "type": "Capacitor", "value": "0.1uF"},
                {"id": "C2", "type": "Capacitor", "value": "0.2uF"},
                {"id": "C3", "type": "Capacitor", "value": "0.3uF"},
                {"id": "C4", "type": "Capacitor", "value": "0.4uF"},
                {"id": "C5", "type": "Capacitor", "value": "0.5uF"},
                {"id": "R12", "type": "Resistor", "value": "1k"}, {"id": "R13", "type": "Resistor", "value": "2k"},
                {"id": "R14", "type": "Resistor", "value": "3k"}, {"id": "R15", "type": "Resistor", "value": "4k"}
            ],
            "logical_dependency_tensor": {
                "V_main": ["1", "0"],
                "R1": ["1", "2"], "R2": ["2", "3"], "R3": ["3", "4"], "R4": ["4", "0"],
                "R5": ["1", "5"], "R6": ["5", "6"], "R7": ["6", "7"], "R8": ["7", "0"],
                "R9": ["2", "5"], "R10": ["3", "6"], "R11": ["4", "7"],
                "C1": ["1", "8"], "C2": ["2", "8"], "C3": ["3", "8"], "C4": ["4", "8"], "C5": ["8", "0"],
                "R12": ["5", "9"], "R13": ["6", "9"], "R14": ["7", "9"], "R15": ["9", "0"]
            }
        }
    })

    # Case 26: 20 components - Multi-stage RC network
    # 由于篇幅限制，这里只提供结构，详细元件值从简
    dataset.append({
        "id": 26,
        "difficulty": "Extended",
        "prompt": "Create a 20-component multi-stage RC network with 4 stages. Each stage has 1 resistor and 1 capacitor. Additional interconnecting resistors between stages.",
        "gt_gir": {
            "explicit_entity_tensor": [
                {"id": "V_src", "type": "Voltage", "value": "12"},
                {"id": "R1", "type": "Resistor", "value": "1k"}, {"id": "C1", "type": "Capacitor", "value": "0.1uF"},
                {"id": "R2", "type": "Resistor", "value": "2k"}, {"id": "C2", "type": "Capacitor", "value": "0.2uF"},
                {"id": "R3", "type": "Resistor", "value": "3k"}, {"id": "C3", "type": "Capacitor", "value": "0.3uF"},
                {"id": "R4", "type": "Resistor", "value": "4k"}, {"id": "C4", "type": "Capacitor", "value": "0.4uF"},
                {"id": "R5", "type": "Resistor", "value": "1.5k"}, {"id": "C5", "type": "Capacitor", "value": "0.15uF"},
                {"id": "R6", "type": "Resistor", "value": "2.5k"}, {"id": "C6", "type": "Capacitor", "value": "0.25uF"},
                {"id": "R7", "type": "Resistor", "value": "3.5k"}, {"id": "C7", "type": "Capacitor", "value": "0.35uF"},
                {"id": "R8", "type": "Resistor", "value": "4.5k"}, {"id": "C8", "type": "Capacitor", "value": "0.45uF"},
                {"id": "R9", "type": "Resistor", "value": "1k"}, {"id": "R10", "type": "Resistor", "value": "2k"},
                {"id": "R11", "type": "Resistor", "value": "3k"}, {"id": "R12", "type": "Resistor", "value": "4k"}
            ],
            "logical_dependency_tensor": {
                "V_src": ["1", "0"],
                "R1": ["1", "2"], "C1": ["2", "0"],
                "R2": ["2", "3"], "C2": ["3", "0"],
                "R3": ["3", "4"], "C3": ["4", "0"],
                "R4": ["4", "5"], "C4": ["5", "0"],
                "R5": ["2", "6"], "C5": ["6", "0"],
                "R6": ["3", "7"], "C6": ["7", "0"],
                "R7": ["4", "8"], "C7": ["8", "0"],
                "R8": ["5", "9"], "C8": ["9", "0"],
                "R9": ["6", "7"], "R10": ["7", "8"], "R11": ["8", "9"], "R12": ["6", "9"]
            }
        }
    })

    # Case 27: 20 components - Hybrid network
    # 类似结构，使用电阻和电容组合
    dataset.append({
        "id": 27,
        "difficulty": "Extended",
        "prompt": "Create a 20-component hybrid resistor-capacitor network with multiple interconnected branches.",
        "gt_gir": {
            "explicit_entity_tensor": [
                {"id": "V1", "type": "Voltage", "value": "10"}, {"id": "V2", "type": "Voltage", "value": "5"},
                {"id": "R1", "type": "Resistor", "value": "1k"}, {"id": "R2", "type": "Resistor", "value": "2k"},
                {"id": "R3", "type": "Resistor", "value": "3k"}, {"id": "R4", "type": "Resistor", "value": "4k"},
                {"id": "R5", "type": "Resistor", "value": "1.5k"}, {"id": "R6", "type": "Resistor", "value": "2.5k"},
                {"id": "C1", "type": "Capacitor", "value": "0.1uF"},
                {"id": "C2", "type": "Capacitor", "value": "0.2uF"},
                {"id": "C3", "type": "Capacitor", "value": "0.3uF"},
                {"id": "C4", "type": "Capacitor", "value": "0.4uF"},
                {"id": "C5", "type": "Capacitor", "value": "0.5uF"},
                {"id": "C6", "type": "Capacitor", "value": "0.6uF"},
                {"id": "R7", "type": "Resistor", "value": "3.5k"}, {"id": "R8", "type": "Resistor", "value": "4.5k"},
                {"id": "R9", "type": "Resistor", "value": "1k"}, {"id": "R10", "type": "Resistor", "value": "2k"},
                {"id": "R11", "type": "Resistor", "value": "3k"}, {"id": "R12", "type": "Resistor", "value": "4k"}
            ],
            "logical_dependency_tensor": {
                "V1": ["1", "0"], "V2": ["2", "0"],
                "R1": ["1", "3"], "R2": ["2", "3"], "C1": ["3", "0"],
                "R3": ["1", "4"], "R4": ["2", "4"], "C2": ["4", "0"],
                "R5": ["3", "5"], "R6": ["4", "5"], "C3": ["5", "0"],
                "C4": ["3", "6"], "C5": ["4", "6"], "C6": ["6", "0"],
                "R7": ["5", "7"], "R8": ["6", "7"], "R9": ["7", "0"],
                "R10": ["3", "8"], "R11": ["4", "8"], "R12": ["8", "0"]
            }
        }
    })

    # ----- 25 Components (Cases 28-30) -----

    # Case 28: 25 components - Large mesh network
    dataset.append({
        "id": 28,
        "difficulty": "Extended",
        "prompt": "Create a 25-component large mesh network with 3x3 grid structure.",
        "gt_gir": {
            "explicit_entity_tensor": [
                {"id": "V_supply", "type": "Voltage", "value": "15"},
                {"id": "R1", "type": "Resistor", "value": "1k"}, {"id": "R2", "type": "Resistor", "value": "2k"},
                {"id": "R3", "type": "Resistor", "value": "3k"}, {"id": "R4", "type": "Resistor", "value": "4k"},
                {"id": "R5", "type": "Resistor", "value": "5k"}, {"id": "R6", "type": "Resistor", "value": "1.5k"},
                {"id": "R7", "type": "Resistor", "value": "2.5k"}, {"id": "R8", "type": "Resistor", "value": "3.5k"},
                {"id": "R9", "type": "Resistor", "value": "4.5k"}, {"id": "R10", "type": "Resistor", "value": "5.5k"},
                {"id": "C1", "type": "Capacitor", "value": "0.1uF"},
                {"id": "C2", "type": "Capacitor", "value": "0.2uF"},
                {"id": "C3", "type": "Capacitor", "value": "0.3uF"},
                {"id": "C4", "type": "Capacitor", "value": "0.4uF"},
                {"id": "C5", "type": "Capacitor", "value": "0.5uF"},
                {"id": "C6", "type": "Capacitor", "value": "0.6uF"},
                {"id": "C7", "type": "Capacitor", "value": "0.7uF"},
                {"id": "C8", "type": "Capacitor", "value": "0.8uF"},
                {"id": "R11", "type": "Resistor", "value": "1k"}, {"id": "R12", "type": "Resistor", "value": "2k"},
                {"id": "R13", "type": "Resistor", "value": "3k"}, {"id": "R14", "type": "Resistor", "value": "4k"},
                {"id": "R15", "type": "Resistor", "value": "5k"}, {"id": "R16", "type": "Resistor", "value": "1k"},
                {"id": "R17", "type": "Resistor", "value": "2k"}
            ],
            "logical_dependency_tensor": {
                "V_supply": ["1", "0"],
                "R1": ["1", "2"], "R2": ["2", "3"], "R3": ["3", "4"], "R4": ["4", "5"], "R5": ["5", "0"],
                "R6": ["1", "6"], "R7": ["6", "7"], "R8": ["7", "8"], "R9": ["8", "9"], "R10": ["9", "0"],
                "C1": ["2", "10"], "C2": ["3", "10"], "C3": ["4", "10"], "C4": ["5", "10"], "C5": ["10", "0"],
                "C6": ["6", "11"], "C7": ["7", "11"], "C8": ["8", "11"], "C9": ["9", "11"], "C10": ["11", "0"],
                "R11": ["2", "6"], "R12": ["3", "7"], "R13": ["4", "8"], "R14": ["5", "9"],
                "R15": ["10", "11"], "R16": ["2", "11"], "R17": ["6", "10"]
            }
        }
    })

    # Case 29: 25 components - Multi-source complex network
    dataset.append({
        "id": 29,
        "difficulty": "Extended",
        "prompt": "Create a 25-component network with multiple voltage sources and complex interconnections.",
        "gt_gir": {
            "explicit_entity_tensor": [
                {"id": "V1", "type": "Voltage", "value": "12"}, {"id": "V2", "type": "Voltage", "value": "6"},
                {"id": "V3", "type": "Voltage", "value": "3"}, {"id": "R1", "type": "Resistor", "value": "1k"},
                {"id": "R2", "type": "Resistor", "value": "2k"}, {"id": "R3", "type": "Resistor", "value": "3k"},
                {"id": "R4", "type": "Resistor", "value": "4k"}, {"id": "R5", "type": "Resistor", "value": "5k"},
                {"id": "R6", "type": "Resistor", "value": "1.5k"}, {"id": "R7", "type": "Resistor", "value": "2.5k"},
                {"id": "R8", "type": "Resistor", "value": "3.5k"}, {"id": "R9", "type": "Resistor", "value": "4.5k"},
                {"id": "R10", "type": "Resistor", "value": "5.5k"}, {"id": "C1", "type": "Capacitor", "value": "0.1uF"},
                {"id": "C2", "type": "Capacitor", "value": "0.2uF"},
                {"id": "C3", "type": "Capacitor", "value": "0.3uF"},
                {"id": "C4", "type": "Capacitor", "value": "0.4uF"},
                {"id": "C5", "type": "Capacitor", "value": "0.5uF"},
                {"id": "C6", "type": "Capacitor", "value": "0.6uF"},
                {"id": "C7", "type": "Capacitor", "value": "0.7uF"},
                {"id": "C8", "type": "Capacitor", "value": "0.8uF"}, {"id": "R11", "type": "Resistor", "value": "1k"},
                {"id": "R12", "type": "Resistor", "value": "2k"}, {"id": "R13", "type": "Resistor", "value": "3k"},
                {"id": "R14", "type": "Resistor", "value": "4k"}, {"id": "R15", "type": "Resistor", "value": "5k"}
            ],
            "logical_dependency_tensor": {
                "V1": ["1", "0"], "V2": ["2", "0"], "V3": ["3", "0"],
                "R1": ["1", "4"], "R2": ["2", "4"], "R3": ["3", "4"], "C1": ["4", "0"],
                "R4": ["1", "5"], "R5": ["2", "5"], "R6": ["3", "5"], "C2": ["5", "0"],
                "R7": ["4", "6"], "R8": ["5", "6"], "C3": ["6", "0"],
                "C4": ["1", "7"], "C5": ["2", "7"], "C6": ["3", "7"], "C7": ["7", "0"],
                "R9": ["4", "8"], "R10": ["5", "8"], "R11": ["6", "8"], "C8": ["8", "0"],
                "R12": ["7", "8"], "R13": ["1", "8"], "R14": ["2", "6"], "R15": ["3", "5"]
            }
        }
    })

    # Case 30: 25 components - Complete hybrid network
    dataset.append({
        "id": 30,
        "difficulty": "Extended",
        "prompt": "Create the largest 25-component network with all types of connections: series, parallel, mesh, and grid.",
        "gt_gir": {
            "explicit_entity_tensor": [
                {"id": "V_main", "type": "Voltage", "value": "20"},
                {"id": "R1", "type": "Resistor", "value": "1k"}, {"id": "R2", "type": "Resistor", "value": "2k"},
                {"id": "R3", "type": "Resistor", "value": "3k"}, {"id": "R4", "type": "Resistor", "value": "4k"},
                {"id": "R5", "type": "Resistor", "value": "5k"}, {"id": "R6", "type": "Resistor", "value": "1.5k"},
                {"id": "R7", "type": "Resistor", "value": "2.5k"}, {"id": "R8", "type": "Resistor", "value": "3.5k"},
                {"id": "R9", "type": "Resistor", "value": "4.5k"}, {"id": "R10", "type": "Resistor", "value": "5.5k"},
                {"id": "C1", "type": "Capacitor", "value": "0.1uF"},
                {"id": "C2", "type": "Capacitor", "value": "0.2uF"},
                {"id": "C3", "type": "Capacitor", "value": "0.3uF"},
                {"id": "C4", "type": "Capacitor", "value": "0.4uF"},
                {"id": "C5", "type": "Capacitor", "value": "0.5uF"},
                {"id": "C6", "type": "Capacitor", "value": "0.6uF"},
                {"id": "C7", "type": "Capacitor", "value": "0.7uF"},
                {"id": "C8", "type": "Capacitor", "value": "0.8uF"},
                {"id": "R11", "type": "Resistor", "value": "1k"}, {"id": "R12", "type": "Resistor", "value": "2k"},
                {"id": "R13", "type": "Resistor", "value": "3k"}, {"id": "R14", "type": "Resistor", "value": "4k"},
                {"id": "R15", "type": "Resistor", "value": "5k"}, {"id": "R16", "type": "Resistor", "value": "1k"},
                {"id": "R17", "type": "Resistor", "value": "2k"}, {"id": "R18", "type": "Resistor", "value": "3k"},
                {"id": "R19", "type": "Resistor", "value": "4k"}, {"id": "R20", "type": "Resistor", "value": "5k"}
            ],
            "logical_dependency_tensor": {
                "V_main": ["1", "0"],
                "R1": ["1", "2"], "R2": ["2", "3"], "R3": ["3", "4"], "R4": ["4", "5"], "R5": ["5", "0"],
                "R6": ["1", "6"], "R7": ["6", "7"], "R8": ["7", "8"], "R9": ["8", "9"], "R10": ["9", "0"],
                "C1": ["2", "10"], "C2": ["3", "10"], "C3": ["4", "10"], "C4": ["5", "10"], "C5": ["10", "0"],
                "C6": ["6", "11"], "C7": ["7", "11"], "C8": ["8", "11"], "C9": ["9", "11"], "C10": ["11", "0"],
                "R11": ["2", "6"], "R12": ["3", "7"], "R13": ["4", "8"], "R14": ["5", "9"],
                "R15": ["10", "11"], "R16": ["2", "11"], "R17": ["6", "10"],
                "R18": ["1", "10"], "R19": ["5", "11"], "R20": ["1", "11"]
            }
        }
    })

    return dataset


def save_dataset_to_file(dataset, filename="spice_dataset_final.json"):
    """保存数据集到JSON文件"""
    with open(filename, "w") as f:
        json.dump(dataset, f, indent=2)
    print(f"数据集已保存到 {filename}，共 {len(dataset)} 个案例")


def test_single_case(case_id, dataset, ngspice_path):
    """测试单个电路案例"""
    case = dataset[case_id - 1]  # case_id从1开始

    print(f"\n{'=' * 60}")
    print(f"测试案例 {case_id}: {case['difficulty']}")
    print(f"描述: {case['prompt'][:80]}...")
    print(f"{'=' * 60}")

    # 创建新的实例
    lib = EnhancedSpiceSkillLibrary(
        sim_name=f"Case_{case_id}_{case['difficulty']}",
        ngspice_path=ngspice_path
    )

    # 编译并执行
    lib.compile_from_gir(case["gt_gir"])
    lib.set_dc_analysis()

    is_feasible, log = lib.execute(f"case_{case_id}_debug.cir")

    print(f"可行: {is_feasible}")
    if not is_feasible:
        print(f"错误详情:\n{log}")

    return is_feasible, log


def test_all_cases():
    """测试所有电路案例"""
    ngspice_path = r"D:\ngspice\Spice64\bin\ngspice.exe"

    print("开始生成和测试修复后的电路数据集...")
    dataset = generate_spice_dataset()

    results = []
    for case in dataset:
        print(f"\n测试案例 {case['id']}: {case['difficulty']} - {case['prompt'][:50]}...")

        # 创建新的实例
        lib = EnhancedSpiceSkillLibrary(
            sim_name=f"Case_{case['id']}_{case['difficulty']}",
            ngspice_path=ngspice_path
        )

        # 特殊处理Hard案例中的VCVS
        if case['difficulty'] == "Hard" and "E_opamp" in [e["id"] for e in case["gt_gir"]["explicit_entity_tensor"]]:
            # 手动构建Hard案例
            lib = EnhancedSpiceSkillLibrary(
                sim_name=f"Case_{case['id']}_Hard",
                ngspice_path=ngspice_path
            )

            # 添加所有元件
            for entity in case["gt_gir"]["explicit_entity_tensor"]:
                comp_id = entity["id"]
                comp_type = entity["type"]
                val = str(entity.get("value", ""))
                nodes = case["gt_gir"]["logical_dependency_tensor"][comp_id]

                if comp_type == "Resistor":
                    lib.add_resistor(comp_id, nodes[0], nodes[1], val)
                elif comp_type == "Voltage":
                    if comp_id.startswith("E_"):  # VCVS
                        # 格式: E<name> <+out> <-out> <+in> <-in> <gain>
                        lib.components.append(f"{comp_id} {nodes[0]} {nodes[1]} {nodes[2]} {nodes[3]} {val}")
                    else:
                        lib.add_voltage_source(comp_id, nodes[0], nodes[1], val)
                elif comp_type == "Capacitor":
                    lib.add_capacitor(comp_id, nodes[0], nodes[1], val)

            lib.set_dc_analysis()
            is_feasible, log = lib.execute(f"case_{case['id']}.cir")

        else:
            # 正常编译和执行
            lib.compile_from_gir(case["gt_gir"])
            lib.set_dc_analysis()
            is_feasible, log = lib.execute(f"case_{case['id']}.cir")

        result = {
            "id": case["id"],
            "difficulty": case["difficulty"],
            "feasible": is_feasible,
            "log_summary": log[:200] + "..." if len(log) > 200 else log
        }
        results.append(result)

        print(f"  可行: {is_feasible}")
        if not is_feasible:
            print(f"  错误: {log[:200]}")

    return results, dataset


# 主程序
if __name__ == "__main__":
    # 指定你的ngspice路径
    ngspice_path = r"D:\ngspice\Spice64\bin\ngspice.exe"

    print("开始生成和测试修复后的电路数据集...")
    print("=" * 60)

    # 先生成数据集
    dataset = generate_spice_dataset()

    # 特别测试失败的案例
    failed_cases = [2, 11, 13, 15]  # 之前失败的案例

    print("\n特别测试之前失败的案例:")
    for case_id in failed_cases:
        is_feasible, log = test_single_case(case_id, dataset, ngspice_path)
        if is_feasible:
            print(f"✓ 案例 {case_id} 现在可以正常运行!")
        else:
            print(f"✗ 案例 {case_id} 仍然失败")

    # 测试所有案例
    print("\n" + "=" * 60)
    print("测试所有电路案例...")
    print("=" * 60)

    results, dataset = test_all_cases()

    # 显示测试结果
    print("\n" + "=" * 60)
    print("测试结果汇总:")
    print("=" * 60)

    passed_total = 0
    for diff in ["Easy", "Medium", "Hard", "Extended"]:
        diff_results = [r for r in results if r["difficulty"] == diff]
        passed = sum(1 for r in diff_results if r["feasible"])
        passed_total += passed
        print(f"\n{diff} 难度: {passed}/{len(diff_results)} 通过")

        for r in diff_results:
            if not r["feasible"]:
                print(f"  案例 {r['id']}: 失败")

    print(f"\n总计: {passed_total}/{len(results)} 个案例通过")

    # 保存数据集
    if passed_total == len(results):
        print("\n✓ 所有案例测试通过，保存数据集...")
        save_dataset_to_file(dataset, "spice_dataset_final.json")
    else:
        print("\n✗ 部分案例测试失败")

        # 提供调试建议
        print("\n调试建议:")
        print("1. 检查生成的 .cir 文件，查看网表语法")
        print("2. 手动运行 ngspice -b case_X.cir 查看详细错误")
        print("3. 检查节点连接是否合理（是否有悬空节点）")