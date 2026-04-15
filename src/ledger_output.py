"""
Ledger 表格输出模块
将预测结果格式化为对齐的 ASCII 表格（CLI 展示用）
"""

from typing import List, Dict, Optional, Tuple
from .forecast_engine import DemandPrediction


# 列宽定义（按内容最大宽度设置）
_COL_WIDTHS = {
    'department': 8,
    'package_type': 14,
    'predicted': 8,
    'ci_lower': 7,
    'ci_upper': 7,
    'inv_ratio': 8,
    'warning': 4,
    'compare': 10,  # 对比列（上周实际/差异%）
}

_HEADER_CN = {
    'department': '科室',
    'package_type': '无菌包类型',
    'predicted': '预测量',
    'ci_lower': 'CI下限',
    'ci_upper': 'CI上限',
    'inv_ratio': '库存占用%',
    'warning': '预警',
    'compare': '对比上周',
}


def _pad(text: str, width: int, align: str = 'left') -> str:
    """对文本进行固定宽度填充（中文字符计双宽）。"""
    # 计算显示宽度（每个中文字符 = 2 列）
    display_width = sum(2 if '\u4e00' <= ch <= '\u9fff' or '\u3000' <= ch <= '\u303f' else 1 for ch in text)
    padding = width - display_width
    if padding < 0:
        # 截断
        result = ''
        w = 0
        for ch in text:
            cw = 2 if '\u4e00' <= ch <= '\u9fff' or '\u3000' <= ch <= '\u303f' else 1
            if w + cw > width:
                break
            result += ch
            w += cw
        return result
    if align == 'right':
        return ' ' * padding + text
    return text + ' ' * padding


def _separator(with_inventory: bool = True, with_comparison: bool = False) -> str:
    """生成分隔线。"""
    parts = [
        '-' * _COL_WIDTHS['department'],
        '-' * _COL_WIDTHS['package_type'],
        '-' * _COL_WIDTHS['predicted'],
        '-' * _COL_WIDTHS['ci_lower'],
        '-' * _COL_WIDTHS['ci_upper'],
    ]
    if with_inventory:
        parts.append('-' * _COL_WIDTHS['inv_ratio'])
    if with_comparison:
        parts.append('-' * _COL_WIDTHS['compare'])
    parts.append('-' * _COL_WIDTHS['warning'])
    return '+' + '+'.join(parts) + '+'


def _row(
    department: str,
    package_type: str,
    predicted: str,
    ci_lower: str,
    ci_upper: str,
    inv_ratio: str,
    warning: str,
    with_inventory: bool = True,
    with_comparison: bool = False,
    compare_text: str = '',
) -> str:
    """生成一行表格内容。"""
    parts = [
        _pad(department, _COL_WIDTHS['department']),
        _pad(package_type, _COL_WIDTHS['package_type']),
        _pad(predicted, _COL_WIDTHS['predicted'], 'right'),
        _pad(ci_lower, _COL_WIDTHS['ci_lower'], 'right'),
        _pad(ci_upper, _COL_WIDTHS['ci_upper'], 'right'),
    ]
    if with_inventory:
        parts.append(_pad(inv_ratio, _COL_WIDTHS['inv_ratio'], 'right'))
    if with_comparison:
        parts.append(_pad(compare_text, _COL_WIDTHS['compare']))
    parts.append(_pad(warning, _COL_WIDTHS['warning']))
    return '|' + '|'.join(parts) + '|'


def format_ledger(
    predictions: List[DemandPrediction],
    threshold: float = 0.8,
    inventory: Optional[Dict[str, Dict[str, int]]] = None,
    show_comparison: bool = False,
) -> str:
    """
    将预测结果格式化为对齐的 ASCII Ledger 表格（CLI 展示用）。

    Args:
        predictions: 预测结果列表（DemandPrediction 列表）
        threshold: 库存预警阈值（默认 0.8），超过库存 threshold 比例则标记预警
        inventory: 可选，当前库存字典 {科室: {无菌包类型: 库存数量}}
                   若为 None，则跳过库存占用率列
        show_comparison: 是否显示对比列（预测 vs 上周同期）

    Returns:
        str: 格式化后的 ASCII 表格字符串
    """
    if not predictions:
        return '（无预测数据）'

    with_inventory = inventory is not None

    # 收集预警行
    warned_rows: List[Tuple[str, str]] = []

    lines = []
    sep = _separator(with_inventory, show_comparison)

    # 表头
    lines.append(sep)
    header_parts = [
        _pad(_HEADER_CN['department'], _COL_WIDTHS['department']),
        _pad(_HEADER_CN['package_type'], _COL_WIDTHS['package_type']),
        _pad(_HEADER_CN['predicted'], _COL_WIDTHS['predicted'], 'right'),
        _pad(_HEADER_CN['ci_lower'], _COL_WIDTHS['ci_lower'], 'right'),
        _pad(_HEADER_CN['ci_upper'], _COL_WIDTHS['ci_upper'], 'right'),
    ]
    if with_inventory:
        header_parts.append(_pad(_HEADER_CN['inv_ratio'], _COL_WIDTHS['inv_ratio'], 'right'))
    if show_comparison:
        header_parts.append(_pad(_HEADER_CN['compare'], _COL_WIDTHS['compare'], 'right'))
    header_parts.append(_pad(_HEADER_CN['warning'], _COL_WIDTHS['warning']))
    lines.append('|' + '|'.join(header_parts) + '|')
    lines.append(sep)

    # 按科室分组后排序
    sorted_preds = sorted(predictions, key=lambda p: (p.department, p.package_type))

    last_dept = None
    for pred in sorted_preds:
        # 科室分组分隔
        if last_dept is not None and pred.department != last_dept:
            lines.append(sep)
        last_dept = pred.department

        # 计算库存占用率
        inv_ratio_str = 'N/A'
        is_warned = False
        if with_inventory and inventory is not None:
            dept_inv = inventory.get(pred.department, {})
            stock = dept_inv.get(pred.package_type, None)
            if stock is not None and stock > 0:
                ratio = pred.predicted_quantity / stock
                inv_ratio_str = f'{ratio * 100:.1f}%'
                if ratio >= threshold:
                    is_warned = True
            else:
                inv_ratio_str = '—'

        warning_str = '⚠️' if is_warned else ''

        if is_warned:
            warned_rows.append((pred.department, pred.package_type))

        # 计算对比文本
        compare_text = ''
        if show_comparison:
            if pred.last_week_actual is not None:
                if pred.compare_ratio is not None:
                    arrow = '↑' if pred.compare_ratio > 0 else '↓'
                    compare_text = f'{pred.last_week_actual:.0f} {arrow}{abs(pred.compare_ratio):.1f}%'
                else:
                    compare_text = f'{pred.last_week_actual:.0f}'
            else:
                compare_text = '—'

        lines.append(_row(
            department=pred.department,
            package_type=pred.package_type,
            predicted=str(pred.predicted_quantity),
            ci_lower=str(pred.ci_lower),
            ci_upper=str(pred.ci_upper),
            inv_ratio=inv_ratio_str,
            warning=warning_str,
            with_inventory=with_inventory,
            with_comparison=show_comparison,
            compare_text=compare_text,
        ))

    lines.append(sep)

    # 汇总统计
    total_qty = sum(p.predicted_quantity for p in predictions)
    lines.append(f'\n汇总：共 {len(predictions)} 条预测，涉及 '
                 f'{len(set(p.department for p in predictions))} 个科室，'
                 f'{len(set(p.package_type for p in predictions))} 种包类型，'
                 f'总预测用量 {total_qty:.1f} 包')

    if warned_rows:
        lines.append(f'\n⚠️  预警（库存占用率 ≥ {threshold * 100:.0f}%）共 {len(warned_rows)} 条：')
        for dept, pkg in warned_rows:
            lines.append(f'   • {dept} / {pkg}')
    else:
        lines.append('\n✓  所有预测项均在库存安全阈值内')

    return '\n'.join(lines)


def predictions_to_html_table(
    predictions: List[DemandPrediction],
    threshold: float = 0.8,
    inventory: Optional[Dict[str, Dict[str, int]]] = None,
    show_comparison: bool = False,
) -> str:
    """
    将预测结果转换为 HTML 表格（用于 Flask 模板渲染）。

    Args:
        predictions: 预测结果列表
        threshold: 库存预警阈值
        inventory: 可选，当前库存字典
        show_comparison: 是否显示对比列

    Returns:
        str: HTML 表格字符串
    """
    if not predictions:
        return '<p class="text-muted">无预测数据</p>'

    with_inventory = inventory is not None
    sorted_preds = sorted(predictions, key=lambda p: (p.department, p.package_type))

    rows_html = []
    for pred in sorted_preds:
        # 计算库存占用率和预警
        inv_ratio_str = ''
        row_class = ''
        if with_inventory and inventory is not None:
            dept_inv = inventory.get(pred.department, {})
            stock = dept_inv.get(pred.package_type, None)
            if stock is not None and stock > 0:
                ratio = pred.predicted_quantity / stock
                inv_ratio_str = f'{ratio * 100:.1f}%'
                if ratio >= threshold:
                    row_class = ' class="table-warning"'
            else:
                inv_ratio_str = '—'

        inv_col = f'<td>{inv_ratio_str}</td>' if with_inventory else ''
        warning_col = ''
        if with_inventory and row_class:
            warning_col = '<td>⚠️</td>'
        elif with_inventory:
            warning_col = '<td></td>'

        confidence_badge = {
            'high': '<span class="badge bg-success">高</span>',
            'medium': '<span class="badge bg-warning text-dark">中</span>',
            'low': '<span class="badge bg-secondary">低</span>',
        }.get(pred.confidence, '')

        # 对比列
        compare_col = ''
        if show_comparison:
            if pred.last_week_actual is not None:
                if pred.compare_ratio is not None:
                    arrow = '↑' if pred.compare_ratio > 0 else '↓'
                    compare_col = f'<td class="text-end">{pred.last_week_actual:.0f} {arrow}{abs(pred.compare_ratio):.1f}%</td>'
                else:
                    compare_col = f'<td class="text-end">{pred.last_week_actual:.0f}</td>'
            else:
                compare_col = '<td>—</td>'

        rows_html.append(
            f'<tr{row_class}>'
            f'<td>{pred.department}</td>'
            f'<td>{pred.package_type}</td>'
            f'<td class="text-end">{pred.predicted_quantity}</td>'
            f'<td class="text-end">{pred.ci_lower}</td>'
            f'<td class="text-end">{pred.ci_upper}</td>'
            f'{inv_col}'
            f'{compare_col}'
            f'{warning_col}'
            f'<td class="text-center">{confidence_badge}</td>'
            f'</tr>'
        )

    inv_header = '<th>库存占用%</th>' if with_inventory else ''
    compare_header = '<th class="text-end">对比上周</th>' if show_comparison else ''
    warning_header = '<th>预警</th>' if with_inventory else ''

    return (
        '<table class="table table-bordered table-hover table-sm">'
        '<thead class="table-dark"><tr>'
        '<th>科室</th><th>无菌包类型</th>'
        '<th class="text-end">预测量</th>'
        '<th class="text-end">CI下限</th>'
        '<th class="text-end">CI上限</th>'
        f'{inv_header}'
        f'{compare_header}'
        f'{warning_header}'
        '<th class="text-center">置信度</th>'
        '</tr></thead>'
        f'<tbody>{"".join(rows_html)}</tbody>'
        '</table>'
    )
