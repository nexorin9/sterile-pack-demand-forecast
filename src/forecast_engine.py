"""
时间序列预测引擎
基于历史CSSD消耗数据和次日手术排程，预测各科室所需无菌包数量
"""

from dataclasses import dataclass
from typing import List, Dict, Optional, Tuple
from datetime import datetime
import pandas as pd
import numpy as np

from .cssd_history import CSSDRecord
from .consumption_rate import calculate_department_package_rate


@dataclass
class DemandPrediction:
    """需求预测结果数据类"""
    department: str  # 科室
    package_type: str  # 无菌包类型
    predicted_quantity: float  # 预测消耗量（点估计）
    ci_lower: float  # 95%置信区间下限
    ci_upper: float  # 95%置信区间上限
    data_source: str  # 数据来源（'historical' 或 'default'）
    confidence: str  # 预测置信度（'high', 'medium', 'low'）
    history_days: int  # 用于预测的历史天数
    surgery_count: int  # 预测涉及的手术数量
    # 历史对比字段（可选）
    last_week_actual: Optional[float] = None  # 上周同期实际消耗量
    compare_ratio: Optional[float] = None  # 预测 vs 上周实际 差异百分比


def _calculate_residual_std(residuals: List[float]) -> float:
    """
    计算残差标准差

    Args:
        residuals: 残差列表

    Returns:
        float: 残差标准差
    """
    if len(residuals) < 2:
        return 1.0  # 数据不足时使用默认标准差
    return np.std(residuals, ddof=1) if len(residuals) > 1 else 1.0


def _simple_exponential_smoothing(
    values: List[float],
    alpha: float = 0.3
) -> Tuple[float, List[float]]:
    """
    简单指数平滑

    Args:
        values: 历史值列表
        alpha: 平滑因子（0 < alpha < 1），默认0.3

    Returns:
        Tuple[float, List[float]]: (平滑后的预测值, 残差列表)
    """
    if not values:
        return 0.0, []

    if len(values) == 1:
        return values[0], [0.0]

    # 初始化为第一个值
    smoothed = values[0]
    residuals = []

    for i, value in enumerate(values):
        if i == 0:
            residuals.append(0.0)
        else:
            residual = value - smoothed
            residuals.append(residual)
            smoothed = alpha * value + (1 - alpha) * smoothed

    return smoothed, residuals


def _get_historical_series(
    history_records: List[CSSDRecord],
    department: str,
    package_type: str,
    days: int = 90
) -> List[float]:
    """
    获取特定科室×包类型的历史消耗时间序列

    Args:
        history_records: 历史消耗记录
        department: 科室
        package_type: 无菌包类型
        days: 回顾天数

    Returns:
        List[float]: 每日消耗量列表（按日期排序）
    """
    # 过滤指定科室和包类型的记录
    filtered = [
        r for r in history_records
        if r.department == department and r.package_type == package_type
    ]

    if not filtered:
        return []

    # 转换为 DataFrame 便于处理
    records = []
    for record in filtered:
        records.append({
            'date': datetime.strptime(record.date, '%Y-%m-%d'),
            'quantity': record.quantity
        })
    df = pd.DataFrame(records)

    # 按日期聚合
    daily = df.groupby('date')['quantity'].sum().reset_index()
    daily = daily.sort_values('date')

    # 取最近 days 天
    if len(daily) > days:
        daily = daily.tail(days)

    return daily['quantity'].tolist()


def _get_global_package_rate(
    history_records: List[CSSDRecord],
    package_type: str
) -> Tuple[float, int]:
    """
    获取特定包类型的全局平均日均消耗率

    Args:
        history_records: 历史消耗记录
        package_type: 无菌包类型

    Returns:
        Tuple[float, int]: (日均消耗量, 历史记录天数)
    """
    filtered = [r for r in history_records if r.package_type == package_type]

    if not filtered:
        return 1.0, 0

    # 按日期聚合
    daily_totals = {}
    for record in filtered:
        if record.date not in daily_totals:
            daily_totals[record.date] = 0
        daily_totals[record.date] += record.quantity

    if not daily_totals:
        return 1.0, 0

    values = list(daily_totals.values())
    return np.mean(values), len(values)


def predict_demand(
    schedule_records: List,
    history_records: List[CSSDRecord],
    rate_table: pd.DataFrame,
    alpha: float = 0.3,
    ci_level: float = 0.95
) -> List[DemandPrediction]:
    """
    预测次日各科室×包类型的需求量

    Args:
        schedule_records: 次日手术排程记录列表（SurgeryRecord列表）
        history_records: CSSD历史消耗记录列表
        rate_table: 消耗率表（calculate_department_package_rate返回的DataFrame）
        alpha: 指数平滑因子（默认0.3）
        ci_level: 置信区间置信度（默认0.95，即95%置信区间）

    Returns:
        List[DemandPrediction]: 预测结果列表
    """
    predictions = []

    if not schedule_records:
        return predictions

    # 统计次日各科室的手术数量
    dept_surgery_count = {}
    for record in schedule_records:
        if record.department not in dept_surgery_count:
            dept_surgery_count[record.department] = 0
        dept_surgery_count[record.department] += 1

    # 获取所有包类型
    if rate_table.empty:
        all_packages = set(record.package_type for record in history_records)
    else:
        all_packages = set(rate_table['package_type'].unique())

    # 计算全局平均消耗率（用于降级策略）
    global_avg = rate_table['avg_daily_consumption'].mean() if not rate_table.empty else 1.0

    # 计算置信区间宽度系数（95%置信度对应约1.96个标准差）
    z_score = 1.96

    for dept, surgery_count in dept_surgery_count.items():
        for package_type in all_packages:
            # 获取该科室该包类型的历史时间序列
            history_series = _get_historical_series(history_records, dept, package_type)

            # 查询消耗率
            rate_match = rate_table[
                (rate_table['department'] == dept) &
                (rate_table['package_type'] == package_type)
            ]

            if not rate_match.empty:
                base_rate = rate_match.iloc[0]['avg_daily_consumption']
                source = rate_match.iloc[0]['data_source']
                history_days = int(rate_match.iloc[0]['record_count'])
            else:
                base_rate = global_avg
                source = 'default'
                history_days = 0

            # 计算点预测值
            predicted = base_rate * surgery_count

            # 计算置信区间
            if len(history_series) >= 5:
                # 有足够历史数据，使用指数平滑估计不确定性
                smoothed_value, residuals = _simple_exponential_smoothing(history_series, alpha)
                residual_std = _calculate_residual_std(residuals)

                # 置信区间宽度与残差标准差和手术数量成正比
                ci_width = z_score * residual_std * np.sqrt(surgery_count)
                ci_lower = max(0, predicted - ci_width)
                ci_upper = predicted + ci_width

                # 置信度评估
                if len(history_series) >= 30 and residual_std / (smoothed_value + 0.01) < 0.3:
                    confidence = 'high'
                elif len(history_series) >= 10:
                    confidence = 'medium'
                else:
                    confidence = 'low'
            else:
                # 数据不足，使用默认置信区间
                ci_width = z_score * base_rate * 0.5 * np.sqrt(max(1, surgery_count))
                ci_lower = max(0, predicted - ci_width)
                ci_upper = predicted + ci_width
                confidence = 'low'
                history_days = len(history_series)

            prediction = DemandPrediction(
                department=dept,
                package_type=package_type,
                predicted_quantity=round(predicted, 2),
                ci_lower=round(ci_lower, 2),
                ci_upper=round(ci_upper, 2),
                data_source=source,
                confidence=confidence,
                history_days=history_days,
                surgery_count=surgery_count
            )
            predictions.append(prediction)

    return predictions


def predict_department_demand(
    schedule_records: List,
    history_records: List[CSSDRecord],
    alpha: float = 0.3
) -> Dict[str, List[DemandPrediction]]:
    """
    按科室分组预测需求（简化版本，不依赖预先计算的rate_table）

    Args:
        schedule_records: 次日手术排程记录列表
        history_records: CSSD历史消耗记录列表
        alpha: 指数平滑因子

    Returns:
        Dict[str, List[DemandPrediction]]: {科室: [预测列表]} 的字典
    """
    if not schedule_records:
        return {}

    # 计算消耗率表
    rate_table = calculate_department_package_rate(history_records)

    # 获取所有包类型
    all_packages = set()
    for record in history_records:
        all_packages.add(record.package_type)

    # 按科室统计手术数量
    dept_surgery_count = {}
    for record in schedule_records:
        if record.department not in dept_surgery_count:
            dept_surgery_count[record.department] = 0
        dept_surgery_count[record.department] += 1

    # 预测
    predictions = predict_demand(schedule_records, history_records, rate_table, alpha)

    # 按科室分组
    result = {}
    for pred in predictions:
        if pred.department not in result:
            result[pred.department] = []
        result[pred.department].append(pred)

    return result


def get_last_week_actual(
    history_records: List[CSSDRecord],
    schedule_date: str,
) -> Dict[Tuple[str, str], float]:
    """
    获取上周同期的实际消耗量

    Args:
        history_records: CSSD历史消耗记录列表
        schedule_date: 预测日期（YYYY-MM-DD），用于确定上周同期

    Returns:
        Dict[Tuple[str, str], float]: {(科室, 无菌包类型): 上周实际消耗量}
    """
    from datetime import timedelta

    # 解析预测日期
    pred_date = datetime.strptime(schedule_date, '%Y-%m-%d')
    # 上周同期：预测日期 - 7天
    last_week_date = pred_date - timedelta(days=7)

    # 过滤出上周同期那一天的记录
    last_week_str = last_week_date.strftime('%Y-%m-%d')
    last_week_records = [
        r for r in history_records
        if r.date == last_week_str
    ]

    # 按科室×包类型聚合
    result: Dict[Tuple[str, str], float] = {}
    for record in last_week_records:
        key = (record.department, record.package_type)
        if key not in result:
            result[key] = 0.0
        result[key] += record.quantity

    return result


def add_comparison_data(
    predictions: List[DemandPrediction],
    last_week_actual: Dict[Tuple[str, str], float],
) -> List[DemandPrediction]:
    """
    为预测结果添加历史对比数据

    Args:
        predictions: 预测结果列表
        last_week_actual: 上周同期实际消耗量字典

    Returns:
        List[DemandPrediction]: 添加了对比数据的预测结果列表
    """
    for pred in predictions:
        key = (pred.department, pred.package_type)
        if key in last_week_actual:
            pred.last_week_actual = last_week_actual[key]
            if last_week_actual[key] > 0:
                pred.compare_ratio = (
                    (pred.predicted_quantity - last_week_actual[key])
                    / last_week_actual[key] * 100
                )
            else:
                pred.compare_ratio = None
        else:
            pred.last_week_actual = None
            pred.compare_ratio = None

    return predictions


def get_prediction_summary(predictions: List[DemandPrediction]) -> Dict:
    """
    获取预测结果汇总统计

    Args:
        predictions: 预测结果列表

    Returns:
        Dict: 汇总统计字典
    """
    if not predictions:
        return {
            'total_predictions': 0,
            'departments': [],
            'total_quantity': 0,
            'high_confidence_count': 0,
            'low_confidence_count': 0
        }

    departments = set(p.department for p in predictions)
    total_quantity = sum(p.predicted_quantity for p in predictions)
    high_conf = sum(1 for p in predictions if p.confidence == 'high')
    low_conf = sum(1 for p in predictions if p.confidence == 'low')

    return {
        'total_predictions': len(predictions),
        'departments': sorted(list(departments)),
        'total_quantity': round(total_quantity, 2),
        'high_confidence_count': high_conf,
        'low_confidence_count': low_conf,
        'total_quantity_by_dept': {
            dept: round(sum(p.predicted_quantity for p in predictions if p.department == dept), 2)
            for dept in departments
        }
    }
