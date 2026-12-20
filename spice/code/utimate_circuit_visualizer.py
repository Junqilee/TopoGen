# ultimate_circuit_visualizer.py
"""
2026.3.28：画出每个cir对应的电路图（未跑通）

"""
import os
import re
import numpy as np
import networkx as nx
import schemdraw
import schemdraw.elements as elm
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any, Set
from dataclasses import dataclass
from enum import Enum
import random
import matplotlib.pyplot as plt

# 确保CurrentSource可用
try:
    from schemdraw.elements.source import CurrentSource
except ImportError:
    # 定义备用CurrentSource
    class CurrentSource(elm.Element):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.segments.append(elm.Segment([(0, 0), (1, 0)], arrow='->'))


class ComponentType(Enum):
    """元件类型枚举"""
    RESISTOR = 'R'
    CAPACITOR = 'C'
    INDUCTOR = 'L'
    VOLTAGE_SOURCE = 'V'
    CURRENT_SOURCE = 'I'
    DIODE = 'D'
    BJT = 'Q'
    MOSFET = 'M'
    SUB_CIRCUIT = 'X'
    UNKNOWN = 'U'

    @classmethod
    def from_char(cls, char: str) -> 'ComponentType':
        char_upper = char.upper()
        for component_type in cls:
            if component_type.value == char_upper:
                return component_type
        return cls.UNKNOWN


@dataclass
class CircuitComponent:
    """电路元件"""
    name: str
    component_type: ComponentType
    value: str
    node1: str
    node2: str
    node3: Optional[str] = None  # 用于三端元件（如晶体管）
    params: Optional[dict] = None

    def __post_init__(self):
        if self.params is None:
            self.params = {}


@dataclass
class CircuitNode:
    """电路节点"""
    name: str
    position: Optional[Tuple[float, float]] = None
    connected_components: List[CircuitComponent] = None

    def __post_init__(self):
        if self.connected_components is None:
            self.connected_components = []


class SmartCircuitVisualizer:
    """智能电路图生成器，支持自动布局、颜色区分、闭环绘制"""

    def __init__(self, base_dir: str = "."):
        self.base_dir = Path(base_dir)
        self.source_dir = self.base_dir / "spice_source_cir_files"
        self.output_base = self.base_dir / "data" / "spice"

        # 验证目录存在
        if not self.source_dir.exists():
            raise FileNotFoundError(f"源目录不存在: {self.source_dir}")

        # 创建输出目录结构
        self.output_base.mkdir(parents=True, exist_ok=True)

        # 颜色映射：不同元件类型使用不同颜色
        self.color_map = {
            ComponentType.RESISTOR: '#FF5733',  # 橙色
            ComponentType.CAPACITOR: '#33FF57',  # 绿色
            ComponentType.INDUCTOR: '#3357FF',  # 蓝色
            ComponentType.VOLTAGE_SOURCE: '#FF33F5',  # 粉色
            ComponentType.CURRENT_SOURCE: '#F5FF33',  # 黄色
            ComponentType.DIODE: '#FF3333',  # 红色
            ComponentType.BJT: '#33FFF5',  # 青色
            ComponentType.MOSFET: '#8A33FF',  # 紫色
            ComponentType.SUB_CIRCUIT: '#555555',  # 灰色
            ComponentType.UNKNOWN: '#AAAAAA'  # 浅灰
        }

        # 元件形状映射
        self.shape_map = {
            ComponentType.RESISTOR: elm.Resistor,
            ComponentType.CAPACITOR: elm.Capacitor,
            ComponentType.INDUCTOR: elm.Inductor,
            ComponentType.VOLTAGE_SOURCE: elm.SOURCE,  # 修复：使用SOURCE而不是Vdd
            ComponentType.CURRENT_SOURCE: elm.CurrentSource,  # 修复：使用CurrentSource
            ComponentType.DIODE: elm.Diode,  # 修复：拼写错误
            ComponentType.BJT: elm.Bjt,  # 注意：schemdraw中是Bjt而不是BJT
            ComponentType.MOSFET: elm.Mosfet,  # 注意：schemdraw中是Mosfet而不是MOSFET
            ComponentType.SUB_CIRCUIT: elm.Box,
            ComponentType.UNKNOWN: elm.Rect
        }

        # 图结构用于自动布局
        self.graph = nx.Graph()
        self.node_positions = {}
        self.components = []
        self.nodes = {}

    def parse_cir_file(self, file_path: Path) -> Tuple[List[CircuitComponent], Dict[str, CircuitNode]]:
        """解析CIR文件，提取元件和节点信息"""
        components = []
        nodes = {}

        with open(file_path, 'r') as f:
            lines = f.readlines()

        # 简单解析：假设元件行格式为 ".Rxxx value node1 node2" 或 ".Vxxx value node1 node2 node3"
        for line in lines:
            line = line.strip()
            if line.startswith('.R'):
                # 电阻
                parts = re.split(r'\s+', line)
                if len(parts) >= 4:  # 确保有足够的部件
                    name = parts[0][1:]  # 去掉点号
                    value = parts[1]
                    node1 = parts[2]
                    node2 = parts[3]
                    component = CircuitComponent(
                        name=name,
                        component_type=ComponentType.RESISTOR,
                        value=value,
                        node1=node1,
                        node2=node2
                    )
                    components.append(component)

                    # 更新节点
                    for node in [node1, node2]:
                        if node not in nodes:
                            nodes[node] = CircuitNode(name=node)
                        nodes[node].connected_components.append(component)

            elif line.startswith('.V'):
                # 电压源
                parts = re.split(r'\s+', line)
                if len(parts) >= 4:
                    name = parts[0][1:]
                    value = parts[1]
                    node1 = parts[2]
                    node2 = parts[3]
                    component = CircuitComponent(
                        name=name,
                        component_type=ComponentType.VOLTAGE_SOURCE,
                        value=value,
                        node1=node1,
                        node2=node2
                    )
                    components.append(component)

                    # 更新节点
                    for node in [node1, node2]:
                        if node not in nodes:
                            nodes[node] = CircuitNode(name=node)
                        nodes[node].connected_components.append(component)

            elif line.startswith('.I'):
                # 电流源
                parts = re.split(r'\s+', line)
                if len(parts) >= 4:
                    name = parts[0][1:]
                    value = parts[1]
                    node1 = parts[2]
                    node2 = parts[3]
                    component = CircuitComponent(
                        name=name,
                        component_type=ComponentType.CURRENT_SOURCE,
                        value=value,
                        node1=node1,
                        node2=node2
                    )
                    components.append(component)

                    # 更新节点
                    for node in [node1, node2]:
                        if node not in nodes:
                            nodes[node] = CircuitNode(name=node)
                        nodes[node].connected_components.append(component)

            elif line.startswith('.C'):
                # 电容
                parts = re.split(r'\s+', line)
                if len(parts) >= 4:
                    name = parts[0][1:]
                    value = parts[1]
                    node1 = parts[2]
                    node2 = parts[3]
                    component = CircuitComponent(
                        name=name,
                        component_type=ComponentType.CAPACITOR,
                        value=value,
                        node1=node1,
                        node2=node2
                    )
                    components.append(component)

                    # 更新节点
                    for node in [node1, node2]:
                        if node not in nodes:
                            nodes[node] = CircuitNode(name=node)
                        nodes[node].connected_components.append(component)

            elif line.startswith('.L'):
                # 电感
                parts = re.split(r'\s+', line)
                if len(parts) >= 4:
                    name = parts[0][1:]
                    value = parts[1]
                    node1 = parts[2]
                    node2 = parts[3]
                    component = CircuitComponent(
                        name=name,
                        component_type=ComponentType.INDUCTOR,
                        value=value,
                        node1=node1,
                        node2=node2
                    )
                    components.append(component)

                    # 更新节点
                    for node in [node1, node2]:
                        if node not in nodes:
                            nodes[node] = CircuitNode(name=node)
                        nodes[node].connected_components.append(component)

            elif line.startswith('.Q'):
                # BJT晶体管
                parts = re.split(r'\s+', line)
                if len(parts) >= 5:
                    name = parts[0][1:]
                    value = parts[1]
                    node1 = parts[2]  # 基极
                    node2 = parts[3]  # 发射极
                    node3 = parts[4]  # 集电极
                    component = CircuitComponent(
                        name=name,
                        component_type=ComponentType.BJT,
                        value=value,
                        node1=node1,
                        node2=node2,
                        node3=node3
                    )
                    components.append(component)

                    # 更新节点
                    for node in [node1, node2, node3]:
                        if node not in nodes:
                            nodes[node] = CircuitNode(name=node)
                        nodes[node].connected_components.append(component)

            elif line.startswith('.M'):
                # MOSFET
                parts = re.split(r'\s+', line)
                if len(parts) >= 5:
                    name = parts[0][1:]
                    value = parts[1]
                    node1 = parts[2]  # 栅极
                    node2 = parts[3]  # 源极
                    node3 = parts[4]  # 漏极
                    component = CircuitComponent(
                        name=name,
                        component_type=ComponentType.MOSFET,
                        value=value,
                        node1=node1,
                        node2=node2,
                        node3=node3
                    )
                    components.append(component)

                    # 更新节点
                    for node in [node1, node2, node3]:
                        if node not in nodes:
                            nodes[node] = CircuitNode(name=node)
                        nodes[node].connected_components.append(component)

        return components, nodes

    def calculate_layout(self, nodes: Dict[str, CircuitNode], components: List[CircuitComponent]):
        """使用图论算法自动排列元件位置，避免重叠"""
        self.graph.clear()
        self.node_positions.clear()

        # 添加所有节点到图中
        for node_name, node in nodes.items():
            self.graph.add_node(node_name)

        # 添加边（元件连接）
        for component in components:
            if component.node2:  # 两端口元件
                self.graph.add_edge(component.node1, component.node2)
            if component.node3:  # 三端口元件
                self.graph.add_edge(component.node1, component.node3)
                self.graph.add_edge(component.node2, component.node3)

        # 使用spring_layout计算节点位置
        pos = nx.spring_layout(self.graph, seed=42, k=2.0, iterations=100)
        self.node_positions = pos

        # 调整位置，使电路更紧凑
        for node_name, (x, y) in pos.items():
            # 缩放坐标
            x = x * 300
            y = y * 300
            self.node_positions[node_name] = (x, y)

        # 更新节点的position属性
        for node_name, (x, y) in self.node_positions.items():
            if node_name in nodes:
                nodes[node_name].position = (x, y)

    def draw_circuit(self, components: List[CircuitComponent], nodes: Dict[str, CircuitNode], output_path: Path):
        """绘制电路图，使用智能布局和颜色区分"""
        # 创建新的schemdraw绘图
        with schemdraw.Drawing() as d:
            d.config(fontsize=14, unit=1.0)

            # 存储已绘制的元件
            drawn_components = set()
            # 存储元件的坐标
            component_coords = {}

            # 首先绘制所有节点和连接线
            for component in components:
                if component in drawn_components:
                    continue

                # 获取元件的两个端口坐标
                if component.node1 not in nodes or component.node2 not in nodes:
                    continue

                node1_pos = nodes[component.node1].position
                node2_pos = nodes[component.node2].position

                # 如果是电压源，需要调整方向使其正极为上
                if component.component_type == ComponentType.VOLTAGE_SOURCE:
                    # 确保正极在上
                    if node1_pos[1] < node2_pos[1]:
                        node1_pos, node2_pos = node2_pos, node1_pos
                        # 注意：这里不要交换node1和node2，因为会影响元件方向

                # 绘制连接线（从node1到node2）
                d += elm.Line().at(node1_pos).to(node2_pos).color('#CCCCCC').linewidth(1)

                # 绘制元件
                elem_class = self.shape_map.get(component.component_type, elm.Resistor)
                elem = elem_class().at(node1_pos).to(node2_pos)

                # 设置颜色和标签
                color = self.color_map.get(component.component_type, '#AAAAAA')
                elem.color(color).label(f"{component.name}\n{component.value}", loc='top')

                # 添加到绘图
                d += elem
                drawn_components.add(component)
                component_coords[component] = (node1_pos, node2_pos)

            # 处理三端元件（如晶体管）
            for component in components:
                if component.node3 and component not in drawn_components:
                    # 获取三个端口的坐标
                    if (component.node1 not in nodes or
                            component.node2 not in nodes or
                            component.node3 not in nodes):
                        continue

                    node1_pos = nodes[component.node1].position
                    node2_pos = nodes[component.node2].position
                    node3_pos = nodes[component.node3].position

                    # 绘制连接线
                    d += elm.Line().at(node1_pos).to(node2_pos).color('#CCCCCC').linewidth(1)
                    d += elm.Line().at(node2_pos).to(node3_pos).color('#CCCCCC').linewidth(1)
                    d += elm.Line().at(node3_pos).to(node1_pos).color('#CCCCCC').linewidth(1)

                    # 绘制元件
                    elem_class = self.shape_map.get(component.component_type, elm.Bjt)
                    elem = elem_class().at(node2_pos).to(node3_pos)  # 调整位置以适应

                    # 设置颜色和标签
                    color = self.color_map.get(component.component_type, '#AAAAAA')
                    elem.color(color).label(f"{component.name}\n{component.value}", loc='top')

                    # 添加到绘图
                    d += elem
                    drawn_components.add(component)
                    component_coords[component] = (node1_pos, node2_pos, node3_pos)

            # 确保所有节点都被连接（闭环）
            # 检查是否有孤立节点
            isolated_nodes = [node_name for node_name, node in nodes.items() if len(node.connected_components) == 0]
            for node_name in isolated_nodes:
                # 随机选择一个其他节点连接
                other_nodes = [n for n in nodes if n != node_name and len(nodes[n].connected_components) > 0]
                if other_nodes:
                    other_node = random.choice(other_nodes)
                    other_pos = nodes[other_node].position
                    current_pos = nodes[node_name].position
                    d += elm.Line().at(current_pos).to(other_pos).color('#CCCCCC').linewidth(1)

            # 保存图像
            d.save(str(output_path))

    def process_case(self, case_num: int):
        """处理单个案例"""
        case_name = f"case_{case_num}.cir"
        input_path = self.source_dir / case_name
        output_dir = self.output_base / f"test{case_num}"
        output_path = output_dir / "circuit.jpg"

        # 创建输出目录
        output_dir.mkdir(parents=True, exist_ok=True)

        try:
            print(f"处理案例 {case_num}: {case_name}")

            # 解析CIR文件
            components, nodes = self.parse_cir_file(input_path)
            print(f"  找到 {len(components)} 个元件")

            # 计算布局
            self.calculate_layout(nodes, components)

            # 绘制电路图
            self.draw_circuit(components, nodes, output_path)

            print(f"  ✅ 电路图生成成功: {output_path}")
            return True

        except FileNotFoundError:
            print(f"  ❌ 文件不存在: {input_path}")
            return False
        except Exception as e:
            print(f"  ❌ 电路图生成失败: {str(e)}")
            import traceback
            traceback.print_exc()
            return False

    def batch_process(self, start_case: int = 1, end_case: int = 15):
        """批量处理所有案例"""
        success_count = 0
        for case_num in range(start_case, end_case + 1):
            if self.process_case(case_num):
                success_count += 1

        print(f"批量处理完成！成功处理 {success_count}/{end_case - start_case + 1} 个案例")
        return success_count


if __name__ == "__main__":
    try:
        # 修改基础目录路径
        base_dir = Path(__file__).parent.parent
        visualizer = SmartCircuitVisualizer(str(base_dir))
        visualizer.batch_process(1, 15)
    except Exception as e:
        print(f"❌ 程序执行失败: {str(e)}")
        import traceback

        traceback.print_exc()