"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class VentilationService(BaseModuleService):
    MODULE = "ventilation"
    ENTITY = "通风方案"
    OPERATION_TERM = "核定通风"
    LIST_FIELDS = ["风量设计", "风机型号", "风路长度", "测风频率", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["风量设计", "风机型号", "风路长度"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"核定通风": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = []
