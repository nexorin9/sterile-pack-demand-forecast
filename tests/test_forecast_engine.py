"""
测试时间序列预测引擎
测试：消耗率计算、需求预测、置信区间、降级处理
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.cssd_history import CSSDRecord
from src.surgery_parser import SurgeryRecord
from src.consumption_rate import calculate_consumption_rate, calculate_department_package_rate
from src.forecast_engine import (
    predict_demand,
    _simple_exponential_smoothing,
    _calculate_residual_std,
    _get_historical_series,
    get_prediction_summary,
    DemandPrediction
)


class TestCalculateConsumptionRate:
    """测试 calculate_consumption_rate() 函数"""

    def test_normal_calculation(self):
        """测试正常计算消耗率"""
        # 创建测试数据：1个科室、1种手术类型、1种包类型、30天历史
        # 使用正确的日期（1-30日，避免月份溢出）
        history_records = []
        for i in range(30):
            day = i + 1
            if day <= 9:
                date_str = f"2026-01-0{day}"
            elif day <= 28:
                date_str = f"2026-01-{day}"
            else:
                # 跳过超出天数的日期
                continue
            history_records.append(CSSDRecord(
                date=date_str,
                department="骨科",
                surgery_type="骨折手术",
                package_type="手术器械包",
                quantity=5
            ))

        result = calculate_consumption_rate(history_records)

        # 验证返回类型
        assert not result.empty, "结果不应为空"
        assert len(result) == 1, "应只有1条记录"

        row = result.iloc[0]
        assert row['department'] == "骨科"
        assert row['surgery_type'] == "骨折手术"
        assert row['package_type'] == "手术器械包"
        assert row['data_source'] == 'historical'
        assert row['record_count'] == 28  # 9 days (01-09) + 19 days (10-28) = 28
        assert row['total_quantity'] == 140  # 5 * 28
        # 日均消耗 = 总消耗 / 唯一天数 = 140 / 28 = 5.0
        assert row['avg_daily_consumption'] == 5.0

    def test_empty_records(self):
        """测试空记录列表"""
        result = calculate_consumption_rate([])
        assert result.empty, "空记录应返回空DataFrame"
        assert list(result.columns) == [
            'department', 'surgery_type', 'package_type',
            'avg_daily_consumption', 'total_quantity', 'record_count', 'data_source'
        ]

    def test_multiple_combinations(self):
        """测试多科室多包类型组合"""
        history_records = [
            CSSDRecord(date="2026-01-01", department="骨科", surgery_type="骨折手术",
                       package_type="手术器械包", quantity=5),
            CSSDRecord(date="2026-01-01", department="骨科", surgery_type="骨折手术",
                       package_type="骨科专用器械包", quantity=3),
            CSSDRecord(date="2026-01-01", department="普外科", surgery_type="阑尾手术",
                       package_type="手术器械包", quantity=4),
        ]

        result = calculate_consumption_rate(history_records)

        assert len(result) == 3, "应有3条记录"
        departments = set(result['department'].tolist())
        assert departments == {"骨科", "普外科"}

    def test_same_day_multiple_records(self):
        """测试同一天多条记录（同一科室同一包）"""
        history_records = [
            CSSDRecord(date="2026-01-01", department="骨科", surgery_type="骨折手术",
                       package_type="手术器械包", quantity=5),
            CSSDRecord(date="2026-01-01", department="骨科", surgery_type="骨折手术",
                       package_type="手术器械包", quantity=3),  # 同一天第二条
        ]

        result = calculate_consumption_rate(history_records)

        row = result.iloc[0]
        # 总消耗 = 5 + 3 = 8
        # 唯一天数 = 1
        # 日均 = 8 / 1 = 8.0
        assert row['total_quantity'] == 8
        assert row['avg_daily_consumption'] == 8.0


class TestSimpleExponentialSmoothing:
    """测试 _simple_exponential_smoothing() 函数"""

    def test_normal_smoothing(self):
        """测试正常指数平滑"""
        values = [1.0, 2.0, 3.0, 4.0, 5.0]
        smoothed, residuals = _simple_exponential_smoothing(values, alpha=0.3)

        assert isinstance(smoothed, float)
        assert len(residuals) == len(values)
        assert residuals[0] == 0.0  # 第一个残差为0

    def test_empty_values(self):
        """测试空列表"""
        smoothed, residuals = _simple_exponential_smoothing([])
        assert smoothed == 0.0
        assert residuals == []

    def test_single_value(self):
        """测试单值"""
        smoothed, residuals = _simple_exponential_smoothing([5.0])
        assert smoothed == 5.0
        assert residuals == [0.0]


class TestCalculateResidualStd:
    """测试 _calculate_residual_std() 函数"""

    def test_normal_residuals(self):
        """测试正常残差"""
        residuals = [1.0, -1.0, 2.0, -2.0, 0.0]
        std = _calculate_residual_std(residuals)
        assert std > 0

    def test_single_residual(self):
        """测试单个残差"""
        std = _calculate_residual_std([1.0])
        assert std == 1.0  # 数据不足时返回默认1.0

    def test_empty_residuals(self):
        """测试空残差列表"""
        std = _calculate_residual_std([])
        assert std == 1.0  # 默认值


class TestGetHistoricalSeries:
    """测试 _get_historical_series() 函数"""

    def test_get_series_normal(self):
        """测试正常获取时间序列"""
        history_records = [
            CSSDRecord(date="2026-01-01", department="骨科", surgery_type="骨折手术",
                       package_type="手术器械包", quantity=5),
            CSSDRecord(date="2026-01-02", department="骨科", surgery_type="骨折手术",
                       package_type="手术器械包", quantity=3),
            CSSDRecord(date="2026-01-03", department="骨科", surgery_type="骨折手术",
                       package_type="手术器械包", quantity=4),
        ]

        series = _get_historical_series(history_records, "骨科", "手术器械包")

        assert len(series) == 3
        assert 5.0 in series
        assert 3.0 in series
        assert 4.0 in series

    def test_get_series_no_match(self):
        """测试无匹配记录"""
        history_records = [
            CSSDRecord(date="2026-01-01", department="骨科", surgery_type="骨折手术",
                       package_type="手术器械包", quantity=5),
        ]

        series = _get_historical_series(history_records, "普外科", "手术器械包")
        assert series == []


class TestPredictDemand:
    """测试 predict_demand() 函数"""

    def test_predict_normal(self):
        """测试正常预测流程"""
        # 创建手术排程
        schedule_records = [
            SurgeryRecord(date="2026-04-14", department="骨科", operating_room="OR1",
                         surgery_type="骨折手术", surgeon="张医生", expected_duration=2.0),
            SurgeryRecord(date="2026-04-14", department="骨科", operating_room="OR2",
                         surgery_type="骨折手术", surgeon="李医生", expected_duration=1.5),
        ]

        # 创建历史消耗数据
        history_records = []
        for i in range(30):
            history_records.append(CSSDRecord(
                date=f"2026-03-{i+1:02d}",
                department="骨科",
                surgery_type="骨折手术",
                package_type="手术器械包",
                quantity=5
            ))

        # 计算消耗率表
        rate_table = calculate_department_package_rate(history_records)

        # 执行预测
        predictions = predict_demand(schedule_records, history_records, rate_table)

        # 验证结果
        assert len(predictions) > 0, "应有预测结果"

        # 验证所有预测都是有效的
        for pred in predictions:
            assert isinstance(pred, DemandPrediction)
            assert pred.department == "骨科"
            assert pred.predicted_quantity >= 0, "预测量不应为负"
            assert pred.ci_lower >= 0, "置信区间下限不应为负"
            assert pred.ci_upper >= pred.ci_lower, "置信区间上界应>=下界"

    def test_predict_empty_schedule(self):
        """测试空排程"""
        history_records = [
            CSSDRecord(date="2026-01-01", department="骨科", surgery_type="骨折手术",
                       package_type="手术器械包", quantity=5),
        ]
        rate_table = calculate_department_package_rate(history_records)

        predictions = predict_demand([], history_records, rate_table)
        assert predictions == []

    def test_predict_empty_history_with_empty_table(self):
        """测试空历史数据和空消耗率表"""
        schedule_records = [
            SurgeryRecord(date="2026-04-14", department="骨科", operating_room="OR1",
                         surgery_type="骨折手术", surgeon="张医生", expected_duration=2.0),
        ]

        rate_table = calculate_department_package_rate([])

        predictions = predict_demand(schedule_records, [], rate_table)
        # 空历史且空消耗率表时，无法确定包类型，返回空列表
        assert predictions == []

    def test_predict_with_history_no_matching_packages(self):
        """测试有历史但无匹配包类型时的降级预测"""
        schedule_records = [
            SurgeryRecord(date="2026-04-14", department="骨科", operating_room="OR1",
                         surgery_type="骨折手术", surgeon="张医生", expected_duration=2.0),
        ]

        # 有历史但只有其他包类型
        history_records = [
            CSSDRecord(date="2026-04-01", department="骨科", surgery_type="骨折手术",
                       package_type="其他器械包", quantity=5),
        ]
        rate_table = calculate_department_package_rate(history_records)

        predictions = predict_demand(schedule_records, history_records, rate_table)
        # 应该使用全局平均或其他降级策略
        assert len(predictions) > 0

    def test_confidence_interval_non_negative(self):
        """测试置信区间不为负"""
        # 创建手术排程
        schedule_records = [
            SurgeryRecord(date="2026-04-14", department="骨科", operating_room="OR1",
                         surgery_type="骨折手术", surgeon="张医生", expected_duration=2.0),
        ]

        # 创建历史消耗数据
        history_records = []
        for i in range(10):
            history_records.append(CSSDRecord(
                date=f"2026-03-{i+1:02d}",
                department="骨科",
                surgery_type="骨折手术",
                package_type="手术器械包",
                quantity=5
            ))

        rate_table = calculate_department_package_rate(history_records)
        predictions = predict_demand(schedule_records, history_records, rate_table)

        for pred in predictions:
            assert pred.ci_lower >= 0, f"置信区间下限为负: {pred.ci_lower}"
            assert pred.ci_upper >= 0, f"置信区间上界为负: {pred.ci_upper}"
            assert pred.ci_upper >= pred.ci_lower, "置信区间上界应>=下界"

    def test_low_confidence_for_insufficient_data(self):
        """测试数据不足时置信度为low"""
        schedule_records = [
            SurgeryRecord(date="2026-04-14", department="骨科", operating_room="OR1",
                         surgery_type="骨折手术", surgeon="张医生", expected_duration=2.0),
        ]

        # 只有3天历史数据（不足以支撑高置信度）
        history_records = [
            CSSDRecord(date="2026-04-01", department="骨科", surgery_type="骨折手术",
                       package_type="手术器械包", quantity=5),
            CSSDRecord(date="2026-04-02", department="骨科", surgery_type="骨折手术",
                       package_type="手术器械包", quantity=3),
            CSSDRecord(date="2026-04-03", department="骨科", surgery_type="骨折手术",
                       package_type="手术器械包", quantity=4),
        ]

        rate_table = calculate_department_package_rate(history_records)
        predictions = predict_demand(schedule_records, history_records, rate_table)

        # 找到骨科手术器械包的预测
        ortho_predictions = [p for p in predictions
                            if p.department == "骨科" and p.package_type == "手术器械包"]
        assert len(ortho_predictions) > 0
        # 数据不足时应为 low 置信度
        assert ortho_predictions[0].confidence == "low"

    def test_multiple_departments(self):
        """测试多科室预测"""
        schedule_records = [
            SurgeryRecord(date="2026-04-14", department="骨科", operating_room="OR1",
                         surgery_type="骨折手术", surgeon="张医生", expected_duration=2.0),
            SurgeryRecord(date="2026-04-14", department="普外科", operating_room="OR3",
                         surgery_type="阑尾手术", surgeon="王医生", expected_duration=1.5),
        ]

        history_records = []
        for dept in ["骨科", "普外科"]:
            for i in range(30):
                history_records.append(CSSDRecord(
                    date=f"2026-03-{i+1:02d}",
                    department=dept,
                    surgery_type="手术",
                    package_type="手术器械包",
                    quantity=5
                ))

        rate_table = calculate_department_package_rate(history_records)
        predictions = predict_demand(schedule_records, history_records, rate_table)

        departments = set(p.department for p in predictions)
        assert "骨科" in departments
        assert "普外科" in departments


class TestGetPredictionSummary:
    """测试 get_prediction_summary() 函数"""

    def test_summary_normal(self):
        """测试正常汇总"""
        predictions = [
            DemandPrediction(
                department="骨科", package_type="手术器械包",
                predicted_quantity=10.0, ci_lower=5.0, ci_upper=15.0,
                data_source="historical", confidence="high",
                history_days=30, surgery_count=2
            ),
            DemandPrediction(
                department="骨科", package_type="骨科专用器械包",
                predicted_quantity=5.0, ci_lower=2.0, ci_upper=8.0,
                data_source="historical", confidence="medium",
                history_days=20, surgery_count=2
            ),
            DemandPrediction(
                department="普外科", package_type="手术器械包",
                predicted_quantity=8.0, ci_lower=4.0, ci_upper=12.0,
                data_source="default", confidence="low",
                history_days=5, surgery_count=1
            ),
        ]

        summary = get_prediction_summary(predictions)

        assert summary['total_predictions'] == 3
        assert set(summary['departments']) == {"骨科", "普外科"}
        assert summary['total_quantity'] == 23.0
        assert summary['high_confidence_count'] == 1
        assert summary['low_confidence_count'] == 1

    def test_summary_empty(self):
        """测试空预测列表"""
        summary = get_prediction_summary([])

        assert summary['total_predictions'] == 0
        assert summary['departments'] == []
        assert summary['total_quantity'] == 0
        assert summary['high_confidence_count'] == 0
        assert summary['low_confidence_count'] == 0


if __name__ == "__main__":
    import pytest
    pytest.main([__file__, "-v"])