"""__NAME__领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class LicenseMgrService(BaseModuleService):
    MODULE = "license_mgr"
    ENTITY = "许可证"
    OPERATION_TERM = "更新证照"
    LIST_FIELDS = ["证照类型", "发证机关", "有效期至", "年检状态", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["证照类型", "发证机关", "有效期至"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"更新证照": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = []
