"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class HazardRectifyService(BaseModuleService):
    MODULE = "hazard_rectify"
    ENTITY = "隐患单"
    OPERATION_TERM = "下达整改"
    LIST_FIELDS = ["隐患描述", "风险等级", "整改措施", "整改期限", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["隐患描述", "风险等级", "整改措施"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"下达整改": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = []
