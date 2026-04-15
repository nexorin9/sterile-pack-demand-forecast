"""
单元测试：手术排程解析模块和CSSD历史数据加载模块
测试 parse_surgery_schedule() 和 load_cssd_history() 的各种场景
"""

import os
import tempfile
import pytest
from src.surgery_parser import (
    SurgeryRecord,
    parse_surgery_schedule,
    group_by_department_and_surgery
)
from src.cssd_history import (
    CSSDRecord,
    load_cssd_history,
    filter_by_date_range,
    group_by_department_package
)


class TestSurgeryParser:
    """测试手术排程解析模块"""

    def test_parse_surgery_schedule_normal(self):
        """测试 parse_surgery_schedule() 正常解析"""
        # 创建临时 CSV 文件
        csv_content = """日期,科室,手术室,手术类型,主刀,预计时长,备注
2026-04-14,骨科,OR1,髋关节置换术,张医生,2.5,无
2026-04-14,普外科,OR2,腹腔镜胆囊切除术,李医生,1.5,无
2026-04-14,泌尿外科,OR3,经尿道前列腺切除术,王医生,1.0,有并发症风险"""

        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            f.write(csv_content)
            temp_path = f.name

        try:
            records = parse_surgery_schedule(temp_path)

            # 验证返回的是列表
            assert isinstance(records, list)
            assert len(records) == 3

            # 验证第一条记录
            assert records[0].date == '2026-04-14'
            assert records[0].department == '骨科'
            assert records[0].operating_room == 'OR1'
            assert records[0].surgery_type == '髋关节置换术'
            assert records[0].surgeon == '张医生'
            assert records[0].expected_duration == 2.5
            assert records[0].notes == '无'

            # 验证第二条记录
            assert records[1].department == '普外科'
            assert records[1].surgery_type == '腹腔镜胆囊切除术'

            # 验证第三条记录
            assert records[2].department == '泌尿外科'
        finally:
            os.unlink(temp_path)

    def test_parse_surgery_schedule_empty_values(self):
        """测试 parse_surgery_schedule() 空值处理"""
        # CSV 中有空的备注字段，应该被处理为 None
        csv_content = """日期,科室,手术室,手术类型,主刀,预计时长,备注
2026-04-14,骨科,OR1,髋关节置换术,张医生,2.5,
2026-04-14,普外科,OR2,腹腔镜胆囊切除术,李医生,1.5,无"""

        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            f.write(csv_content)
            temp_path = f.name

        try:
            records = parse_surgery_schedule(temp_path)

            # 验证空备注被处理为 None
            assert len(records) == 2
            assert records[0].notes is None
            assert records[1].notes == '无'
        finally:
            os.unlink(temp_path)

    def test_parse_surgery_schedule_missing_required_field(self):
        """测试 parse_surgery_schedule() 缺少必填字段"""
        # CSV 中缺少"主刀"字段
        csv_content = """日期,科室,手术室,手术类型,预计时长,备注
2026-04-14,骨科,OR1,髋关节置换术,2.5,无"""

        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            f.write(csv_content)
            temp_path = f.name

        try:
            with pytest.raises(ValueError) as excinfo:
                parse_surgery_schedule(temp_path)
            assert '主刀' in str(excinfo.value)
        finally:
            os.unlink(temp_path)

    def test_parse_surgery_schedule_file_not_found(self):
        """测试 parse_surgery_schedule() 文件不存在"""
        with pytest.raises(FileNotFoundError) as excinfo:
            parse_surgery_schedule('/nonexistent/path/schedule.csv')
        assert '找不到' in str(excinfo.value)

    def test_surgery_record_invalid_date_format(self):
        """测试 SurgeryRecord 日期格式验证"""
        with pytest.raises(ValueError) as excinfo:
            SurgeryRecord(
                date='2026-13-45',  # 无效日期
                department='骨科',
                operating_room='OR1',
                surgery_type='髋关节置换术',
                surgeon='张医生',
                expected_duration=2.5
            )
        assert '日期格式错误' in str(excinfo.value)

    def test_surgery_record_negative_duration(self):
        """测试 SurgeryRecord 负数时长验证"""
        with pytest.raises(ValueError) as excinfo:
            SurgeryRecord(
                date='2026-04-14',
                department='骨科',
                operating_room='OR1',
                surgery_type='髋关节置换术',
                surgeon='张医生',
                expected_duration=-1.0
            )
        assert '不能为负数' in str(excinfo.value)

    def test_group_by_department_and_surgery(self):
        """测试 group_by_department_and_surgery() 分组功能"""
        records = [
            SurgeryRecord('2026-04-14', '骨科', 'OR1', '髋关节置换术', '张医生', 2.5),
            SurgeryRecord('2026-04-14', '骨科', 'OR2', '髋关节置换术', '李医生', 3.0),
            SurgeryRecord('2026-04-14', '普外科', 'OR3', '腹腔镜胆囊切除术', '王医生', 1.5),
        ]

        grouped = group_by_department_and_surgery(records)

        # 验证分组数量
        assert len(grouped) == 2

        # 验证骨科分组（两个髋关节置换术）
        bone_key = ('骨科', '髋关节置换术')
        assert bone_key in grouped
        assert len(grouped[bone_key]) == 2

        # 验证普外科分组
        surgery_key = ('普外科', '腹腔镜胆囊切除术')
        assert surgery_key in grouped
        assert len(grouped[surgery_key]) == 1


class TestCSSDHistory:
    """测试CSSD历史数据加载模块"""

    def test_load_cssd_history_normal(self):
        """测试 load_cssd_history() 正常解析"""
        csv_content = """日期,科室,手术类型,无菌包类型,消耗数量
2026-04-10,骨科,髋关节置换术,手术器械包,5
2026-04-10,骨科,髋关节置换术,骨科专用器械包,3
2026-04-11,普外科,腹腔镜胆囊切除术,腹腔镜器械包,2"""

        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            f.write(csv_content)
            temp_path = f.name

        try:
            records = load_cssd_history(temp_path)

            # 验证返回的是列表
            assert isinstance(records, list)
            assert len(records) == 3

            # 验证第一条记录
            assert records[0].date == '2026-04-10'
            assert records[0].department == '骨科'
            assert records[0].surgery_type == '髋关节置换术'
            assert records[0].package_type == '手术器械包'
            assert records[0].quantity == 5

            # 验证第三条记录
            assert records[2].department == '普外科'
            assert records[2].package_type == '腹腔镜器械包'
        finally:
            os.unlink(temp_path)

    def test_load_cssd_history_missing_field(self):
        """测试 load_cssd_history() 缺少字段"""
        # CSV 中缺少"无菌包类型"字段
        csv_content = """日期,科室,手术类型,消耗数量
2026-04-10,骨科,髋关节置换术,5"""

        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            f.write(csv_content)
            temp_path = f.name

        try:
            with pytest.raises(ValueError) as excinfo:
                load_cssd_history(temp_path)
            assert '无菌包类型' in str(excinfo.value)
        finally:
            os.unlink(temp_path)

    def test_load_cssd_history_file_not_found(self):
        """测试 load_cssd_history() 文件不存在"""
        with pytest.raises(FileNotFoundError) as excinfo:
            load_cssd_history('/nonexistent/path/cssd_history.csv')
        assert '找不到' in str(excinfo.value)

    def test_cssd_record_invalid_date_format(self):
        """测试 CSSDRecord 日期格式验证"""
        with pytest.raises(ValueError) as excinfo:
            CSSDRecord(
                date='2026-13-45',  # 无效日期
                department='骨科',
                surgery_type='髋关节置换术',
                package_type='手术器械包',
                quantity=5
            )
        assert '日期格式错误' in str(excinfo.value)

    def test_cssd_record_negative_quantity(self):
        """测试 CSSDRecord 负数消耗量验证"""
        with pytest.raises(ValueError) as excinfo:
            CSSDRecord(
                date='2026-04-10',
                department='骨科',
                surgery_type='髋关节置换术',
                package_type='手术器械包',
                quantity=-3
            )
        assert '不能为负数' in str(excinfo.value)

    def test_filter_by_date_range(self):
        """测试 filter_by_date_range() 日期过滤功能"""
        records = [
            CSSDRecord('2026-04-08', '骨科', '髋关节置换术', '手术器械包', 5),
            CSSDRecord('2026-04-10', '骨科', '髋关节置换术', '手术器械包', 3),
            CSSDRecord('2026-04-12', '骨科', '髋关节置换术', '手术器械包', 4),
            CSSDRecord('2026-04-15', '骨科', '髋关节置换术', '手术器械包', 6),
        ]

        # 过滤 2026-04-09 到 2026-04-13 的记录
        filtered = filter_by_date_range(records, '2026-04-09', '2026-04-13')

        # 验证只返回范围内的记录
        assert len(filtered) == 2
        assert filtered[0].date == '2026-04-10'
        assert filtered[1].date == '2026-04-12'

    def test_group_by_department_package(self):
        """测试 group_by_department_package() 分组功能"""
        records = [
            CSSDRecord('2026-04-10', '骨科', '髋关节置换术', '手术器械包', 5),
            CSSDRecord('2026-04-11', '骨科', '髋关节置换术', '手术器械包', 3),
            CSSDRecord('2026-04-10', '骨科', '髋关节置换术', '骨科专用器械包', 2),
            CSSDRecord('2026-04-10', '普外科', '腹腔镜胆囊切除术', '腹腔镜器械包', 1),
        ]

        grouped = group_by_department_package(records)

        # 验证分组数量：3个不同组合
        assert len(grouped) == 3

        # 验证骨科-手术器械包分组（两条记录）
        bone_surgery_key = ('骨科', '手术器械包')
        assert bone_surgery_key in grouped
        assert len(grouped[bone_surgery_key]) == 2
        assert grouped[bone_surgery_key][0].quantity == 5
        assert grouped[bone_surgery_key][1].quantity == 3

        # 验证骨科-骨科专用器械包分组
        bone_special_key = ('骨科', '骨科专用器械包')
        assert bone_special_key in grouped
        assert len(grouped[bone_special_key]) == 1

        # 验证普外科-腹腔镜器械包分组
        surgery_key = ('普外科', '腹腔镜器械包')
        assert surgery_key in grouped
        assert len(grouped[surgery_key]) == 1

    def test_cssd_record_zero_quantity(self):
        """测试 CSSDRecord 零消耗量（零是有效值）"""
        record = CSSDRecord(
            date='2026-04-10',
            department='骨科',
            surgery_type='髋关节置换术',
            package_type='手术器械包',
            quantity=0
        )
        assert record.quantity == 0

    def test_surgery_record_zero_duration(self):
        """测试 SurgeryRecord 零时长（零是有效值）"""
        record = SurgeryRecord(
            date='2026-04-14',
            department='骨科',
            operating_room='OR1',
            surgery_type='髋关节置换术',
            surgeon='张医生',
            expected_duration=0.0
        )
        assert record.expected_duration == 0.0
