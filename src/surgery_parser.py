"""
手术排程解析模块
解析手术排程 CSV 文件，返回结构化的手术记录列表
"""

from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional
import pandas as pd


@dataclass
class SurgeryRecord:
    """手术记录数据类"""
    date: str  # 日期，格式 YYYY-MM-DD
    department: str  # 科室
    operating_room: str  # 手术室编号
    surgery_type: str  # 手术类型（按专科分类）
    surgeon: str  # 主刀医生
    expected_duration: float  # 预计手术时长（小时）
    notes: Optional[str] = None  # 备注字段

    def __post_init__(self):
        """数据验证和类型转换"""
        # 确保日期格式正确
        if isinstance(self.date, str):
            try:
                datetime.strptime(self.date, '%Y-%m-%d')
            except ValueError:
                raise ValueError(f"日期格式错误: {self.date}，期望 YYYY-MM-DD")

        # 确保时长为非负数
        if self.expected_duration < 0:
            raise ValueError(f"预计时长不能为负数: {self.expected_duration}")


def parse_surgery_schedule(csv_path: str) -> List[SurgeryRecord]:
    """
    解析手术排程 CSV 文件

    Args:
        csv_path: CSV 文件路径

    Returns:
        List[SurgeryRecord]: 结构化的手术记录列表

    Raises:
        FileNotFoundError: CSV 文件不存在
        ValueError: CSV 格式错误或必要字段缺失
    """
    try:
        df = pd.read_csv(csv_path)
    except FileNotFoundError:
        raise FileNotFoundError(f"找不到手术排程文件: {csv_path}")
    except Exception as e:
        raise ValueError(f"读取手术排程文件失败: {e}")

    # 检查必要字段
    required_columns = ['日期', '科室', '手术室', '手术类型', '主刀', '预计时长']
    missing_columns = [col for col in required_columns if col not in df.columns]
    if missing_columns:
        raise ValueError(f"手术排程 CSV 缺少必要字段: {', '.join(missing_columns)}")

    records = []
    for idx, row in df.iterrows():
        try:
            # 处理空值
            date = str(row['日期']).strip() if pd.notna(row['日期']) else ''
            department = str(row['科室']).strip() if pd.notna(row['科室']) else ''
            operating_room = str(row['手术室']).strip() if pd.notna(row['手术室']) else ''
            surgery_type = str(row['手术类型']).strip() if pd.notna(row['手术类型']) else ''
            surgeon = str(row['主刀']).strip() if pd.notna(row['主刀']) else ''
            expected_duration = float(row['预计时长']) if pd.notna(row['预计时长']) else 0.0
            notes = str(row['备注']).strip() if '备注' in row and pd.notna(row['备注']) else None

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

            record = SurgeryRecord(
                date=date,
                department=department,
                operating_room=operating_room,
                surgery_type=surgery_type,
                surgeon=surgeon,
                expected_duration=expected_duration,
                notes=notes
            )
            records.append(record)

        except ValueError as e:
            # 重新抛出带有行号的信息
            raise ValueError(f"第 {idx + 2} 行数据解析错误: {e}")
        except Exception as e:
            raise ValueError(f"第 {idx + 2} 行未知错误: {e}")

    return records


def group_by_department_and_surgery(records: List[SurgeryRecord]) -> dict:
    """
    按科室和手术类型合并统计手术记录

    Args:
        records: 手术记录列表

    Returns:
        dict: {(科室, 手术类型): [记录列表]} 的字典
    """
    grouped = {}
    for record in records:
        key = (record.department, record.surgery_type)
        if key not in grouped:
            grouped[key] = []
        grouped[key].append(record)
    return grouped
