"""
数据验证模块
验证手术排程和CSSD历史CSV数据的完整性和格式
"""

from datetime import datetime
from typing import Tuple
import pandas as pd


class ValidationError(Exception):
    """数据验证失败异常"""
    def __init__(self, message: str):
        self.message = message
        super().__init__(self.message)


def validate_schedule_csv(df: pd.DataFrame) -> Tuple[bool, str]:
    """
    验证手术排程 CSV DataFrame 的完整性和格式

    Args:
        df: 手术排程 DataFrame

    Returns:
        Tuple[bool, str]: (是否验证通过, 错误信息)
    """
    if df is None or df.empty:
        return False, "手术排程数据为空"

    # 检查必要字段
    required_columns = ['日期', '科室', '手术室', '手术类型', '主刀', '预计时长']
    missing_columns = [col for col in required_columns if col not in df.columns]
    if missing_columns:
        return False, f"缺少必要字段: {', '.join(missing_columns)}"

    # 检查日期格式
    for idx, row in df.iterrows():
        date_val = row.get('日期')
        if pd.notna(date_val):
            date_str = str(date_val).strip()
            if date_str:
                try:
                    datetime.strptime(date_str, '%Y-%m-%d')
                except ValueError:
                    return False, f"第 {idx + 2} 行：日期格式错误 '{date_str}'，期望 YYYY-MM-DD"

        # 检查预计时长为有效数值
        duration_val = row.get('预计时长')
        if pd.notna(duration_val):
            try:
                duration = float(duration_val)
                if duration < 0:
                    return False, f"第 {idx + 2} 行：预计时长不能为负数 ({duration})"
            except (ValueError, TypeError):
                return False, f"第 {idx + 2} 行：预计时长应为数值，当前值 '{duration_val}'"

    return True, ""


def validate_cssd_csv(df: pd.DataFrame) -> Tuple[bool, str]:
    """
    验证 CSSD 历史消耗 CSV DataFrame 的完整性和格式

    Args:
        df: CSSD 历史消耗 DataFrame

    Returns:
        Tuple[bool, str]: (是否验证通过, 错误信息)
    """
    if df is None or df.empty:
        return False, "CSSD历史消耗数据为空"

    # 检查必要字段
    required_columns = ['日期', '科室', '手术类型', '无菌包类型', '消耗数量']
    missing_columns = [col for col in required_columns if col not in df.columns]
    if missing_columns:
        return False, f"缺少必要字段: {', '.join(missing_columns)}"

    # 检查日期格式和消耗数量
    for idx, row in df.iterrows():
        date_val = row.get('日期')
        if pd.notna(date_val):
            date_str = str(date_val).strip()
            if date_str:
                try:
                    datetime.strptime(date_str, '%Y-%m-%d')
                except ValueError:
                    return False, f"第 {idx + 2} 行：日期格式错误 '{date_str}'，期望 YYYY-MM-DD"

        # 检查消耗数量为有效非负整数
        quantity_val = row.get('消耗数量')
        if pd.notna(quantity_val):
            try:
                quantity = int(quantity_val)
                if quantity < 0:
                    return False, f"第 {idx + 2} 行：消耗数量不能为负数 ({quantity})"
            except (ValueError, TypeError):
                return False, f"第 {idx + 2} 行：消耗数量应为整数，当前值 '{quantity_val}'"

    return True, ""
