"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class DrillRecordService(BaseModuleService):
    MODULE = "drill_record"
    ENTITY = "演练活动"
    OPERATION_TERM = "记录演练"
    LIST_FIELDS = ["演练日期", "参演人数", "演练科目", "评估得分", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["演练日期", "参演人数", "演练科目"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"记录演练": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = []
