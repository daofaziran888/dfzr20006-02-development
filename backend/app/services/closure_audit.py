"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ClosureAuditService(BaseModuleService):
    MODULE = "closure_audit"
    ENTITY = "闭坑方案"
    OPERATION_TERM = "审核闭坑"
    LIST_FIELDS = ["闭坑范围", "回填方案", "复垦面积", "验收标准", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["闭坑范围", "回填方案", "复垦面积"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"审核闭坑": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = []
