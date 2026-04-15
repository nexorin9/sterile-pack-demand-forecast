"""
PDF回执生成模块
使用reportlab生成A5大小的PDF回执，包含预测清单表格和确认签字栏
"""

from typing import List, Dict
from reportlab.lib.pagesizes import A5
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
)
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.enums import TA_CENTER, TA_LEFT

from .forecast_engine import DemandPrediction


def generate_pdf_receipt(
    date: str,
    predictions: List[DemandPrediction],
    department_stats: Dict[str, Dict[str, float]],
    output_path: str
) -> None:
    """
    生成A5大小的PDF回执

    Args:
        date: 预测日期（YYYY-MM-DD格式）
        predictions: 预测结果列表
        department_stats: 按科室汇总的统计数据
        output_path: 输出PDF文件路径
    """
    # 创建A5文档
    doc = SimpleDocTemplate(
        output_path,
        pagesize=A5,
        leftMargin=15*mm,
        rightMargin=15*mm,
        topMargin=12*mm,
        bottomMargin=12*mm
    )

    # 尝试注册中文字体
    try:
        pdfmetrics.registerFont(TTFont('SimHei', 'C:/Windows/Fonts/simhei.ttf'))
        pdfmetrics.registerFont(TTFont('SimSun', 'C:/Windows/Fonts/simsun.ttc'))
        font_name = 'SimHei'
        font_name_small = 'SimSun'
    except Exception:
        font_name = 'Helvetica'
        font_name_small = 'Helvetica'

    # 样式
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontName=font_name,
        fontSize=14,
        alignment=TA_CENTER,
        spaceAfter=6*mm
    )
    subtitle_style = ParagraphStyle(
        'CustomSubtitle',
        parent=styles['Normal'],
        fontName=font_name,
        fontSize=10,
        alignment=TA_CENTER,
        spaceAfter=4*mm
    )
    section_style = ParagraphStyle(
        'Section',
        parent=styles['Heading2'],
        fontName=font_name,
        fontSize=11,
        spaceAfter=3*mm,
        spaceBefore=4*mm
    )
    normal_style = ParagraphStyle(
        'CustomNormal',
        parent=styles['Normal'],
        fontName=font_name_small,
        fontSize=9,
        alignment=TA_LEFT
    )
    footer_style = ParagraphStyle(
        'Footer',
        parent=styles['Normal'],
        fontName=font_name_small,
        fontSize=9,
        alignment=TA_CENTER,
        spaceBefore=6*mm
    )

    elements = []

    # 页眉标题
    elements.append(Paragraph("供应室无菌包需求预测单", title_style))
    elements.append(Paragraph(f"预测日期: {date}", subtitle_style))
    elements.append(Spacer(1, 3*mm))

    # 按科室分组构建表格数据
    departments = sorted(department_stats.keys())
    row_num = 0

    for dept in departments:
        stats = department_stats[dept]

        # 科室标题行
        dept_text = f"【{dept}】  总预测量: {stats['total']:.1f} 件  包类型数: {stats['package_count']}"
        elements.append(Paragraph(dept_text, section_style))

        # 获取该科室的预测
        dept_preds = [p for p in predictions if p.department == dept]

        if dept_preds:
            # 表格数据：序号、科室、包类型、预测量、置信区间、确认数量
            table_data = [['序号', '科室', '包类型', '预测量', '置信区间', '确认']]

            for pred in dept_preds:
                row_num += 1
                ci_str = f"[{pred.ci_lower:.1f}, {pred.ci_upper:.1f}]"
                table_data.append([
                    str(row_num),
                    pred.department,
                    pred.package_type,
                    f"{pred.predicted_quantity:.1f}",
                    ci_str,
                    '_______'  # 确认签字栏
                ])

            # 创建表格
            col_widths = [15*mm, 30*mm, 55*mm, 25*mm, 35*mm, 20*mm]
            table = Table(table_data, colWidths=col_widths, repeatRows=1)

            table_style = TableStyle([
                # 表头样式
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#E8E8E8')),
                ('FONTNAME', (0, 0), (-1, 0), font_name),
                ('FONTSIZE', (0, 0), (-1, 0), 8),
                ('FONTNAME', (0, 1), (-1, -1), font_name_small),
                ('FONTSIZE', (0, 1), (-1, -1), 8),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                # 边框
                ('GRID', (0, 0), (-1, -1), 0.5, colors.black),
                # 内边距
                ('TOPPADDING', (0, 0), (-1, -1), 2),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
                ('LEFTPADDING', (0, 0), (-1, -1), 2),
                ('RIGHTPADDING', (0, 0), (-1, -1), 2),
            ])
            table.setStyle(table_style)
            elements.append(table)

        # 科室签字确认栏
        elements.append(Spacer(1, 2*mm))
        confirm_text = "供应室确认: ______________    手术室确认: ______________"
        elements.append(Paragraph(confirm_text, normal_style))
        elements.append(Spacer(1, 3*mm))

    # 全局汇总
    if predictions:
        total_qty = sum(p.predicted_quantity for p in predictions)
        elements.append(Spacer(1, 2*mm))
        summary_text = f"【汇总】全部科室总预测量: {total_qty:.1f} 件    涉及科室数: {len(departments)}"
        elements.append(Paragraph(summary_text, section_style))

    # 页脚
    elements.append(Spacer(1, 5*mm))
    footer_text = "备注：预测量仅供参考，实际以双方清点确认为准。"
    elements.append(Paragraph(footer_text, footer_style))

    # 生成PDF
    doc.build(elements)


def generate_pdf_from_predictions(
    date: str,
    predictions: List[DemandPrediction],
    output_path: str,
    threshold: float = 0.8
) -> None:
    """
    从预测结果直接生成PDF回执（自动计算科室统计）

    Args:
        date: 预测日期（YYYY-MM-DD格式）
        predictions: 预测结果列表
        output_path: 输出PDF文件路径
        threshold: 预警阈值（默认0.8）
    """
    # 计算科室统计
    department_stats = {}
    for pred in predictions:
        if pred.department not in department_stats:
            department_stats[pred.department] = {
                'total': 0.0,
                'package_count': 0,
                'warning': False
            }
        department_stats[pred.department]['total'] += pred.predicted_quantity
        department_stats[pred.department]['package_count'] += 1

    generate_pdf_receipt(date, predictions, department_stats, output_path)
