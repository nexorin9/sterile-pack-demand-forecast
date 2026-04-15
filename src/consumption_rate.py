"""
消耗率计算模块
根据CSSD历史数据，计算科室×手术类型×无菌包类型的平均消耗率
"""

from typing import List, Tuple
import pandas as pd

from .cssd_history import CSSDRecord


def calculate_consumption_rate(
    history_records: List[CSSDRecord],
    default_rate: float = 1.0
) -> pd.DataFrame:
    """
    根据历史数据，计算「科室×手术类型×无菌包类型 → 平均消耗量」的对照表

    Args:
        history_records: CSSD历史消耗记录列表
        default_rate: 当某组合无历史数据时的默认消耗率（默认1.0）

    Returns:
        pd.DataFrame: 包含以下列的消耗率表
            - department: 科室
            - surgery_type: 手术类型
            - package_type: 无菌包类型
            - avg_daily_consumption: 日均消耗量
            - total_quantity: 总消耗量
            - record_count: 记录条数
            - data_source: 数据来源标记（'historical' 或 'default'）
    """
    if not history_records:
        return pd.DataFrame(columns=[
            'department', 'surgery_type', 'package_type',
            'avg_daily_consumption', 'total_quantity', 'record_count', 'data_source'
        ])

    # 转换为 DataFrame 便于处理
    records = []
    for record in history_records:
        records.append({
            'date': record.date,
            'department': record.department,
            'surgery_type': record.surgery_type,
            'package_type': record.package_type,
            'quantity': record.quantity
        })
    df = pd.DataFrame(records)

    # 计算每个 (科室, 手术类型, 无菌包类型) 组合的日均消耗
    grouped = df.groupby(['department', 'surgery_type', 'package_type']).agg(
        total_quantity=('quantity', 'sum'),
        record_count=('quantity', 'count'),
        unique_days=('date', 'nunique')
    ).reset_index()

    # 计算日均消耗量（总消耗量 / 唯一天数，避免重复日期计算）
    grouped['avg_daily_consumption'] = grouped['total_quantity'] / grouped['unique_days'].clip(lower=1)

    # 标记数据来源
    grouped['data_source'] = 'historical'

    # 选择返回列
    result = grouped[[
        'department', 'surgery_type', 'package_type',
        'avg_daily_consumption', 'total_quantity', 'record_count', 'data_source'
    ]]

    return result


def calculate_department_package_rate(
    history_records: List[CSSDRecord],
    default_rate: float = 1.0
) -> pd.DataFrame:
    """
    按科室×无菌包类型计算消耗率（不考虑手术类型，用于简化预测）

    Args:
        history_records: CSSD历史消耗记录列表
        default_rate: 默认消耗率

    Returns:
        pd.DataFrame: 包含科室、无菌包类型、日均消耗量的表
    """
    if not history_records:
        return pd.DataFrame(columns=[
            'department', 'package_type',
            'avg_daily_consumption', 'total_quantity', 'record_count', 'data_source'
        ])

    records = []
    for record in history_records:
        records.append({
            'date': record.date,
            'department': record.department,
            'package_type': record.package_type,
            'quantity': record.quantity
        })
    df = pd.DataFrame(records)

    grouped = df.groupby(['department', 'package_type']).agg(
        total_quantity=('quantity', 'sum'),
        record_count=('quantity', 'count'),
        unique_days=('date', 'nunique')
    ).reset_index()

    grouped['avg_daily_consumption'] = grouped['total_quantity'] / grouped['unique_days'].clip(lower=1)
    grouped['data_source'] = 'historical'

    result = grouped[[
        'department', 'package_type',
        'avg_daily_consumption', 'total_quantity', 'record_count', 'data_source'
    ]]

    return result


def get_consumption_rate(
    rate_table: pd.DataFrame,
    department: str,
    surgery_type: str,
    package_type: str,
    default_rate: float = 1.0
) -> Tuple[float, str]:
    """
    查询特定组合的消耗率

    Args:
        rate_table: 消耗率表（calculate_consumption_rate 返回的 DataFrame）
        department: 科室
        surgery_type: 手术类型
        package_type: 无菌包类型
        default_rate: 默认消耗率

    Returns:
        Tuple[float, str]: (消耗率, 数据来源标记)
    """
    if rate_table.empty:
        return default_rate, 'default'

    # 首先尝试精确匹配
    match = rate_table[
        (rate_table['department'] == department) &
        (rate_table['surgery_type'] == surgery_type) &
        (rate_table['package_type'] == package_type)
    ]

    if not match.empty:
        row = match.iloc[0]
        return row['avg_daily_consumption'], row['data_source']

    # 回退1：仅按科室+包类型匹配（忽略手术类型）
    match = rate_table[
        (rate_table['department'] == department) &
        (rate_table['package_type'] == package_type)
    ]

    if not match.empty:
        avg_rate = match['avg_daily_consumption'].mean()
        return avg_rate, 'default'

    # 回退2：仅按包类型匹配（全局统计）
    match = rate_table[rate_table['package_type'] == package_type]

    if not match.empty:
        avg_rate = match['avg_daily_consumption'].mean()
        return avg_rate, 'default'

    # 回退3：返回全局平均
    if not rate_table.empty:
        global_avg = rate_table['avg_daily_consumption'].mean()
        return global_avg, 'default'

    return default_rate, 'default'


def calculate_rate_from_surgery(
    history_records: List[CSSDRecord],
    surgery_count: int,
    department: str,
    surgery_type: str,
    package_type: str,
    default_rate: float = 1.0
) -> Tuple[float, float, str]:
    """
    根据手术数量和消耗率计算总消耗量

    Args:
        history_records: CSSD历史消耗记录列表
        surgery_count: 手术数量
        department: 科室
        surgery_type: 手术类型
        package_type: 无菌包类型
        default_rate: 默认消耗率

    Returns:
        Tuple[float, float, str]: (预测消耗量, 日均消耗率, 数据来源)
    """
    rate_table = calculate_consumption_rate(history_records)
    daily_rate, source = get_consumption_rate(
        rate_table, department, surgery_type, package_type, default_rate
    )
    predicted = daily_rate * surgery_count
    return predicted, daily_rate, source
