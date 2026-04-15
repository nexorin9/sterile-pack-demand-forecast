"""
集成测试：完整预测流程
测试从解析 → 预测 → 输出的端到端流程，使用示例数据文件
"""

import os
import sys
import tempfile
import subprocess
from pathlib import Path

import pytest

# 获取项目根目录
PROJECT_ROOT = Path(__file__).parent.parent
DATA_DIR = PROJECT_ROOT / "data"
SRC_DIR = PROJECT_ROOT / "src"

# 添加项目根目录到 sys.path
sys.path.insert(0, str(PROJECT_ROOT))

from src.surgery_parser import parse_surgery_schedule
from src.cssd_history import load_cssd_history
from src.consumption_rate import calculate_department_package_rate
from src.forecast_engine import predict_demand
from src.ledger_output import format_ledger
from src.receipt_formatter import format_receipt, parse_department_stats
from src.pdf_receipt import generate_pdf_from_predictions


class TestEndToEndPrediction:
    """测试完整预测流程"""

    def test_full_workflow_data_files_exist(self):
        """验证数据文件存在"""
        schedule_path = DATA_DIR / "surgery_schedule.csv"
        history_path = DATA_DIR / "cssd_history.csv"

        assert schedule_path.exists(), f"手术排程文件不存在: {schedule_path}"
        assert history_path.exists(), f"CSSD历史文件不存在: {history_path}"

    def test_full_workflow_parse_schedule(self):
        """测试完整流程：解析手术排程"""
        schedule_path = str(DATA_DIR / "surgery_schedule.csv")
        records = parse_surgery_schedule(schedule_path)

        assert isinstance(records, list)
        assert len(records) > 0, "应该解析到手术记录"

        # 验证记录结构
        first = records[0]
        assert hasattr(first, 'date')
        assert hasattr(first, 'department')
        assert hasattr(first, 'operating_room')
        assert hasattr(first, 'surgery_type')

    def test_full_workflow_parse_history(self):
        """测试完整流程：解析CSSD历史数据"""
        history_path = str(DATA_DIR / "cssd_history.csv")
        records = load_cssd_history(history_path)

        assert isinstance(records, list)
        assert len(records) > 0, "应该解析到历史消耗记录"

        # 验证记录结构
        first = records[0]
        assert hasattr(first, 'date')
        assert hasattr(first, 'department')
        assert hasattr(first, 'surgery_type')
        assert hasattr(first, 'package_type')
        assert hasattr(first, 'quantity')

    def test_full_workflow_complete(self):
        """测试完整流程：surgery_schedule.csv → cssd_history.csv → 预测结果"""
        schedule_path = str(DATA_DIR / "surgery_schedule.csv")
        history_path = str(DATA_DIR / "cssd_history.csv")

        # 解析数据
        schedule_records = parse_surgery_schedule(schedule_path)
        history_records = load_cssd_history(history_path)

        # 计算消耗率
        rate_table = calculate_department_package_rate(history_records)

        # 执行预测
        predictions = predict_demand(schedule_records, history_records, rate_table)

        # 验证预测结果
        assert isinstance(predictions, list)
        assert len(predictions) > 0, "应该生成预测结果"

        # 验证预测结果结构
        first = predictions[0]
        assert hasattr(first, 'department')
        assert hasattr(first, 'package_type')
        assert hasattr(first, 'predicted_quantity')
        assert hasattr(first, 'ci_lower')
        assert hasattr(first, 'ci_upper')
        assert hasattr(first, 'confidence')

        # 验证预测值非负
        for pred in predictions:
            assert pred.predicted_quantity >= 0, f"{pred.department} {pred.package_type} 预测量为负"
            assert pred.ci_lower >= 0, f"{pred.department} {pred.package_type} CI下限为负"
            assert pred.ci_upper >= pred.ci_lower, f"{pred.department} {pred.package_type} CI上界小于下界"

    def test_full_workflow_with_real_data_counts(self):
        """测试完整流程：验证预测数量合理性"""
        schedule_path = str(DATA_DIR / "surgery_schedule.csv")
        history_path = str(DATA_DIR / "cssd_history.csv")

        schedule_records = parse_surgery_schedule(schedule_path)
        history_records = load_cssd_history(history_path)
        rate_table = calculate_department_package_rate(history_records)
        predictions = predict_demand(schedule_records, history_records, rate_table)

        # 验证预测数量：8个科室 × 22个包类型 = 176
        assert len(predictions) == 176, f"预期176条预测，实际{len(predictions)}条"

        # 验证涉及的科室
        departments = set(p.department for p in predictions)
        assert len(departments) == 8, f"预期8个科室，实际{len(departments)}个"

    def test_full_workflow_ledger_output(self):
        """测试完整流程：Ledger表格输出"""
        schedule_path = str(DATA_DIR / "surgery_schedule.csv")
        history_path = str(DATA_DIR / "cssd_history.csv")

        schedule_records = parse_surgery_schedule(schedule_path)
        history_records = load_cssd_history(history_path)
        rate_table = calculate_department_package_rate(history_records)
        predictions = predict_demand(schedule_records, history_records, rate_table)

        # 测试无库存参数的 Ledger 格式
        ledger_output = format_ledger(predictions, threshold=0.8)
        assert isinstance(ledger_output, str)
        assert len(ledger_output) > 0, "Ledger 输出不应为空"

        # 验证包含关键内容
        assert "科室" in ledger_output
        assert "包类型" in ledger_output
        assert "预测量" in ledger_output or "预测" in ledger_output

    def test_full_workflow_receipt_format(self):
        """测试完整流程：回执格式化"""
        schedule_path = str(DATA_DIR / "surgery_schedule.csv")
        history_path = str(DATA_DIR / "cssd_history.csv")

        schedule_records = parse_surgery_schedule(schedule_path)
        history_records = load_cssd_history(history_path)
        rate_table = calculate_department_package_rate(history_records)
        predictions = predict_demand(schedule_records, history_records, rate_table)

        # 计算科室统计
        department_stats = parse_department_stats(predictions)

        # 格式化回执
        receipt_text = format_receipt("2026-04-14", predictions, department_stats)
        assert isinstance(receipt_text, str)
        assert len(receipt_text) > 0, "回执输出不应为空"

        # 验证包含关键内容
        assert "供应室" in receipt_text or "无菌包" in receipt_text
        assert "2026-04-14" in receipt_text

    def test_full_workflow_pdf_generation(self):
        """测试完整流程：PDF回执生成"""
        schedule_path = str(DATA_DIR / "surgery_schedule.csv")
        history_path = str(DATA_DIR / "cssd_history.csv")

        schedule_records = parse_surgery_schedule(schedule_path)
        history_records = load_cssd_history(history_path)
        rate_table = calculate_department_package_rate(history_records)
        predictions = predict_demand(schedule_records, history_records, rate_table)

        # 创建临时文件
        with tempfile.NamedTemporaryFile(suffix='.pdf', delete=False) as f:
            temp_path = f.name

        try:
            # 生成 PDF
            generate_pdf_from_predictions("2026-04-14", predictions, temp_path)

            # 验证文件存在
            assert os.path.exists(temp_path), "PDF 文件应该被创建"

            # 验证文件大小（应该大于 1KB）
            file_size = os.path.getsize(temp_path)
            assert file_size > 1024, f"PDF 文件太小 ({file_size} bytes)，可能生成失败"

            # 验证是有效的 PDF（以 %PDF- 开头）
            with open(temp_path, 'rb') as f:
                header = f.read(5)
                assert header == b'%PDF-', f"不是有效的 PDF 文件，头部: {header}"

        finally:
            # 清理临时文件
            if os.path.exists(temp_path):
                os.remove(temp_path)


class TestCLIPredict:
    """测试 CLI predict 命令"""

    def test_cli_predict_help(self):
        """测试 CLI predict --help 显示正确"""
        result = subprocess.run(
            [sys.executable, "-m", "src.cli", "predict", "--help"],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace'
        )

        assert result.returncode == 0, f"predict --help 应该成功: {result.stderr}"
        stdout_lower = (result.stdout or "").lower()
        assert "--schedule" in stdout_lower or "-s" in stdout_lower
        assert "--history" in stdout_lower or "-h" in stdout_lower

    def test_cli_predict_execution(self):
        """测试 CLI predict 命令执行"""
        schedule_path = str(DATA_DIR / "surgery_schedule.csv")
        history_path = str(DATA_DIR / "cssd_history.csv")

        # 创建临时输出目录
        with tempfile.TemporaryDirectory() as tmpdir:
            result = subprocess.run(
                [
                    sys.executable, "-m", "src.cli", "predict",
                    "--schedule", schedule_path,
                    "--history", history_path,
                    "--output", tmpdir
                ],
                cwd=str(PROJECT_ROOT),
                capture_output=True,
                text=True,
                encoding='utf-8',
                errors='replace'
            )

            assert result.returncode == 0, f"predict 命令应该成功: {result.stderr}"
            stdout_lower = (result.stdout or "").lower()
            assert "predictions" in stdout_lower or "预测" in result.stdout

            # 验证输出文件
            output_dir = Path(tmpdir)
            predictions_file = output_dir / "predictions_detailed.csv"
            ledger_file = output_dir / "ledger.csv"

            assert predictions_file.exists(), f"详细预测文件应该存在: {predictions_file}"
            assert ledger_file.exists(), f"Ledger 汇总文件应该存在: {ledger_file}"

            # 验证 CSV 内容
            with open(predictions_file, 'r', encoding='utf-8') as f:
                content = f.read()
                assert "科室" in content
                assert "无菌包类型" in content
                assert "预测量" in content

    def test_cli_predict_no_output(self):
        """测试 CLI predict 不指定输出目录（仅 stdout）"""
        schedule_path = str(DATA_DIR / "surgery_schedule.csv")
        history_path = str(DATA_DIR / "cssd_history.csv")

        result = subprocess.run(
            [
                sys.executable, "-m", "src.cli", "predict",
                "--schedule", schedule_path,
                "--history", history_path
            ],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace'
        )

        assert result.returncode == 0, f"predict 命令应该成功: {result.stderr}"
        stdout_lower = (result.stdout or "").lower()
        assert "ledger" in stdout_lower or "无菌包" in result.stdout


class TestCLIReceipt:
    """测试 CLI receipt 命令"""

    def test_cli_receipt_help(self):
        """测试 CLI receipt --help 显示正确"""
        result = subprocess.run(
            [sys.executable, "-m", "src.cli", "receipt", "--help"],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace'
        )

        assert result.returncode == 0, f"receipt --help 应该成功: {result.stderr}"
        stdout_lower = (result.stdout or "").lower()
        assert "--date" in stdout_lower or "-d" in stdout_lower
        assert "--schedule" in stdout_lower or "-s" in stdout_lower
        assert "--output" in stdout_lower or "-o" in stdout_lower

    def test_cli_receipt_execution(self):
        """测试 CLI receipt 命令执行"""
        schedule_path = str(DATA_DIR / "surgery_schedule.csv")
        history_path = str(DATA_DIR / "cssd_history.csv")

        # 创建临时 PDF 文件
        with tempfile.NamedTemporaryFile(suffix='.pdf', delete=False) as f:
            temp_pdf_path = f.name

        try:
            result = subprocess.run(
                [
                    sys.executable, "-m", "src.cli", "receipt",
                    "--date", "2026-04-14",
                    "--schedule", schedule_path,
                    "--history", history_path,
                    "--output", temp_pdf_path
                ],
                cwd=str(PROJECT_ROOT),
                capture_output=True,
                text=True,
                encoding='utf-8',
                errors='replace'
            )

            assert result.returncode == 0, f"receipt 命令应该成功: {result.stderr}"
            stdout_lower = (result.stdout or "").lower()
            assert "pdf" in stdout_lower or "回执" in result.stdout

            # 验证 PDF 文件存在
            assert os.path.exists(temp_pdf_path), "PDF 文件应该被创建"

            # 验证 PDF 大小
            file_size = os.path.getsize(temp_pdf_path)
            assert file_size > 1024, f"PDF 文件太小 ({file_size} bytes)"

            # 验证是有效的 PDF
            with open(temp_pdf_path, 'rb') as f:
                header = f.read(5)
                assert header == b'%PDF-', f"不是有效的 PDF: {header}"

        finally:
            # 清理临时文件
            if os.path.exists(temp_pdf_path):
                os.remove(temp_pdf_path)


class TestOutputFiles:
    """测试输出文件内容正确性"""

    def test_predictions_detailed_csv_structure(self):
        """验证 predictions_detailed.csv 结构正确"""
        schedule_path = str(DATA_DIR / "surgery_schedule.csv")
        history_path = str(DATA_DIR / "cssd_history.csv")

        with tempfile.TemporaryDirectory() as tmpdir:
            # 执行预测
            subprocess.run(
                [
                    sys.executable, "-m", "src.cli", "predict",
                    "--schedule", schedule_path,
                    "--history", history_path,
                    "--output", tmpdir
                ],
                cwd=str(PROJECT_ROOT),
                capture_output=True,
                text=True
            )

            # 读取详细预测文件
            predictions_file = Path(tmpdir) / "predictions_detailed.csv"
            with open(predictions_file, 'r', encoding='utf-8') as f:
                lines = f.readlines()

            # 验证表头
            header = lines[0].strip()
            expected_headers = ['科室', '无菌包类型', '预测量', 'CI下限', 'CI上限', '数据来源', '置信度', '历史天数', '手术数量']
            for h in expected_headers:
                assert h in header, f"表头应包含 {h}"

            # 验证数据行数（176条数据 + 1行表头 = 177行）
            assert len(lines) == 177, f"预期177行（含表头），实际{len(lines)}行"

    def test_ledger_csv_structure(self):
        """验证 ledger.csv 结构正确"""
        schedule_path = str(DATA_DIR / "surgery_schedule.csv")
        history_path = str(DATA_DIR / "cssd_history.csv")

        with tempfile.TemporaryDirectory() as tmpdir:
            # 执行预测
            subprocess.run(
                [
                    sys.executable, "-m", "src.cli", "predict",
                    "--schedule", schedule_path,
                    "--history", history_path,
                    "--output", tmpdir
                ],
                cwd=str(PROJECT_ROOT),
                capture_output=True,
                text=True
            )

            # 读取 Ledger 文件
            ledger_file = Path(tmpdir) / "ledger.csv"
            with open(ledger_file, 'r', encoding='utf-8') as f:
                lines = f.readlines()

            # 验证表头
            header = lines[0].strip()
            expected_headers = ['科室', '无菌包类型', '预测量', 'CI下限', 'CI上限', '预警']
            for h in expected_headers:
                assert h in header, f"Ledger 表头应包含 {h}"

            # 验证数据行数
            assert len(lines) == 177, f"预期177行（含表头），实际{len(lines)}行"


class TestIntegrationWithDifferentThresholds:
    """测试不同阈值下的集成"""

    def test_threshold_070(self):
        """测试阈值 0.7"""
        schedule_path = str(DATA_DIR / "surgery_schedule.csv")
        history_path = str(DATA_DIR / "cssd_history.csv")

        schedule_records = parse_surgery_schedule(schedule_path)
        history_records = load_cssd_history(history_path)
        rate_table = calculate_department_package_rate(history_records)
        predictions = predict_demand(schedule_records, history_records, rate_table)

        ledger = format_ledger(predictions, threshold=0.7)
        assert isinstance(ledger, str)
        assert len(ledger) > 0

    def test_threshold_090(self):
        """测试阈值 0.9"""
        schedule_path = str(DATA_DIR / "surgery_schedule.csv")
        history_path = str(DATA_DIR / "cssd_history.csv")

        schedule_records = parse_surgery_schedule(schedule_path)
        history_records = load_cssd_history(history_path)
        rate_table = calculate_department_package_rate(history_records)
        predictions = predict_demand(schedule_records, history_records, rate_table)

        ledger = format_ledger(predictions, threshold=0.9)
        assert isinstance(ledger, str)
        assert len(ledger) > 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
