"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class TrainingSafeService(BaseModuleService):
    MODULE = "training_safe"
    ENTITY = "培训记录"
    OPERATION_TERM = "登记培训"
    LIST_FIELDS = ["培训主题", "培训讲师", "参训人次", "考核通过率", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["培训主题", "培训讲师", "参训人次"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"登记培训": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = []
