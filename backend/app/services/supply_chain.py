"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class SupplyChainService(BaseModuleService):
    MODULE = "supply_chain"
    ENTITY = "物资申请"
    OPERATION_TERM = "审批物资"
    LIST_FIELDS = ["物资名称", "规格型号", "申请数量", "紧急程度", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["物资名称", "规格型号", "申请数量"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"审批物资": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = []
