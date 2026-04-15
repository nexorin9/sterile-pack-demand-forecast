"""
打印机回执格式化模块
生成适合热敏打印机（80mm宽）的回执文本格式
"""

from typing import List, Dict
from .forecast_engine import DemandPrediction


def format_receipt(
    date: str,
    predictions: List[DemandPrediction],
    department_stats: Dict[str, Dict[str, float]]
) -> str:
    """
    生成热敏打印机回执文本

    Args:
        date: 预测日期（YYYY-MM-DD格式）
        predictions: 预测结果列表
        department_stats: 按科室汇总的统计数据，格式：
            {科室名: {'total': 总预测量, 'package_count': 包类型数, 'warning': 是否预警}}

    Returns:
        str: 80mm宽热敏打印机回执文本（每行40字符）
    """
    # 80mm热敏打印机通常每行40个字符（中文全角字符按2宽度计算）
    WIDTH = 40
    DIVIDER = "=" * WIDTH
    THIN_DIVIDER = "-" * WIDTH

    def center_text(text: str, width: int = WIDTH) -> str:
        """居中显示文本（中文按双宽处理）"""
        # 计算文本显示宽度（中文2宽度，ASCII 1宽度）
        display_width = 0
        for ch in text:
            display_width += 2 if ord(ch) > 127 else 1
        padding = (width - display_width) // 2
        return " " * padding + text

    def left_align(text: str, width: int = WIDTH) -> str:
        """左对齐文本，超长截断"""
        display_width = 0
        result = []
        for ch in text:
            dw = 2 if ord(ch) > 127 else 1
            if display_width + dw > width:
                break
            result.append(ch)
            display_width += dw
        return "".join(result).ljust(width)

    lines = []

    # 页眉
    lines.append(DIVIDER)
    lines.append(center_text("供应室无菌包需求预测回执"))
    lines.append(DIVIDER)

    # 日期
    lines.append("")
    lines.append(f"预测日期: {date}")
    lines.append(THIN_DIVIDER)

    # 按科室分组输出
    departments = sorted(department_stats.keys())
    for dept in departments:
        stats = department_stats[dept]

        # 科室标题
        lines.append(f"【{dept}】")
        lines.append(f"  总预测量: {stats['total']:.1f} 件")
        lines.append(f"  包类型数: {stats['package_count']}")

        # 该科室的预测明细（只显示包类型和预测量）
        dept_preds = [p for p in predictions if p.department == dept]
        if dept_preds:
            # 表头
            lines.append(f"  {'包类型':<16} {'预测量':>6} {'置信区间':>14}")
            lines.append(f"  {'-'*16} {'-'*6} {'-'*14}")

            for pred in dept_preds:
                pkg_display = left_align(pred.package_type, 16)
                qty_display = f"{pred.predicted_quantity:>6.1f}"
                ci_display = f"[{pred.ci_lower:>4.1f},{pred.ci_upper:>4.1f}]"
                lines.append(f"  {pkg_display} {qty_display} {ci_display}")

        # 预警标记
        if stats.get('warning', False):
            lines.append("  ⚠️ 库存预警: 预测量超过库存80%")

        # 科室签字确认栏
        lines.append("  供应室确认: ______________")
        lines.append("  手术室确认: ______________")
        lines.append(THIN_DIVIDER)
        lines.append("")

    # 全局汇总
    if predictions:
        total_qty = sum(p.predicted_quantity for p in predictions)
        lines.append(DIVIDER)
        lines.append("【汇总】")
        lines.append(f"  全部科室总预测量: {total_qty:.1f} 件")
        lines.append(f"  涉及科室数: {len(departments)}")
        lines.append(DIVIDER)

    # 页脚说明
    lines.append("")
    lines.append("备注：预测量仅供参考，实际以")
    lines.append("双方清点确认为准。")
    lines.append("")
    lines.append(center_text("~ 谢谢使用 ~"))
    lines.append("")

    return "\n".join(lines)


def parse_department_stats(predictions: List[DemandPrediction], threshold: float = 0.8) -> Dict[str, Dict[str, float]]:
    """
    从预测结果中解析出按科室汇总的统计数据

    Args:
        predictions: 预测结果列表
        threshold: 预警阈值（默认0.8）

    Returns:
        Dict[str, Dict[str, float]]: 按科室汇总的统计数据
    """
    dept_stats = {}

    for pred in predictions:
        if pred.department not in dept_stats:
            dept_stats[pred.department] = {
                'total': 0.0,
                'package_count': 0,
                'warning': False
            }

        dept_stats[pred.department]['total'] += pred.predicted_quantity
        dept_stats[pred.department]['package_count'] += 1

    return dept_stats
