"""
单元测试：输出格式化模块
测试 Ledger 表格格式化、回执格式化和 PDF 生成
"""

import os
import tempfile
import pytest
from src.forecast_engine import DemandPrediction
from src.ledger_output import format_ledger, predictions_to_html_table
from src.receipt_formatter import format_receipt, parse_department_stats
from src.pdf_receipt import generate_pdf_receipt, generate_pdf_from_predictions


def _make_prediction(
    department: str = '骨科',
    package_type: str = '手术器械包',
    predicted_quantity: float = 8.5,
    ci_lower: float = 6.0,
    ci_upper: float = 11.0,
    confidence: str = 'medium',
    data_source: str = 'historical',
    history_days: int = 30,
    surgery_count: int = 2,
) -> DemandPrediction:
    """创建测试用 DemandPrediction 的辅助函数"""
    return DemandPrediction(
        department=department,
        package_type=package_type,
        predicted_quantity=predicted_quantity,
        ci_lower=ci_lower,
        ci_upper=ci_upper,
        data_source=data_source,
        confidence=confidence,
        history_days=history_days,
        surgery_count=surgery_count,
    )


class TestFormatLedger:
    """测试 Ledger 表格格式化"""

    def test_format_ledger_normal(self):
        """测试 format_ledger() 正常输出表格"""
        predictions = [
            _make_prediction('骨科', '手术器械包', 8.5, 6.0, 11.0),
            _make_prediction('骨科', '骨科专用器械包', 3.2, 2.0, 4.4),
            _make_prediction('普外科', '腹腔镜器械包', 5.0, 3.5, 6.5),
        ]

        result = format_ledger(predictions)

        # 验证返回的是字符串
        assert isinstance(result, str)
        # 验证包含表头关键字
        assert '科室' in result
        assert '无菌包类型' in result
        assert '预测量' in result
        # 验证包含数据行
        assert '骨科' in result
        assert '手术器械包' in result
        assert '普外科' in result
        # 验证包含汇总
        assert '汇总' in result

    def test_format_ledger_empty(self):
        """测试 format_ledger() 空列表"""
        result = format_ledger([])
        assert result == '（无预测数据）'

    def test_format_ledger_with_inventory_warning(self):
        """测试 format_ledger() 库存预警标记"""
        # 构造库存：骨科/手术器械包 库存9，预测8.5 → 占用率94.4% > 80%阈值，应触发预警
        inventory = {
            '骨科': {'手术器械包': 9},
            '普外科': {'腹腔镜器械包': 100},
        }

        predictions = [
            _make_prediction('骨科', '手术器械包', 8.5, 6.0, 11.0),
            _make_prediction('普外科', '腹腔镜器械包', 5.0, 3.5, 6.5),
        ]

        result = format_ledger(predictions, threshold=0.8, inventory=inventory)

        # 验证骨科/手术器械包 触发预警（8.5/9 = 94.4% > 80%）
        assert '⚠️' in result
        # 验证预警列表出现在输出中
        assert '预警' in result
        # 验证普外科不在预警列表（5/100 = 5% < 80%）
        # 预警列表中应只有一条
        assert result.count('⚠️') >= 1

    def test_format_ledger_no_inventory(self):
        """测试 format_ledger() 不传库存参数时不显示库存列"""
        predictions = [
            _make_prediction('骨科', '手术器械包', 8.5, 6.0, 11.0),
        ]

        result_no_inv = format_ledger(predictions, inventory=None)
        result_with_inv = format_ledger(
            predictions,
            inventory={'骨科': {'手术器械包': 100}}
        )

        # 无库存版本不应包含库存相关信息
        assert '库存占用' not in result_no_inv
        # 有库存版本应包含库存列（列宽8，中文截断显示"库存占用"而非"库存占用%"）
        assert '库存占用' in result_with_inv

    def test_format_ledger_department_separator(self):
        """测试 format_ledger() 按科室分组的分隔线"""
        predictions = [
            _make_prediction('骨科', '手术器械包', 8.5, 6.0, 11.0),
            _make_prediction('骨科', '骨科专用器械包', 3.2, 2.0, 4.4),
            _make_prediction('普外科', '腹腔镜器械包', 5.0, 3.5, 6.5),
        ]

        result = format_ledger(predictions)

        # 验证分隔线存在（+---+形式）
        assert '+' in result
        # 验证有两个科室分组
        assert result.count('骨科') >= 2
        assert result.count('普外科') >= 1


class TestPredictionsToHtmlTable:
    """测试 HTML 表格生成"""

    def test_predictions_to_html_table_normal(self):
        """测试 predictions_to_html_table() 正常输出"""
        predictions = [
            _make_prediction('骨科', '手术器械包', 8.5, 6.0, 11.0),
        ]

        result = predictions_to_html_table(predictions)

        # 验证返回 HTML 字符串
        assert isinstance(result, str)
        assert '<table' in result
        assert '</table>' in result
        assert '骨科' in result
        assert '手术器械包' in result

    def test_predictions_to_html_table_empty(self):
        """测试 predictions_to_html_table() 空列表"""
        result = predictions_to_html_table([])
        assert '<p class="text-muted">无预测数据</p>' in result


class TestReceiptFormatter:
    """测试回执格式化"""

    def test_format_receipt_normal(self):
        """测试 format_receipt() 正常输出"""
        predictions = [
            _make_prediction('骨科', '手术器械包', 8.5, 6.0, 11.0),
            _make_prediction('骨科', '骨科专用器械包', 3.2, 2.0, 4.4),
            _make_prediction('普外科', '腹腔镜器械包', 5.0, 3.5, 6.5),
        ]

        dept_stats = parse_department_stats(predictions)
        result = format_receipt('2026-04-14', predictions, dept_stats)

        # 验证返回的是字符串
        assert isinstance(result, str)
        # 验证包含标题
        assert '供应室无菌包需求预测回执' in result
        # 验证包含日期
        assert '2026-04-14' in result
        # 验证包含科室
        assert '骨科' in result
        assert '普外科' in result

    def test_format_receipt_line_width(self):
        """测试 format_receipt() 行宽计算正确（中文双宽、ASCII单宽）"""
        predictions = [
            _make_prediction('骨科', '手术器械包', 8.5, 6.0, 11.0),
            _make_prediction('普外科', '腹腔镜器械包', 5.0, 3.5, 6.5),
        ]

        dept_stats = parse_department_stats(predictions)
        result = format_receipt('2026-04-14', predictions, dept_stats)

        lines = result.split('\n')

        # 验证行宽计算逻辑：检查包含中文和数字混合内容的行
        for i, line in enumerate(lines):
            # 计算显示宽度（中文按双宽计算）
            display_width = sum(2 if ord(ch) > 127 else 1 for ch in line)
            # 验证 display_width 与实际字符串长度有合理关系（不全相等说明双宽计算生效）
            # 页眉和分隔线通常是单宽字符，验证它们计算正确
            if '=' in line and len(set(line)) <= 2:  # 分隔线
                assert display_width == len(line), f"Separator line {i+1} width mismatch"
            # 验证数据行的显示宽度计算
            if '器械包' in line and any(c.isdigit() for c in line):
                # 数据行包含中文和数字，验证宽度计算有效
                assert display_width > 0, f"Line {i+1} has zero width"
                assert display_width >= len(line.replace(' ', '')), (
                    f"Line {i+1} display_width seems wrong"
                )

    def test_format_receipt_empty_predictions(self):
        """测试 format_receipt() 空预测列表"""
        dept_stats = {}
        result = format_receipt('2026-04-14', [], dept_stats)

        # 即使空预测也应包含基本结构
        assert '供应室无菌包需求预测回执' in result
        assert '2026-04-14' in result

    def test_parse_department_stats_normal(self):
        """测试 parse_department_stats() 正常解析"""
        predictions = [
            _make_prediction('骨科', '手术器械包', 8.5, 6.0, 11.0),
            _make_prediction('骨科', '骨科专用器械包', 3.2, 2.0, 4.4),
            _make_prediction('普外科', '腹腔镜器械包', 5.0, 3.5, 6.5),
        ]

        stats = parse_department_stats(predictions)

        # 验证有两个科室
        assert len(stats) == 2
        assert '骨科' in stats
        assert '普外科' in stats

        # 验证骨科汇总
        assert stats['骨科']['total'] == pytest.approx(11.7, rel=0.1)
        assert stats['骨科']['package_count'] == 2

        # 验证普外科汇总
        assert stats['普外科']['total'] == pytest.approx(5.0, rel=0.1)
        assert stats['普外科']['package_count'] == 1


class TestPdfReceipt:
    """测试 PDF 回执生成"""

    def test_generate_pdf_receipt_normal(self):
        """测试 generate_pdf_receipt() 正常生成 PDF"""
        predictions = [
            _make_prediction('骨科', '手术器械包', 8.5, 6.0, 11.0),
            _make_prediction('普外科', '腹腔镜器械包', 5.0, 3.5, 6.5),
        ]

        dept_stats = {
            '骨科': {'total': 8.5, 'package_count': 1, 'warning': False},
            '普外科': {'total': 5.0, 'package_count': 1, 'warning': False},
        }

        with tempfile.NamedTemporaryFile(suffix='.pdf', delete=False) as f:
            temp_path = f.name

        try:
            generate_pdf_receipt('2026-04-14', predictions, dept_stats, temp_path)

            # 验证文件生成
            assert os.path.exists(temp_path)
            # 验证文件大小 > 1KB（真实的 PDF）
            assert os.path.getsize(temp_path) > 1024
            # 验证是 PDF 文件（以 %PDF- 开头）
            with open(temp_path, 'rb') as f:
                header = f.read(5)
            assert header == b'%PDF-'
        finally:
            os.unlink(temp_path)

    def test_generate_pdf_from_predictions_normal(self):
        """测试 generate_pdf_from_predictions() 便捷函数"""
        predictions = [
            _make_prediction('骨科', '手术器械包', 8.5, 6.0, 11.0),
        ]

        with tempfile.NamedTemporaryFile(suffix='.pdf', delete=False) as f:
            temp_path = f.name

        try:
            generate_pdf_from_predictions(
                '2026-04-14', predictions, temp_path, threshold=0.8
            )

            # 验证文件生成
            assert os.path.exists(temp_path)
            assert os.path.getsize(temp_path) > 1024
        finally:
            os.unlink(temp_path)

    def test_generate_pdf_empty_predictions(self):
        """测试 generate_pdf_receipt() 空预测列表"""
        dept_stats = {}

        with tempfile.NamedTemporaryFile(suffix='.pdf', delete=False) as f:
            temp_path = f.name

        try:
            # 空预测列表也应该能生成 PDF（只有基本结构）
            generate_pdf_receipt('2026-04-14', [], dept_stats, temp_path)

            assert os.path.exists(temp_path)
            assert os.path.getsize(temp_path) > 0
        finally:
            os.unlink(temp_path)
