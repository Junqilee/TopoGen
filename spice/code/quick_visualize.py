# quick_visualize.py
import os
from pathlib import Path
import schemdraw
import schemdraw.elements as elm
import re


def quick_batch_visualize():
    """快速批量可视化函数"""

    # 配置路径
    source_dir = Path("spice_source_cir_files")
    output_base = Path("data/spice")

    # 确保输出目录存在
    output_base.mkdir(parents=True, exist_ok=True)

    # 获取所有.cir文件
    cir_files = sorted(source_dir.glob("case_*.cir"))

    print(f"找到 {len(cir_files)} 个电路文件")

    for cir_file in cir_files:
        # 解析案例编号
        match = re.search(r'case_(\d+)', cir_file.name)
        if not match:
            continue

        case_num = int(match.group(1))
        test_dir = output_base / f"test{case_num}"
        test_dir.mkdir(exist_ok=True)

        output_path = test_dir / "circuit.jpg"

        print(f"\n处理: {cir_file.name} → test{case_num}")

        try:
            # 读取网表
            with open(cir_file, 'r') as f:
                content = f.read()

            # 创建电路图
            d = schemdraw.Drawing()

            # 提取元件
            pattern = r'^([RLCVDIQM][\w]+)\s+(\S+)\s+(\S+)\s+(\S+)'
            elements = []

            for match in re.finditer(pattern, content, re.MULTILINE | re.IGNORECASE):
                comp_type = match.group(1)[0].upper()

                if comp_type == 'R':
                    d += elm.Resistor()
                elif comp_type == 'C':
                    d += elm.Capacitor()
                elif comp_type == 'L':
                    d += elm.Inductor()
                elif comp_type == 'V':
                    d += elm.SourceV()
                elif comp_type == 'D':
                    d += elm.Diode()
                elif comp_type == 'Q':
                    d += elm.BjtNpn()
                elif comp_type == 'M':
                    d += elm.Mosfet()

                d += elm.Line().down()

            # 保存
            d.save(str(output_path))
            print(f"  ✅ 保存到: {output_path}")

        except Exception as e:
            print(f"  ❌ 错误: {e}")

    print("\n" + "=" * 50)
    print("批量处理完成!")

    # 显示生成的目录结构
    print("\n生成的目录结构:")
    for test_dir in sorted(output_base.glob("test*")):
        jpg_file = test_dir / "circuit.jpg"
        if jpg_file.exists():
            print(f"  {test_dir.name}/circuit.jpg")


if __name__ == "__main__":
    # 检查必要包
    try:
        import schemdraw
    except ImportError:
        print("请先安装schemdraw: pip install schemdraw")
        exit(1)

    quick_batch_visualize()