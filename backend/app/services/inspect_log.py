"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class InspectLogService(BaseModuleService):
    MODULE = "inspect_log"
    ENTITY = "检查结果"
    OPERATION_TERM = "登记巡检"
    LIST_FIELDS = ["检查点位", "检查项目", "检查结论", "问题描述", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["检查点位", "检查项目", "检查结论"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"登记巡检": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = []
