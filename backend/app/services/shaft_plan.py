"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ShaftPlanService(BaseModuleService):
    MODULE = "shaft_plan"
    ENTITY = "巷道方案"
    OPERATION_TERM = "审核方案"
    LIST_FIELDS = ["巷道类型", "断面尺寸", "支护方式", "设计高程", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["巷道类型", "断面尺寸", "支护方式"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"审核方案": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = []
