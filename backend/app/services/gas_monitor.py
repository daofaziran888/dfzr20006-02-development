"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class GasMonitorService(BaseModuleService):
    MODULE = "gas_monitor"
    ENTITY = "监测记录"
    OPERATION_TERM = "记录监测"
    LIST_FIELDS = ["监测位置", "瓦斯浓度", "一氧化碳", "监测时刻", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["监测位置", "瓦斯浓度", "一氧化碳"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"记录监测": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = []
