"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class EnvImpactService(BaseModuleService):
    MODULE = "env_impact"
    ENTITY = "环评记录"
    OPERATION_TERM = "记录环评"
    LIST_FIELDS = ["影响因子", "监测频率", "达标状况", "治理措施", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["影响因子", "监测频率", "达标状况"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"记录环评": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = []
