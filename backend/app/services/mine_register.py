"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class MineRegisterService(BaseModuleService):
    MODULE = "mine_register"
    ENTITY = "矿山"
    OPERATION_TERM = "核定矿山"
    LIST_FIELDS = ["矿山名称", "开采矿种", "设计产能", "矿区面积", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["矿山名称", "开采矿种", "设计产能"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"核定矿山": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = []
