#!/usr/bin/env python3
"""
sterile-pack-demand-forecast 项目入口脚本

用法:
    python run.py cli                    # 执行 CLI 预测命令
    python run.py web                    # 启动 Flask Web 服务器
    python run.py test                   # 运行 pytest 测试套件
    python run.py --help                 # 显示帮助信息
"""

import os
import sys
from pathlib import Path

# 确保项目根目录在 sys.path 中
PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))


def run_cli(args=None):
    """执行 CLI 命令"""
    from src import cli
    sys.argv = ['cli'] + (args or [])
    cli.cli()


def run_web():
    """启动 Flask Web 服务器"""
    from src.app import app
    port = int(os.environ.get('PORT', 5000))
    debug = os.environ.get('FLASK_DEBUG', 'false').lower() == 'true'
    print(f"启动 Flask 服务器: http://127.0.0.1:{port}")
    print("按 Ctrl+C 停止服务器")
    app.run(host='0.0.0.0', port=port, debug=debug)


def run_test():
    """运行 pytest 测试套件"""
    import pytest
    sys.exit(pytest.main(['tests/', '-v', '--cov=src', '--cov-report=term-missing']))


def main():
    # 手动解析第一个位置参数以确定命令
    if len(sys.argv) > 1 and sys.argv[1] in ['cli', 'web', 'test']:
        command = sys.argv[1]
        remaining_args = sys.argv[2:]
    else:
        command = None
        remaining_args = sys.argv[1:]

    if command == 'cli':
        run_cli(remaining_args)
    elif command == 'web':
        run_web()
    elif command == 'test':
        run_test()
    else:
        # 显示帮助信息
        print('手术室无菌包需求预测器 - 项目入口')
        print()
        print('用法:')
        print('    python run.py cli                    # 执行 CLI 预测命令')
        print('    python run.py web                    # 启动 Flask Web 服务器')
        print('    python run.py test                   # 运行 pytest 测试套件')
        print('    python run.py --help                 # 显示帮助信息')
        print()
        print('可用命令:')
        print('  cli     执行 CLI 预测命令')
        print('  web     启动 Flask Web 服务器')
        print('  test    运行 pytest 测试套件')
        print()
        print('示例:')
        print('  python run.py cli --schedule data/surgery_schedule.csv --history data/cssd_history.csv --output output/')
        print('  python run.py web')
        print('  python run.py test')


if __name__ == '__main__':
    main()
