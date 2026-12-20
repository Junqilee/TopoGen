import matplotlib.pyplot as plt
import numpy as np
import tikzplotlib


def draw_circuit_case1():
    fig, ax = plt.subplots(figsize=(8, 6))
    ax.set_xlim(0, 8)
    ax.set_ylim(0, 6)
    ax.axis('off')

    # 绘制节点
    nodes = {
        '1': (2, 5),
        '0': (2, 1),
        '2': (4, 3)
    }

    for node, pos in nodes.items():
        circle = plt.Circle(pos, 0.2, fill=False, edgecolor='black', linewidth=2)
        ax.add_patch(circle)
        ax.text(pos[0], pos[1], node, ha='center', va='center', fontsize=12)

    # 绘制电压源 V1
    ax.plot([nodes['1'][0], nodes['1'][0]], [nodes['1'][1], nodes['0'][1]], 'k-', linewidth=2)
    ax.text(nodes['1'][0], (nodes['1'][1] + nodes['0'][1]) / 2, 'V1', ha='right', va='center', fontsize=12)

    # 绘制电阻 R1
    ax.plot([nodes['1'][0], nodes['2'][0]], [nodes['1'][1], nodes['2'][1]], 'k-', linewidth=2)
    mid_x = (nodes['1'][0] + nodes['2'][0]) / 2
    mid_y = (nodes['1'][1] + nodes['2'][1]) / 2
    ax.text(mid_x, mid_y, 'R1 2k', ha='center', va='center', fontsize=12)

    # 绘制电阻 R2
    ax.plot([nodes['2'][0], nodes['0'][0]], [nodes['2'][1], nodes['0'][1]], 'k-', linewidth=2)
    mid_x = (nodes['2'][0] + nodes['0'][0]) / 2
    mid_y = (nodes['2'][1] + nodes['0'][1]) / 2
    ax.text(mid_x, mid_y, 'R2 3k', ha='center', va='center', fontsize=12)

    # 绘制接地符号
    ax.plot([nodes['0'][0], nodes['0'][0]], [nodes['0'][1] - 0.5, nodes['0'][1]], 'k-', linewidth=2)
    ax.plot([nodes['0'][0] - 0.1, nodes['0'][0] + 0.1], [nodes['0'][1] - 0.5, nodes['0'][1] - 0.5], 'k-', linewidth=2)
    ax.plot([nodes['0'][0] - 0.2, nodes['0'][0] + 0.2], [nodes['0'][1] - 1.0, nodes['0'][1] - 1.0], 'k-', linewidth=2)

    # 绘制电源符号
    ax.plot([nodes['1'][0] - 0.2, nodes['1'][0] + 0.2], [nodes['1'][1] + 0.2, nodes['1'][1] - 0.2], 'k-', linewidth=2)
    ax.plot([nodes['1'][0] - 0.2, nodes['1'][0] + 0.2], [nodes['1'][1] - 0.2, nodes['1'][1] + 0.2], 'k-', linewidth=2)

    plt.title('Case 1: Simple Voltage Divider Circuit', fontsize=14)
    plt.tight_layout()

    # 保存为 JPG
    plt.savefig('case_1_simple_voltage_divider.jpg', dpi=300, bbox_inches='tight')
    print("Case 1 JPG generated: case_1_simple_voltage_divider.jpg")

    # 可选：保存为 TikZ 代码（用于 LaTeX 或其他绘图工具）
    tikzplotlib.save('case_1_simple_voltage_divider.tex')
    print("Case 1 TikZ code generated: case_1_simple_voltage_divider.tex")


if __name__ == "__main__":
    draw_circuit_case1()