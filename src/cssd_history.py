"""
CSSD历史消耗数据加载模块
解析CSSD历史消耗CSV文件，返回结构化的消耗记录列表
"""

from dataclasses import dataclass
from datetime import datetime
from typing import List
import pandas as pd


@dataclass
class CSSDRecord:
    """CSSD消耗记录数据类"""
    date: str  # 日期，格式 YYYY-MM-DD
    department: str  # 科室
    surgery_type: str  # 手术类型
    package_type: str  # 无菌包类型
    quantity: int  # 消耗数量

    def __post_init__(self):
        """数据验证和类型转换"""
        # 确保日期格式正确
        if isinstance(self.date, str):
            try:
                datetime.strptime(self.date, '%Y-%m-%d')
            except ValueError:
                raise ValueError(f"日期格式错误: {self.date}，期望 YYYY-MM-DD")

        # 确保消耗数量为非负整数
        if self.quantity < 0:
            raise ValueError(f"消耗数量不能为负数: {self.quantity}")


def load_cssd_history(csv_path: str) -> List[CSSDRecord]:
    """
    解析CSSD历史消耗CSV文件

    Args:
        csv_path: CSV 文件路径

    Returns:
        List[CSSDRecord]: 结构化的CSSD消耗记录列表

    Raises:
        FileNotFoundError: CSV 文件不存在
        ValueError: CSV 格式错误或必要字段缺失
    """
    try:
        df = pd.read_csv(csv_path)
    except FileNotFoundError:
        raise FileNotFoundError(f"找不到CSSD历史文件: {csv_path}")
    except Exception as e:
        raise ValueError(f"读取CSSD历史文件失败: {e}")

    # 检查必要字段
    required_columns = ['日期', '科室', '手术类型', '无菌包类型', '消耗数量']
    missing_columns = [col for col in required_columns if col not in df.columns]
    if missing_columns:
        raise ValueError(f"CSSD历史CSV缺少必要字段: {', '.join(missing_columns)}")

    records = []
    for idx, row in df.iterrows():
        try:
            # 处理空值
            date = str(row['日期']).strip() if pd.notna(row['日期']) else ''
            department = str(row['科室']).strip() if pd.notna(row['科室']) else ''
            surgery_type = str(row['手术类型']).strip() if pd.notna(row['手术类型']) else ''
            package_type = str(row['无菌包类型']).strip() if pd.notna(row['无菌包类型']) else ''
            quantity = int(row['消耗数量']) if pd.notna(row['消耗数量']) else 0

            # 跳过空行
            if not date and not department:
                continue

            # 验证必要字段非空
            if not date:
                raise ValueError(f"第 {idx + 2} 行：日期不能为空")
            if not department:
                raise ValueError(f"第 {idx + 2} 行：科室不能为空")
            if not surgery_type:
                raise ValueError(f"第 {idx + 2} 行：手术类型不能为空")
            if not package_type:
                raise ValueError(f"第 {idx + 2} 行：无菌包类型不能为空")

            record = CSSDRecord(
                date=date,
                department=department,
                surgery_type=surgery_type,
                package_type=package_type,
                quantity=quantity
            )
            records.append(record)

        except ValueError as e:
            # 重新抛出带有行号的信息
            raise ValueError(f"第 {idx + 2} 行数据解析错误: {e}")
        except Exception as e:
            raise ValueError(f"第 {idx + 2} 行未知错误: {e}")

    return records


def filter_by_date_range(records: List[CSSDRecord], start_date: str, end_date: str) -> List[CSSDRecord]:
    """
    按日期范围过滤记录

    Args:
        records: CSSD消耗记录列表
        start_date: 开始日期（YYYY-MM-DD）
        end_date: 结束日期（YYYY-MM-DD）

    Returns:
        List[CSSDRecord]: 过滤后的记录列表
    """
    start = datetime.strptime(start_date, '%Y-%m-%d')
    end = datetime.strptime(end_date, '%Y-%m-%d')

    filtered = []
    for record in records:
        record_date = datetime.strptime(record.date, '%Y-%m-%d')
        if start <= record_date <= end:
            filtered.append(record)
    return filtered


def group_by_department_package(records: List[CSSDRecord]) -> dict:
    """
    按科室和无菌包类型分组统计

    Args:
        records: CSSD消耗记录列表

    Returns:
        dict: {(科室, 无菌包类型): [记录列表]} 的字典
    """
    grouped = {}
    for record in records:
        key = (record.department, record.package_type)
        if key not in grouped:
            grouped[key] = []
        grouped[key].append(record)
    return grouped
