"""
Flask Web 服务器
提供预测和回执的 Web 界面
"""

import logging
import os
import sys
from datetime import datetime
from pathlib import Path

from flask import Flask, render_template, request, jsonify, send_file

# 添加 src 目录到路径，以便直接运行
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.surgery_parser import parse_surgery_schedule
from src.cssd_history import load_cssd_history
from src.consumption_rate import calculate_department_package_rate
from src.forecast_engine import predict_demand, get_prediction_summary, get_last_week_actual, add_comparison_data
from src.ledger_output import predictions_to_html_table
from src.receipt_formatter import parse_department_stats
from src.pdf_receipt import generate_pdf_from_predictions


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


setup_logging()

# 获取项目根目录和模板路径
BASE_DIR = Path(__file__).parent.parent
TEMPLATE_DIR = BASE_DIR / 'templates'

app = Flask(__name__,
            template_folder=str(TEMPLATE_DIR))
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 最大 16MB 上传文件
app.config['JSON_AS_ASCII'] = False  # JSON 响应中文不转义


def get_data_dir():
    """获取示例数据目录路径"""
    return Path(__file__).parent.parent / 'data'


@app.route('/')
def index():
    """
    预测首页
    提供上传手术排程和历史数据，执行预测的功能
    """
    return render_template('index.html')


@app.route('/predict', methods=['POST'])
def predict():
    """
    执行预测 API

    接收手术排程 CSV 和 CSSD 历史 CSV 文件，执行预测，
    返回 JSON {ledger_html, summary, warnings}
    """
    try:
        # 检查文件是否上传
        if 'schedule' not in request.files or 'history' not in request.files:
            return jsonify({'error': '请上传手术排程和 CSSD 历史数据文件'}), 400

        schedule_file = request.files['schedule']
        history_file = request.files['history']

        if schedule_file.filename == '' or history_file.filename == '':
            return jsonify({'error': '请选择有效的文件'}), 400

        # 读取文件内容并保存到临时文件供解析模块使用
        import tempfile
        schedule_content = schedule_file.read().decode('utf-8')
        history_content = history_file.read().decode('utf-8')

        # 保存到临时文件供解析模块使用
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            schedule_path = f.name
            f.write(schedule_content)

        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            history_path = f.name
            f.write(history_content)

        try:
            # 解析数据
            schedule_records = parse_surgery_schedule(schedule_path)
            history_records = load_cssd_history(history_path)

            # 计算消耗率
            rate_table = calculate_department_package_rate(history_records)

            # 执行预测
            threshold = float(request.form.get('threshold', 0.8))
            predictions = predict_demand(schedule_records, history_records, rate_table)

            # 是否进行历史对比
            do_compare = request.form.get('compare', 'false').lower() == 'true'
            if do_compare:
                # 从排程记录获取预测日期
                schedule_date = None
                if schedule_records:
                    schedule_date = schedule_records[0].date
                if schedule_date:
                    last_week_actual = get_last_week_actual(history_records, schedule_date)
                    predictions = add_comparison_data(predictions, last_week_actual)

            # 获取汇总
            summary = get_prediction_summary(predictions)

            # 生成 HTML 表格
            ledger_html = predictions_to_html_table(predictions, threshold=threshold, show_comparison=do_compare)

            # 生成预警列表
            warnings = []
            for pred in predictions:
                if pred.confidence == 'low':
                    warnings.append({
                        'department': pred.department,
                        'package_type': pred.package_type,
                        'reason': f'数据历史不足（{pred.history_days}天），置信度低'
                    })

            # 返回 JSON 响应
            return jsonify({
                'ledger_html': ledger_html,
                'summary': {
                    'total_predictions': summary['total_predictions'],
                    'departments': summary['departments'],
                    'total_quantity': summary['total_quantity'],
                    'high_confidence_count': summary['high_confidence_count'],
                    'low_confidence_count': summary['low_confidence_count']
                },
                'warnings': warnings[:10],  # 最多返回 10 条预警
                'compare': do_compare,
                'comparison_data': [
                    {
                        'department': p.department,
                        'package_type': p.package_type,
                        'predicted_quantity': p.predicted_quantity,
                        'last_week_actual': p.last_week_actual,
                        'compare_ratio': p.compare_ratio
                    }
                    for p in predictions if p.last_week_actual is not None
                ] if do_compare else []
            })

        finally:
            # 清理临时文件
            os.unlink(schedule_path)
            os.unlink(history_path)

    except Exception as e:
        app.logger.error(f'预测出错: {e}')
        return jsonify({'error': f'预测失败: {str(e)}'}), 500


@app.route('/receipt/<date>')
def receipt(date):
    """
    回执预览页面

    显示指定日期的预测清单表格（只读格式）
    """
    try:
        # 验证日期格式
        try:
            datetime.strptime(date, '%Y-%m-%d')
        except ValueError:
            return '无效的日期格式', 400

        # 获取数据文件路径
        data_dir = get_data_dir()
        schedule_path = data_dir / 'surgery_schedule.csv'
        history_path = data_dir / 'cssd_history.csv'

        if not schedule_path.exists() or not history_path.exists():
            return '示例数据文件不存在，请先运行预测', 404

        # 加载数据
        schedule_records = parse_surgery_schedule(str(schedule_path))
        history_records = load_cssd_history(str(history_path))
        rate_table = calculate_department_package_rate(history_records)
        predictions = predict_demand(schedule_records, history_records, rate_table)

        # 计算科室统计
        department_stats = parse_department_stats(predictions)

        # 渲染回执页面
        return render_template('receipt.html',
                             date=date,
                             predictions=predictions,
                             department_stats=department_stats)

    except Exception as e:
        app.logger.error(f'回执预览出错: {e}')
        return f'加载回执失败: {str(e)}', 500


@app.route('/receipt/<date>/pdf')
def receipt_pdf(date):
    """
    下载指定日期的回执 PDF

    Args:
        date: 日期（YYYY-MM-DD格式）
    """
    try:
        # 验证日期格式
        try:
            datetime.strptime(date, '%Y-%m-%d')
        except ValueError:
            return '无效的日期格式', 400

        # 获取数据文件路径
        data_dir = get_data_dir()
        schedule_path = data_dir / 'surgery_schedule.csv'
        history_path = data_dir / 'cssd_history.csv'

        if not schedule_path.exists() or not history_path.exists():
            return '示例数据文件不存在', 404

        # 加载数据
        schedule_records = parse_surgery_schedule(str(schedule_path))
        history_records = load_cssd_history(str(history_path))
        rate_table = calculate_department_package_rate(history_records)
        predictions = predict_demand(schedule_records, history_records, rate_table)

        # 生成 PDF
        import tempfile
        output_dir = tempfile.gettempdir()
        pdf_path = os.path.join(output_dir, f'receipt_{date}.pdf')

        generate_pdf_from_predictions(date, predictions, pdf_path)

        return send_file(pdf_path, as_attachment=True, download_name=f'receipt_{date}.pdf')

    except Exception as e:
        app.logger.error(f'PDF 生成出错: {e}')
        return f'PDF 生成失败: {str(e)}', 500


@app.errorhandler(400)
def bad_request(e):
    """400 错误处理"""
    return jsonify({'error': '请求参数错误'}), 400


@app.errorhandler(404)
def not_found(e):
    """404 错误处理"""
    return jsonify({'error': '页面不存在'}), 404


@app.errorhandler(500)
def internal_error(e):
    """500 错误处理"""
    app.logger.error(f'服务器内部错误: {e}')
    return jsonify({'error': '服务器内部错误'}), 500


if __name__ == '__main__':
    # 获取端口（支持环境变量配置）
    port = int(os.environ.get('PORT', 5000))
    debug = os.environ.get('FLASK_DEBUG', 'false').lower() == 'true'

    print(f"启动 Flask 服务器: http://127.0.0.1:{port}")
    app.run(host='0.0.0.0', port=port, debug=debug)