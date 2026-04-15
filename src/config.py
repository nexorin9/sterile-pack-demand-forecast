"""
配置模块

定义系统默认配置参数，支持从 .env 文件覆盖
"""

import os
from pathlib import Path
from typing import Optional

# 尝试加载 python-dotenv
try:
    from dotenv import load_dotenv
    # 查找项目根目录的 .env 文件
    env_path = Path(__file__).parent.parent / '.env'
    if env_path.exists():
        load_dotenv(env_path)
except ImportError:
    pass


# =============================================================================
# 核心配置参数
# =============================================================================

# 库存预警阈值：当预测消耗量超过库存的此比例时触发预警
DEFAULT_THRESHOLD: float = float(os.getenv('DEFAULT_THRESHOLD', 0.8))

# 置信区间置信度（用于计算预测区间）
CI_LEVEL: float = float(os.getenv('CI_LEVEL', 0.95))

# 历史数据回溯天数
HISTORY_DAYS: int = int(os.getenv('HISTORY_DAYS', 90))

# 指数平滑因子（0 < alpha < 1）
# 值越大，对近期数据越敏感
DEFAULT_SMOOTHING_FACTOR: float = float(os.getenv('DEFAULT_SMOOTHING_FACTOR', 0.3))


# =============================================================================
# Z-Score 映射表（基于置信度）
# =============================================================================

# 95% 置信区间对应的 Z-score
Z_SCORE_95: float = 1.96

# 90% 置信区间对应的 Z-score
Z_SCORE_90: float = 1.645


# =============================================================================
# 路径配置
# =============================================================================

# 默认数据目录
DEFAULT_DATA_DIR: str = os.getenv('DEFAULT_DATA_DIR', 'data')

# 默认输出目录
DEFAULT_OUTPUT_DIR: str = os.getenv('DEFAULT_OUTPUT_DIR', 'output')

# 默认日志目录
DEFAULT_LOG_DIR: str = os.getenv('DEFAULT_LOG_DIR', 'logs')


# =============================================================================
# Flask 配置
# =============================================================================

# Flask 密钥
FLASK_SECRET_KEY: Optional[str] = os.getenv('FLASK_SECRET_KEY')

# Flask 最大内容长度（字节）
MAX_CONTENT_LENGTH: int = int(os.getenv('MAX_CONTENT_LENGTH', 16 * 1024 * 1024))  # 16MB


# =============================================================================
# 预测引擎配置
# =============================================================================

# 最小历史数据量要求（低于此值使用默认降级策略）
MIN_HISTORY_FOR_HIGH_CONFIDENCE: int = int(os.getenv('MIN_HISTORY_FOR_HIGH_CONFIDENCE', 30))

# 数据不足时的默认预测量
DEFAULT_PREDICTION_QUANTITY: float = float(os.getenv('DEFAULT_PREDICTION_QUANTITY', 1.0))

# 置信度评估：残差变异系数阈值
CONFIDENCE_CV_THRESHOLD: float = float(os.getenv('CONFIDENCE_CV_THRESHOLD', 0.3))


# =============================================================================
# 辅助函数
# =============================================================================

def get_config(name: str, default=None):
    """
    获取配置值

    Args:
        name: 配置名称
        default: 默认值（如果配置不存在）

    Returns:
        配置值
    """
    return os.getenv(name, default)


def reload_config():
    """
    重新加载配置（适用于配置文件变更后）
    """
    global DEFAULT_THRESHOLD, CI_LEVEL, HISTORY_DAYS, DEFAULT_SMOOTHING_FACTOR
    global DEFAULT_DATA_DIR, DEFAULT_OUTPUT_DIR, DEFAULT_LOG_DIR
    global FLASK_SECRET_KEY, MAX_CONTENT_LENGTH
    global MIN_HISTORY_FOR_HIGH_CONFIDENCE, DEFAULT_PREDICTION_QUANTITY, CONFIDENCE_CV_THRESHOLD

    # 重新加载 .env 文件
    try:
        from dotenv import load_dotenv
        env_path = Path(__file__).parent.parent / '.env'
        if env_path.exists():
            load_dotenv(env_path, override=True)
    except ImportError:
        pass

    # 重新读取所有配置
    DEFAULT_THRESHOLD = float(os.getenv('DEFAULT_THRESHOLD', 0.8))
    CI_LEVEL = float(os.getenv('CI_LEVEL', 0.95))
    HISTORY_DAYS = int(os.getenv('HISTORY_DAYS', 90))
    DEFAULT_SMOOTHING_FACTOR = float(os.getenv('DEFAULT_SMOOTHING_FACTOR', 0.3))
    DEFAULT_DATA_DIR = os.getenv('DEFAULT_DATA_DIR', 'data')
    DEFAULT_OUTPUT_DIR = os.getenv('DEFAULT_OUTPUT_DIR', 'output')
    DEFAULT_LOG_DIR = os.getenv('DEFAULT_LOG_DIR', 'logs')
    FLASK_SECRET_KEY = os.getenv('FLASK_SECRET_KEY')
    MAX_CONTENT_LENGTH = int(os.getenv('MAX_CONTENT_LENGTH', 16 * 1024 * 1024))
    MIN_HISTORY_FOR_HIGH_CONFIDENCE = int(os.getenv('MIN_HISTORY_FOR_HIGH_CONFIDENCE', 30))
    DEFAULT_PREDICTION_QUANTITY = float(os.getenv('DEFAULT_PREDICTION_QUANTITY', 1.0))
    CONFIDENCE_CV_THRESHOLD = float(os.getenv('CONFIDENCE_CV_THRESHOLD', 0.3))