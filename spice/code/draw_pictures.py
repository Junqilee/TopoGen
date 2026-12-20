"""
2026.3.28： 使用 PIL 画出 spice 图片，并保存为jpg文件。然而还有一些问题没有解决（比如有电子器件缺少节点和连线）

"""

import os
import re
from PIL import Image, ImageDraw, ImageFont

# =========================
# 配置路径
# =========================
INPUT_DIR = "./spice_source_cir_files"
OUTPUT_DIR = "./data/spice"


# =========================
# 解析 .cir 文件
# =========================
def parse_cir(file_path):
    components = []

    with open(file_path, 'r') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('*') or line.startswith('.'):
                continue

            tokens = line.split()
            name = tokens[0]
            n1, n2 = tokens[1], tokens[2]
            value = tokens[-1]

            components.append({
                "name": name,
                "type": name[0].upper(),  # R, C, V
                "n1": n1,
                "n2": n2,
                "value": value
            })

    return components


# =========================
# 构建拓扑（主干 + 分支）
# =========================
def build_topology(components):
    # 找电源
    voltage = next((c for c in components if c["type"] == "V"), None)

    # 主干：按节点顺序简单排序（适用于 ladder）
    resistors = [c for c in components if c["type"] == "R"]
    capacitors = [c for c in components if c["type"] == "C"]

    # 简单按 n1 排序（假设递进结构）
    resistors.sort(key=lambda x: int(x["n1"]))

    return voltage, resistors, capacitors


# =========================
# 生成 ASCII 图
# =========================
def generate_ascii(voltage, resistors, capacitors):
    lines = []

    # 电源
    lines.append(f"        {voltage['name']} ({voltage['value']})")
    lines.append(f"  {voltage['n1']} o======== + ")
    lines.append("               |")
    lines.append("               |")

    current_node = voltage["n1"]

    for r in resistors:
        next_node = r["n2"]

        # 电阻块
        lines.append("        +-------------+")
        lines.append(f"        |    {r['name']}      |")
        lines.append(f"        |    {r['value']}      |")
        lines.append("        +-------------+")
        lines.append("               |")
        lines.append("               |")

        # 节点
        lines.append(f"  {next_node} o----------+-----------o")

        # 找对应电容（对地）
        for c in capacitors:
            if c["n1"] == next_node and c["n2"] == "0":
                lines.append("               |           ")
                lines.append("               |           ")
                lines.append("        +-------------+    ")
                lines.append(f"        |    {c['name']}      |")
                lines.append(f"        |   {c['value']}     |")
                lines.append("        +-------------+    ")
                lines.append("               |           ")
                lines.append("               |           ")
                lines.append("              GND (0)      ")

        lines.append("")

    return "\n".join(lines)


# =========================
# ASCII 转图片
# =========================
def ascii_to_image(text, output_path):
    font_size = 16
    try:
        font = ImageFont.truetype("cour.ttf", font_size)
    except:
        font = ImageFont.load_default()

    lines = text.split("\n")
    width = max([len(line) for line in lines]) * font_size // 2
    height = len(lines) * (font_size + 4)

    image = Image.new("RGB", (width + 80, height + 30), "white")
    draw = ImageDraw.Draw(image)

    y = 10
    for line in lines:
        draw.text((10, y), line, fill="black", font=font)
        y += font_size + 4

    image.save(output_path)


# =========================
# 主流程
# =========================
def main():
    cir_files = sorted([f for f in os.listdir(INPUT_DIR) if f.endswith(".cir")])

    for idx, file_name in enumerate(cir_files, start=1):
        case_id = int(file_name.split('_')[-1].split('.')[0])
        if case_id <=17:
            continue
        file_path = os.path.join(INPUT_DIR, file_name)

        # 解析
        components = parse_cir(file_path)
        voltage, resistors, capacitors = build_topology(components)

        # 生成 ASCII
        ascii_art = generate_ascii(voltage, resistors, capacitors)

        # 输出目录
        out_dir = os.path.join(OUTPUT_DIR, f"test{case_id}")
        os.makedirs(out_dir, exist_ok=True)

        output_path = os.path.join(out_dir, "picture.jpg")

        # 转图片
        ascii_to_image(ascii_art, output_path)

        print(f"[✓] {file_name} -> {output_path}")


if __name__ == "__main__":
    main()