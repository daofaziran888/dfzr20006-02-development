"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class EmergencyPlanService(BaseModuleService):
    MODULE = "emergency_plan"
    ENTITY = "预案方案"
    OPERATION_TERM = "审核预案"
    LIST_FIELDS = ["预案类型", "响应等级", "指挥架构", "演练周期", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["预案类型", "响应等级", "指挥架构"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"审核预案": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = []
