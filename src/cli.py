"""
CLI 入口模块
提供 predict 和 receipt 两个命令
"""

import logging
import sys
import csv
from pathlib import Path

import click

from .surgery_parser import parse_surgery_schedule
from .cssd_history import load_cssd_history
from .consumption_rate import calculate_department_package_rate
from .forecast_engine import predict_demand, get_prediction_summary, get_last_week_actual, add_comparison_data
from .ledger_output import format_ledger
from .receipt_formatter import format_receipt, parse_department_stats
from .pdf_receipt import generate_pdf_receipt


def setup_logging():
    """配置日志输出到 logs/app.log"""
    log_dir = Path(__file__).parent.parent / 'logs'
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / 'app.log'

    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S',
        handlers=[
            logging.FileHandler(log_path, encoding='utf-8'),
            logging.StreamHandler(sys.stderr)
        ]
    )


# 模块加载时初始化日志
setup_logging()


@click.group()
@click.version_option(version='0.1.0')
def cli():
    """
    手术室无菌包需求预测器

    基于次日手术排程和历史CSSD消耗数据，预测各科室所需无菌包数量。
    """
    pass


@cli.command('predict')
@click.option(
    '--schedule', '-s',
    required=True,
    type=click.Path(exists=True),
    help='手术排程 CSV 文件路径'
)
@click.option(
    '--history', '-H',
    required=True,
    type=click.Path(exists=True),
    help='CSSD 历史消耗 CSV 文件路径'
)
@click.option(
    '--output', '-o',
    type=click.Path(),
    default=None,
    help='输出目录路径（保存 CSV 结果文件）'
)
@click.option(
    '--threshold', '-t',
    type=float,
    default=0.8,
    help='库存预警阈值（默认 0.8，即 80%%）'
)
@click.option(
    '--compare', '-c',
    is_flag=True,
    default=False,
    help='对比上周同期实际消耗量'
)
@click.option(
    '--date', '-d',
    type=str,
    default=None,
    help='预测日期（YYYY-MM-DD格式），用于对比上周同期。默认使用排程中的日期'
)
def predict(schedule: str, history: str, output: str, threshold: float, compare: bool, date: str):
    """
    执行需求预测

    读取手术排程和历史消耗数据，输出预测结果的 Ledger 表格。
    """
    logger = logging.getLogger(__name__)
    try:
        # 解析数据
        click.echo(f"正在读取手术排程: {schedule}")
        schedule_records = parse_surgery_schedule(schedule)
        click.echo(f"  -> 解析到 {len(schedule_records)} 条手术记录")
        logger.info(f"手术排程读取成功: {schedule}, 记录数: {len(schedule_records)}")

        click.echo(f"正在读取 CSSD 历史数据: {history}")
        history_records = load_cssd_history(history)
        click.echo(f"  -> 解析到 {len(history_records)} 条消耗记录")
        logger.info(f"CSSD历史数据读取成功: {history}, 记录数: {len(history_records)}")

        # 计算消耗率
        click.echo("正在计算消耗率...")
        rate_table = calculate_department_package_rate(history_records)
        click.echo(f"  -> 生成 {len(rate_table)} 个科室×包类型组合的消耗率")

        # 执行预测
        click.echo("正在执行预测...")
        predictions = predict_demand(schedule_records, history_records, rate_table)
        click.echo(f"  -> 生成 {len(predictions)} 条预测")

        # 历史对比：获取上周同期实际消耗
        schedule_date = date
        if compare:
            if not schedule_date and schedule_records:
                # 从第一条排程记录获取日期
                schedule_date = schedule_records[0].date
            if schedule_date:
                click.echo(f"正在计算历史对比（{schedule_date} vs 上周同期）...")
                last_week_actual = get_last_week_actual(history_records, schedule_date)
                predictions = add_comparison_data(predictions, last_week_actual)
                matched = sum(1 for p in predictions if p.last_week_actual is not None)
                click.echo(f"  -> 匹配到 {matched} 条上周同期记录")

        # 获取汇总
        summary = get_prediction_summary(predictions)
        click.echo(f"  -> 涉及 {len(summary['departments'])} 个科室")

        # 输出 Ledger 表格到 stdout
        click.echo("\n" + "=" * 60)
        click.echo("无菌包需求预测 Ledger")
        click.echo("=" * 60)
        ledger_output = format_ledger(predictions, threshold=threshold, show_comparison=compare)
        click.echo(ledger_output)

        # 保存详细结果到 CSV
        if output:
            output_path = Path(output)
            # 如果是目录，使用默认文件名
            if output_path.is_dir() or str(output).endswith('/'):
                output_path = output_path / 'predictions_detailed.csv'

            output_path.parent.mkdir(parents=True, exist_ok=True)

            with open(output_path, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                # 写入表头
                header = [
                    '科室', '无菌包类型', '预测量', 'CI下限', 'CI上限',
                    '数据来源', '置信度', '历史天数', '手术数量'
                ]
                if compare:
                    header.extend(['上周实际', '对比%'])
                writer.writerow(header)
                # 写入数据
                for pred in predictions:
                    row = [
                        pred.department,
                        pred.package_type,
                        pred.predicted_quantity,
                        pred.ci_lower,
                        pred.ci_upper,
                        pred.data_source,
                        pred.confidence,
                        pred.history_days,
                        pred.surgery_count
                    ]
                    if compare:
                        row.extend([
                            pred.last_week_actual if pred.last_week_actual is not None else '',
                            f'{pred.compare_ratio:.1f}%' if pred.compare_ratio is not None else ''
                        ])
                    writer.writerow(row)

            click.echo(f"\n详细结果已保存到: {output_path}")

            # 同时保存汇总文件
            summary_path = output_path.parent / 'ledger.csv'
            with open(summary_path, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow(['科室', '无菌包类型', '预测量', 'CI下限', 'CI上限', '预警'])
                for pred in predictions:
                    writer.writerow([
                        pred.department,
                        pred.package_type,
                        pred.predicted_quantity,
                        pred.ci_lower,
                        pred.ci_upper,
                        '⚠️' if (pred.predicted_quantity > 0 and False) else ''  # 预警逻辑由 format_ledger 处理
                    ])
            click.echo(f"Ledger 汇总已保存到: {summary_path}")

        click.echo("\n预测完成!")
        logger.info(f"预测完成: {len(predictions)} 条预测, 涉及 {len(summary['departments'])} 个科室")

    except FileNotFoundError as e:
        logger.error(f"文件未找到: {e}")
        click.echo(f"错误: {e}", err=True)
        sys.exit(1)
    except ValueError as e:
        logger.error(f"数据错误: {e}")
        click.echo(f"数据错误: {e}", err=True)
        sys.exit(1)
    except Exception as e:
        logger.error(f"未知错误: {e}")
        click.echo(f"未知错误: {e}", err=True)
        sys.exit(1)


@cli.command('receipt')
@click.option(
    '--date', '-d',
    required=True,
    help='预测日期（YYYY-MM-DD格式）'
)
@click.option(
    '--schedule', '-s',
    required=True,
    type=click.Path(exists=True),
    help='手术排程 CSV 文件路径'
)
@click.option(
    '--history', '-H',
    required=True,
    type=click.Path(exists=True),
    help='CSSD 历史消耗 CSV 文件路径'
)
@click.option(
    '--output', '-o',
    required=True,
    help='输出 PDF 文件路径'
)
@click.option(
    '--threshold', '-t',
    type=float,
    default=0.8,
    help='库存预警阈值（默认 0.8，即 80%%）'
)
def receipt(date: str, schedule: str, history: str, output: str, threshold: float):
    """
    生成打印机回执（文本 + PDF）

    读取手术排程和历史消耗数据，生成热敏打印机回执和 PDF 文件。
    """
    logger = logging.getLogger(__name__)
    try:
        # 解析数据
        click.echo(f"正在读取手术排程: {schedule}")
        schedule_records = parse_surgery_schedule(schedule)
        click.echo(f"  -> 解析到 {len(schedule_records)} 条手术记录")
        logger.info(f"手术排程读取成功: {schedule}, 记录数: {len(schedule_records)}")

        click.echo(f"正在读取 CSSD 历史数据: {history}")
        history_records = load_cssd_history(history)
        click.echo(f"  -> 解析到 {len(history_records)} 条消耗记录")
        logger.info(f"CSSD历史数据读取成功: {history}, 记录数: {len(history_records)}")

        # 计算消耗率
        click.echo("正在计算消耗率...")
        rate_table = calculate_department_package_rate(history_records)
        click.echo(f"  -> 生成 {len(rate_table)} 个科室×包类型组合的消耗率")

        # 执行预测
        click.echo("正在执行预测...")
        predictions = predict_demand(schedule_records, history_records, rate_table)
        click.echo(f"  -> 生成 {len(predictions)} 条预测")

        # 计算科室统计
        department_stats = parse_department_stats(predictions, threshold=threshold)

        # 生成文本回执并输出到 stdout
        click.echo("\n" + "=" * 60)
        click.echo("热敏打印机回执预览")
        click.echo("=" * 60)
        receipt_text = format_receipt(date, predictions, department_stats)
        click.echo(receipt_text)

        # 生成 PDF 回执
        click.echo(f"\n正在生成 PDF 回执: {output}")
        generate_pdf_receipt(date, predictions, department_stats, output)
        click.echo(f"PDF 回执已保存到: {output}")
        logger.info(f"PDF 回执生成成功: {output}")

        click.echo("\n回执生成完成!")
        logger.info(f"回执生成完成: 日期={date}, 输出={output}")

    except FileNotFoundError as e:
        logger.error(f"文件未找到: {e}")
        click.echo(f"错误: {e}", err=True)
        sys.exit(1)
    except ValueError as e:
        logger.error(f"数据错误: {e}")
        click.echo(f"数据错误: {e}", err=True)
        sys.exit(1)
    except Exception as e:
        logger.error(f"未知错误: {e}")
        click.echo(f"未知错误: {e}", err=True)
        sys.exit(1)


if __name__ == '__main__':
    cli()
