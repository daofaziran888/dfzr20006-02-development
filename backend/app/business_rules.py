"""矿山安全监察管理平台 — 跨模块业务规则引擎。

实现10条真实跨模块数据流、业务规则校验和3类岗位准入规则。
所有规则通过 store 读写内存数据，不引入外部依赖。
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from app.store import store


# ---------------------------------------------------------------------------
# Gas concentration thresholds
# ---------------------------------------------------------------------------
GAS_ALERT_THRESHOLD = 1.0        # 瓦斯浓度 >= 1.0% 触发预警
GAS_EMERGENCY_THRESHOLD = 1.5    # 瓦斯浓度 >= 1.5% 触发紧急停产
CO_ALERT_THRESHOLD = 24          # 一氧化碳 >= 24ppm 触发报警

# License expiry window
LICENSE_EXPIRY_WARNING_DAYS = 30

# Rectification deadline tolerance
RECTIFY_OVERDUE_DAYS = 0         # 超过整改期限即标记逾期


# ===========================================================================
# Cross-module flow 1: 矿山登记 → 证照管理 → 井巷设计
# ===========================================================================

def flow_mine_to_license(mine_id: int) -> dict[str, Any]:
    """检查矿山登记状态以决定证照管理是否可确认。"""
    mine = store.find("mine_register", mine_id)
    if mine is None:
        return {"ok": False, "message": f"矿山 {mine_id} 不存在", "mine": None}
    if mine.get("status") != "已确认":
        return {"ok": False, "message": f"矿山 {mine.get('矿山名称')} 尚未确认，无法颁发证照", "mine": mine}
    return {"ok": True, "message": "", "mine": mine}


def flow_license_to_shaft(mine_id: int) -> dict[str, Any]:
    """井巷设计前提：矿山已确认且持有效证照。"""
    mine_result = flow_mine_to_license(mine_id)
    if not mine_result["ok"]:
        return mine_result
    # 检查有效证照（通过 mine_id 字段匹配）
    licenses = [
        row for row in store.rows("license_mgr")
        if row.get("mine_id") == mine_id and row.get("status") == "已确认"
    ]
    if not licenses:
        return {"ok": False, "message": f"矿山没有有效证照，无法进行井巷设计", "mine": mine_result["mine"]}
    return {"ok": True, "message": "", "mine": mine_result["mine"], "licenses": licenses}


# ===========================================================================
# Cross-module flow 2: 井巷设计 → 通风系统 → 瓦斯监测
# ===========================================================================

def flow_shaft_to_ventilation(shaft_id: int) -> dict[str, Any]:
    """通风系统仅对井巷设计中已确认的巷道生效。"""
    shaft = store.find("shaft_plan", shaft_id)
    if shaft is None:
        return {"ok": False, "message": f"巷道方案 {shaft_id} 不存在"}
    if shaft.get("status") != "已确认":
        return {"ok": False, "message": f"巷道方案 {shaft.get('巷道类型')} 尚未确认"}
    return {"ok": True, "message": "", "shaft": shaft}


def flow_ventilation_to_gas(vent_id: int) -> dict[str, Any]:
    """瓦斯监测点引用通风分区，仅已确认通风方案有效。"""
    vent = store.find("ventilation", vent_id)
    if vent is None:
        return {"ok": False, "message": f"通风方案 {vent_id} 不存在"}
    if vent.get("status") != "已确认":
        return {"ok": False, "message": f"通风方案尚未确认"}
    return {"ok": True, "message": "", "ventilation": vent}


# ===========================================================================
# Cross-module flow 3: 瓦斯监测 → 巡检计划 → 巡检记录
# ===========================================================================

def check_gas_thresholds() -> list[dict[str, Any]]:
    """检查所有已确认的瓦斯监测记录，返回超阈值记录列表。"""
    alerts: list[dict[str, Any]] = []
    for row in store.rows("gas_monitor"):
        if row.get("status") != "已确认":
            continue
        try:
            gas_val = float(str(row.get("瓦斯浓度", "0")).replace("%", ""))
        except ValueError:
            gas_val = 0
        try:
            co_val = float(str(row.get("一氧化碳", "0")))
        except ValueError:
            co_val = 0

        level = "normal"
        if gas_val >= GAS_EMERGENCY_THRESHOLD:
            level = "emergency"
        elif gas_val >= GAS_ALERT_THRESHOLD:
            level = "alert"
        elif co_val >= CO_ALERT_THRESHOLD:
            level = "co_alert"

        if level != "normal":
            alerts.append({**row, "alert_level": level, "gas_value": gas_val, "co_value": co_val})
    return alerts


def gas_trigger_inspect_plan(gas_id: int) -> dict[str, Any]:
    """瓦斯超阈值自动生成巡检计划。"""
    gas = store.find("gas_monitor", gas_id)
    if gas is None:
        return {"ok": False, "message": f"监测记录 {gas_id} 不存在"}
    if gas.get("status") != "已确认":
        return {"ok": False, "message": "监测记录未确认"}

    try:
        gas_val = float(str(gas.get("瓦斯浓度", "0")).replace("%", ""))
    except ValueError:
        gas_val = 0

    if gas_val < GAS_ALERT_THRESHOLD:
        return {"ok": False, "message": f"瓦斯浓度 {gas_val}% 未达预警阈值"}

    # 自动生成巡检计划
    plans = store.rows("inspect_plan")
    new_id = max((int(row.get("id", 0)) for row in plans), default=0) + 1
    plan = {
        "id": new_id,
        "巡检区域": f"{gas.get('监测位置', '')} 瓦斯预警巡检",
        "巡检项目": "瓦斯浓度、一氧化碳浓度、通风状态",
        "计划日期": date.today().isoformat(),
        "检查班组": "安监班组A",
        "登记编号": f"INSP-G{gas_id}",
        "负责人": gas.get("负责人", "安监员"),
        "生效版本": "v1",
        "备注说明": f"由瓦斯监测记录 {gas_id} 自动触发（浓度 {gas_val}%）",
        "status": "已确认",
        "pending": False,
        "abnormal": gas_val >= GAS_EMERGENCY_THRESHOLD,
        "trigger_gas_id": gas_id,
    }
    plans.append(plan)
    return {"ok": True, "message": f"已自动生成巡检计划 {new_id}", "plan": plan}


# ===========================================================================
# Flow 3 扩展：瓦斯/一氧化碳复测派单 → 巡检计划排定 → 巡检记录回执核销
#
# 规则要点：
# 1. 同一点位的瓦斯与一氧化碳分别按各自阈值核定，一条监测记录可命中 0~2 个警情；
# 2. 只有「已确认」记录且读数真正超阈值的指标才能派单，未确认/正常读数不产生复测；
# 3. 派单按（监测记录, 指标）幂等，重复提交返回原单，不重复派单；
# 4. 派单交给巡检计划排定后状态为「已排定」，未排定为「待复测」，均属于待核；
# 5. 巡检记录按实测回执逐项核销：回执填了哪项实测值就核销哪项，缺哪项就保留哪项；
# 6. 已复测派单冻结当时的监测依据，后来确认/派单的告警不能回填为已测。
# ===========================================================================

INDICATOR_GAS = "瓦斯"
INDICATOR_CO = "一氧化碳"
RETEST_INDICATORS = (INDICATOR_GAS, INDICATOR_CO)
RETEST_STATUS_PENDING = "待复测"
RETEST_STATUS_SCHEDULED = "已排定"
RETEST_STATUS_DONE = "已复测"
RETEST_STATUSES = (RETEST_STATUS_PENDING, RETEST_STATUS_SCHEDULED, RETEST_STATUS_DONE)


def _to_float(value: Any) -> float:
    """宽松解析监测读数，无法解析时按 0 处理（与既有阈值检查口径一致）。"""
    try:
        return float(str(value).replace("%", "").strip())
    except (ValueError, TypeError):
        return 0.0


def evaluate_gas_indicators(row: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """按现有阈值逐指标核定一条监测记录，只返回命中阈值的指标。

    正常读数不进入结果，因此正常指标不会产生复测警情，也不会清走另一项警情。
    """
    gas_val = _to_float(row.get("瓦斯浓度", 0))
    co_val = _to_float(row.get("一氧化碳", 0))
    hit: dict[str, dict[str, Any]] = {}
    if gas_val >= GAS_EMERGENCY_THRESHOLD:
        hit[INDICATOR_GAS] = {
            "indicator": INDICATOR_GAS,
            "alert_level": "emergency",
            "reading": gas_val,
            "reading_text": str(row.get("瓦斯浓度", "")),
            "threshold": GAS_EMERGENCY_THRESHOLD,
            "unit": "%",
        }
    elif gas_val >= GAS_ALERT_THRESHOLD:
        hit[INDICATOR_GAS] = {
            "indicator": INDICATOR_GAS,
            "alert_level": "alert",
            "reading": gas_val,
            "reading_text": str(row.get("瓦斯浓度", "")),
            "threshold": GAS_ALERT_THRESHOLD,
            "unit": "%",
        }
    if co_val >= CO_ALERT_THRESHOLD:
        hit[INDICATOR_CO] = {
            "indicator": INDICATOR_CO,
            "alert_level": "co_alert",
            "reading": co_val,
            "reading_text": str(row.get("一氧化碳", "")),
            "threshold": CO_ALERT_THRESHOLD,
            "unit": "ppm",
        }
    return hit


def gas_retest_candidates() -> list[dict[str, Any]]:
    """列出所有已确认记录中命中阈值、可派复测的指标项。"""
    candidates: list[dict[str, Any]] = []
    for row in store.rows("gas_monitor"):
        if row.get("status") != "已确认":
            continue
        for item in evaluate_gas_indicators(row).values():
            candidates.append({
                "gas_id": row["id"],
                "登记编号": row.get("登记编号", ""),
                "监测位置": row.get("监测位置", ""),
                "监测时刻": row.get("监测时刻", ""),
                **item,
            })
    return candidates


def _find_retest_order(gas_id: int, indicator: str) -> dict[str, Any] | None:
    for order in store.retest_orders():
        if order.get("gas_id") == gas_id and order.get("indicator") == indicator:
            return order
    return None


def dispatch_gas_retest(gas_id: int, indicator: str) -> dict[str, Any]:
    """对一条已确认监测记录的某个超阈值指标下达复测派单（幂等）。"""
    gas = store.find("gas_monitor", gas_id)
    if gas is None:
        return {"ok": False, "message": f"监测记录 {gas_id} 不存在", "order": None}
    if gas.get("status") != "已确认":
        return {"ok": False, "message": "监测记录未确认，未确认记录不产生可排定的复测", "order": None}
    if indicator not in RETEST_INDICATORS:
        return {"ok": False, "message": f"复测指标只能是 {RETEST_INDICATORS}", "order": None}

    hit = evaluate_gas_indicators(gas)
    if indicator not in hit:
        return {
            "ok": False,
            "message": f"监测记录 {gas_id} 的{indicator}读数未达阈值，正常读数不能派复测",
            "order": None,
        }

    existing = _find_retest_order(gas_id, indicator)
    if existing is not None:
        return {"ok": True, "message": "该预警项已存在复测派单，沿用原单（幂等）", "order": existing}

    item = hit[indicator]
    orders = store.retest_orders()
    new_id = max((int(row.get("id", 0)) for row in orders), default=0) + 1
    order = {
        "id": new_id,
        "gas_id": gas_id,
        "indicator": indicator,
        "登记编号": gas.get("登记编号", ""),
        "监测位置": gas.get("监测位置", ""),
        "监测时刻": gas.get("监测时刻", ""),
        "alert_level": item["alert_level"],
        # 派单时刻固化监测依据，之后原记录如何变化都不影响本单
        "basis_reading": item["reading_text"],
        "basis_threshold": item["threshold"],
        "unit": item["unit"],
        "status": RETEST_STATUS_PENDING,
        "plan_id": None,
        "inspect_log_id": None,
        "retest_reading": None,
        "retest_conclusion": None,
        "completed_at": None,
        "dispatch_note": f"由监测记录 {gas_id}（{gas.get('监测时刻', '')}）{indicator} {item['reading_text']} 触发",
    }
    orders.append(order)
    return {"ok": True, "message": f"已下达复测派单 {new_id}（{indicator}）", "order": order}


def list_gas_retest_orders(
    location: str | None = None,
    status: str | None = None,
) -> dict[str, Any]:
    """瓦斯监测待复测清单：含每项的已派/已排/已测状态与实测回执。"""
    orders = list(store.retest_orders())
    if location:
        orders = [o for o in orders if location.casefold() in str(o.get("监测位置", "")).casefold()]
    if status:
        orders = [o for o in orders if o.get("status") == status]
    summary = {name: sum(1 for o in store.retest_orders() if o.get("status") == name)
               for name in RETEST_STATUSES}
    summary["待办合计"] = summary[RETEST_STATUS_PENDING] + summary[RETEST_STATUS_SCHEDULED]
    return {"count": len(orders), "orders": orders, "summary": summary}


def schedule_gas_retest(order_ids: list[int], plan_id: int) -> dict[str, Any]:
    """把复测派单交给巡检计划排定；同一次复测可挂多个派单项。"""
    if not order_ids:
        return {"ok": False, "message": "未选择复测派单", "linked": [], "skipped": [], "missing": []}
    plan = store.find("inspect_plan", plan_id)
    if plan is None:
        return {"ok": False, "message": f"巡检计划 {plan_id} 不存在", "linked": [], "skipped": [], "missing": []}
    if plan.get("status") == "已撤回":
        return {"ok": False, "message": "巡检计划已撤回，不能排定复测", "linked": [], "skipped": [], "missing": []}

    linked: list[int] = []
    skipped: list[dict[str, Any]] = []
    missing: list[int] = []
    for oid in dict.fromkeys(order_ids):  # 去重，保持顺序
        order = next((o for o in store.retest_orders() if int(o.get("id", 0)) == oid), None)
        if order is None:
            missing.append(oid)
            continue
        if order.get("status") == RETEST_STATUS_DONE:
            # 已完成复测保留当时依据，不允许改派
            skipped.append({"id": oid, "reason": "已复测完成，保留原监测依据与回执"})
            continue
        old_plan_id = order.get("plan_id")
        if order.get("status") == RETEST_STATUS_SCHEDULED and old_plan_id == plan_id:
            skipped.append({"id": oid, "reason": "已在本计划排定（幂等）"})
            continue
        if old_plan_id and old_plan_id != plan_id:
            # 交错排定改派：从旧计划摘除，再挂到新计划
            old_plan = store.find("inspect_plan", old_plan_id)
            if old_plan is not None:
                old_plan["retest_order_ids"] = [
                    x for x in old_plan.get("retest_order_ids", []) if x != oid
                ]
        order["status"] = RETEST_STATUS_SCHEDULED
        order["plan_id"] = plan_id
        plan.setdefault("retest_order_ids", [])
        if oid not in plan["retest_order_ids"]:
            plan["retest_order_ids"].append(oid)
        linked.append(oid)

    if linked:
        note = "复测派单 " + "、".join(str(i) for i in linked) + " 已排定"
        remark = str(plan.get("备注说明", ""))
        plan["备注说明"] = f"{remark}；{note}" if remark else note
    ok = not missing
    message = f"已排定 {len(linked)} 项复测"
    if skipped:
        message += f"，跳过 {len(skipped)} 项"
    if missing:
        message += f"，{len(missing)} 项派单不存在"
    return {"ok": ok, "message": message, "plan": plan, "linked": linked, "skipped": skipped, "missing": missing}


def _retest_conclusion(indicator: str, reading: float) -> str:
    """复测实测值对照原阈值给出单项结论。"""
    if indicator == INDICATOR_GAS:
        if reading >= GAS_EMERGENCY_THRESHOLD:
            return f"瓦斯复测 {reading}% 仍达紧急停产阈值 {GAS_EMERGENCY_THRESHOLD}%"
        if reading >= GAS_ALERT_THRESHOLD:
            return f"瓦斯复测 {reading}% 仍达预警阈值 {GAS_ALERT_THRESHOLD}%"
        return f"瓦斯复测 {reading}% 已低于预警阈值，合格"
    if reading >= CO_ALERT_THRESHOLD:
        return f"一氧化碳复测 {reading}ppm 仍达报警阈值 {CO_ALERT_THRESHOLD}ppm"
    return f"一氧化碳复测 {reading}ppm 已低于报警阈值，合格"


def submit_retest_receipt(
    plan_id: int,
    readings: dict[str, Any],
    *,
    conclusion: str | None = None,
    problem: str | None = None,
    operator: str | None = None,
) -> dict[str, Any]:
    """巡检记录回填一次复测回执，按回执中实际填写的指标逐项核销派单。"""
    plan = store.find("inspect_plan", plan_id)
    if plan is None:
        return {"ok": False, "message": f"巡检计划 {plan_id} 不存在"}
    if plan.get("status") == "已撤回":
        return {"ok": False, "message": "巡检计划已撤回，不能回填复测回执"}

    plan_order_ids = plan.get("retest_order_ids", [])
    plan_orders = [
        next((o for o in store.retest_orders() if int(o.get("id", 0)) == oid), None)
        for oid in plan_order_ids
    ]
    plan_orders = [o for o in plan_orders if o is not None]
    if not plan_orders:
        return {"ok": False, "message": "该巡检计划没有挂接复测派单，无可回填的复测"}

    pending_orders = [o for o in plan_orders if o.get("status") != RETEST_STATUS_DONE]
    pending_indicators = {o["indicator"] for o in pending_orders}
    if not pending_orders:
        return {"ok": False, "message": "本计划复测项均已核销，不能重复回填"}

    cleaned: dict[str, float] = {}
    for indicator, raw in (readings or {}).items():
        if indicator not in RETEST_INDICATORS:
            return {"ok": False, "message": f"未知复测指标「{indicator}」，回执无效"}
        if indicator not in pending_indicators:
            # 不属于本计划待核项（含后来才确认/派单的告警），禁止回填为已测
            return {"ok": False, "message": f"{indicator}不在本计划待核复测项内，不能回填为已测"}
        text = str(raw).replace("%", "").strip()
        try:
            cleaned[indicator] = float(text)
        except ValueError:
            return {"ok": False, "message": f"{indicator}实测值「{raw}」不是有效数值"}
    if not cleaned:
        return {"ok": False, "message": "未填写任何实测值，复测回执至少需要一项实测读数"}

    # 生成巡检记录（一次复测一条回执），结论可手工指定，缺省按阈值自动核定
    conclusions = [_retest_conclusion(ind, val) for ind, val in cleaned.items()]
    logs = store.rows("inspect_log")
    new_log_id = max((int(row.get("id", 0)) for row in logs), default=0) + 1
    still_over = any(
        (ind == INDICATOR_GAS and val >= GAS_ALERT_THRESHOLD)
        or (ind == INDICATOR_CO and val >= CO_ALERT_THRESHOLD)
        for ind, val in cleaned.items()
    )
    inspect_log = {
        "id": new_log_id,
        "检查点位": plan.get("巡检区域", ""),
        "检查项目": "、".join(cleaned.keys()) + " 复测",
        "检查结论": conclusion or ("；".join(conclusions)),
        "问题描述": problem or ("；".join(conclusions) if still_over else ""),
        "登记编号": f"LOGR-P{plan_id}-{new_log_id}",
        "inspect_plan_id": plan_id,
        "负责人": operator or plan.get("负责人", "安监员"),
        "生效版本": "v1",
        "备注说明": f"复测回执，对应派单 {sorted(o['id'] for o in pending_orders if o['indicator'] in cleaned)}",
        "status": "已确认",
        "pending": False,
        "abnormal": still_over,
        "retest_plan_id": plan_id,
        "retest_readings": {ind: str(val) for ind, val in cleaned.items()},
    }
    logs.append(inspect_log)

    # 逐项核销：回执里有实测值的指标核销，缺回执的指标继续保留待核
    completed: list[dict[str, Any]] = []
    for order in pending_orders:
        indicator = order["indicator"]
        if indicator not in cleaned:
            continue
        reading = cleaned[indicator]
        order["status"] = RETEST_STATUS_DONE
        order["inspect_log_id"] = new_log_id
        order["retest_reading"] = f"{reading}{order.get('unit', '')}"
        order["retest_conclusion"] = _retest_conclusion(indicator, reading)
        order["completed_at"] = datetime.now().isoformat(timespec="seconds")
        completed.append({
            "id": order["id"], "gas_id": order["gas_id"], "indicator": indicator,
            "监测位置": order["监测位置"], "retest_reading": order["retest_reading"],
        })

    remaining = [
        {"id": o["id"], "gas_id": o["gas_id"], "indicator": o["indicator"],
         "监测位置": o["监测位置"], "status": o["status"], "plan_id": o.get("plan_id")}
        for o in pending_orders
        if o.get("status") != RETEST_STATUS_DONE
    ]
    message = f"回执已登记巡检记录 {new_log_id}，核销 {len(completed)} 项"
    if remaining:
        message += f"，仍有 {len(remaining)} 项缺实测回执、继续保留待核"
    return {
        "ok": True,
        "message": message,
        "inspect_log": inspect_log,
        "completed": completed,
        "remaining": remaining,
        "plan_id": plan_id,
    }


def gas_retest_overview(location: str | None = None) -> dict[str, Any]:
    """待复测清单页用：可派警情 + 派单清单 + 状态汇总。"""
    orders_view = list_gas_retest_orders(location=location)
    dispatched = {(o["gas_id"], o["indicator"]) for o in store.retest_orders()}
    candidates = gas_retest_candidates()
    if location:
        candidates = [c for c in candidates
                      if location.casefold() in str(c["监测位置"]).casefold()]
    for candidate in candidates:
        candidate["dispatched"] = (candidate["gas_id"], candidate["indicator"]) in dispatched
    return {
        "candidates": candidates,
        "orders": orders_view["orders"],
        "summary": orders_view["summary"],
    }


# ===========================================================================
# Cross-module flow 4: 巡检记录 → 隐患整改
# ===========================================================================

def inspect_log_to_hazard(log_id: int) -> dict[str, Any]:
    """巡检记录中检查结论为不合格时，自动生成隐患整改记录。"""
    log = store.find("inspect_log", log_id)
    if log is None:
        return {"ok": False, "message": f"巡检记录 {log_id} 不存在"}
    if log.get("status") != "已确认":
        return {"ok": False, "message": "巡检记录未确认"}

    conclusion = str(log.get("检查结论", ""))
    if "合格" in conclusion and "不合格" not in conclusion:
        return {"ok": False, "message": "巡检结论合格，无需生成隐患"}

    # 自动创建隐患整改
    hazards = store.rows("hazard_rectify")
    new_id = max((int(row.get("id", 0)) for row in hazards), default=0) + 1
    hazard = {
        "id": new_id,
        "隐患描述": f"{log.get('检查点位', '')}：{log.get('问题描述', '检查不合格')}",
        "风险等级": "高风险" if log.get("abnormal") else "中风险",
        "整改措施": "立即停止作业，进行隐患排查与整改",
        "整改期限": (date.today() + timedelta(days=7)).isoformat(),
        "登记编号": f"HAZA-L{log_id}",
        "负责人": log.get("负责人", "安监员"),
        "生效版本": "v1",
        "备注说明": f"由巡检记录 {log_id} 自动生成",
        "status": "草稿",
        "pending": True,
        "abnormal": log.get("abnormal", False),
        "source_inspect_log_id": log_id,
    }
    hazards.append(hazard)
    return {"ok": True, "message": f"已自动生成隐患整改 {new_id}", "hazard": hazard}


# ===========================================================================
# Cross-module flow 5: 隐患整改 → 整改验收
# ===========================================================================

def verify_hazard_rectify(hazard_id: int) -> dict[str, Any]:
    """整改验收关联隐患整改，每个隐患只能验收一次。"""
    hazard = store.find("hazard_rectify", hazard_id)
    if hazard is None:
        return {"ok": False, "message": f"隐患单 {hazard_id} 不存在"}
    if hazard.get("status") != "已确认":
        return {"ok": False, "message": "隐患尚未整改完成，不可验收"}

    # 检查是否已有验收记录
    for row in store.rows("rectify_verify"):
        if str(row.get("登记编号", "")) == f"RECT-H{hazard_id}":
            return {"ok": False, "message": f"隐患单 {hazard_id} 已有验收记录", "existing": row}

    return {"ok": True, "message": "", "hazard": hazard}


# ===========================================================================
# Cross-module flow 6: 应急预案 → 演练记录 → 安全培训
# ===========================================================================

def flow_plan_to_drill(plan_id: int) -> dict[str, Any]:
    """演练记录关联应急预案，仅已确认预案可执行演练。"""
    plan = store.find("emergency_plan", plan_id)
    if plan is None:
        return {"ok": False, "message": f"应急预案 {plan_id} 不存在"}
    if plan.get("status") != "已确认":
        return {"ok": False, "message": "应急预案尚未确认"}
    return {"ok": True, "message": "", "plan": plan}


def drill_to_training(drill_id: int) -> dict[str, Any]:
    """演练评估得分低于60分或参演人数不足时，建议安排安全培训。"""
    drill = store.find("drill_record", drill_id)
    if drill is None:
        return {"ok": False, "message": f"演练记录 {drill_id} 不存在"}
    if drill.get("status") != "已确认":
        return {"ok": False, "message": "演练记录未确认"}

    try:
        score = float(str(drill.get("评估得分", "0")))
    except ValueError:
        score = 0

    try:
        participants = int(str(drill.get("参演人数", "0")))
    except ValueError:
        participants = 0

    needs_training = score < 60 or participants < 10
    reason = ""
    if score < 60:
        reason += f"演练得分 {score} 低于60分；"
    if participants < 10:
        reason += f"参演人数 {participants} 不足10人；"

    return {
        "ok": True,
        "needs_training": needs_training,
        "reason": reason.strip("；"),
        "drill": drill,
    }


# ===========================================================================
# Cross-module flow 7: 设备检测 → 物资供应
# ===========================================================================

def equip_inspect_to_supply(inspect_id: int) -> dict[str, Any]:
    """设备检测不合格时自动生成物资供应申请。"""
    insp = store.find("equip_inspect", inspect_id)
    if insp is None:
        return {"ok": False, "message": f"检测记录 {inspect_id} 不存在"}
    if insp.get("status") != "已确认":
        return {"ok": False, "message": "检测记录未确认"}

    result = str(insp.get("检测结果", ""))
    if "合格" in result and "不合格" not in result:
        return {"ok": False, "message": "设备检测合格，无需补充物资"}

    # 自动生成物资申请
    supplies = store.rows("supply_chain")
    new_id = max((int(row.get("id", 0)) for row in supplies), default=0) + 1
    supply = {
        "id": new_id,
        "物资名称": f"{insp.get('设备名称', '')} 备件及维修材料",
        "规格型号": f"检测问题: {result}",
        "申请数量": 1,
        "紧急程度": "紧急" if insp.get("abnormal") else "普通",
        "登记编号": f"SUPP-E{inspect_id}",
        "负责人": insp.get("负责人", "矿长"),
        "生效版本": "v1",
        "备注说明": f"由设备检测记录 {inspect_id} 自动生成",
        "status": "草稿",
        "pending": True,
        "abnormal": insp.get("abnormal", False),
        "source_equip_inspect_id": inspect_id,
    }
    supplies.append(supply)
    return {"ok": True, "message": f"已自动生成物资申请 {new_id}", "supply": supply}


# ===========================================================================
# Cross-module flow 8: 事故上报 → 隐患整改 → 闭坑审查
# ===========================================================================

def accident_to_hazard(accident_id: int) -> dict[str, Any]:
    """事故上报后自动创建相关隐患整改项。"""
    acc = store.find("accident_log", accident_id)
    if acc is None:
        return {"ok": False, "message": f"事故记录 {accident_id} 不存在"}
    if acc.get("status") != "已确认":
        return {"ok": False, "message": "事故记录未确认"}

    hazards = store.rows("hazard_rectify")
    new_id = max((int(row.get("id", 0)) for row in hazards), default=0) + 1
    hazard = {
        "id": new_id,
        "隐患描述": f"事故 {acc.get('事故类型', '')} 相关隐患排查 ({acc.get('初步原因', '')})",
        "风险等级": "高风险",
        "整改措施": f"针对事故原因 {acc.get('初步原因', '')} 进行全面排查整改",
        "整改期限": (date.today() + timedelta(days=3)).isoformat(),
        "登记编号": f"HAZA-A{accident_id}",
        "负责人": acc.get("负责人", "安监员"),
        "生效版本": "v1",
        "备注说明": f"由事故记录 {accident_id} 自动生成",
        "status": "已确认",
        "pending": False,
        "abnormal": True,
        "source_accident_id": accident_id,
    }
    hazards.append(hazard)
    return {"ok": True, "message": f"已自动生成隐患整改 {new_id}", "hazard": hazard}


def check_closure_prerequisites() -> dict[str, Any]:
    """闭坑审查前置条件检查。"""
    # 1) 所有隐患整改必须已完成
    open_hazards = [
        row for row in store.rows("hazard_rectify")
        if row.get("status") in ("草稿", "待确认")
    ]

    # 2) 检查是否有未处理事故
    open_accidents = [
        row for row in store.rows("accident_log")
        if row.get("status") not in ("已确认", "已撤回")
    ]

    # 3) 环评记录是否全部达标
    env_records = store.rows("env_impact")
    env_failures = [
        row for row in env_records
        if str(row.get("达标状况", "")) != "达标"
    ]

    can_close = len(open_hazards) == 0 and len(open_accidents) == 0 and len(env_failures) == 0

    blockers: list[str] = []
    if open_hazards:
        blockers.append(f"有 {len(open_hazards)} 条隐患未整改完成")
    if open_accidents:
        blockers.append(f"有 {len(open_accidents)} 条事故未结案")
    if env_failures:
        blockers.append(f"有 {len(env_failures)} 条环评不达标")

    return {
        "can_close": can_close,
        "blockers": blockers,
        "open_hazards": len(open_hazards),
        "open_accidents": len(open_accidents),
        "env_failures": len(env_failures),
    }


# ===========================================================================
# Cross-module flow 9: 环境影响 → 闭坑审查
# ===========================================================================

def env_for_closure(mine_id: int) -> dict[str, Any]:
    """获取指定矿山的环评汇总数据，供闭坑审查使用。"""
    env_rows = store.rows("env_impact")
    mine_env = [
        row for row in env_rows
        if row.get("mine_id") == mine_id
    ]
    compliant = [row for row in mine_env if str(row.get("达标状况", "")) == "达标"]
    non_compliant = [row for row in mine_env if str(row.get("达标状况", "")) != "达标"]

    return {
        "ok": True,
        "mine_id": mine_id,
        "total": len(mine_env),
        "compliant": len(compliant),
        "non_compliant": len(non_compliant),
        "can_proceed": len(non_compliant) == 0,
        "records": mine_env,
    }


# ===========================================================================
# Cross-module flow 10: 班前会管理 → 巡检计划
# ===========================================================================

def foreman_to_inspect(foreman_id: int) -> dict[str, Any]:
    """根据班前会出勤情况分配巡检人员。"""
    foreman = store.find("foreman_shift", foreman_id)
    if foreman is None:
        return {"ok": False, "message": f"班前记录 {foreman_id} 不存在"}
    if foreman.get("status") != "已确认":
        return {"ok": False, "message": "班前记录未确认"}

    try:
        shift_enrollment = int(str(foreman.get("出勤人数", "0")))
    except ValueError:
        shift_enrollment = 0

    work_area = str(foreman.get("作业面", ""))

    if shift_enrollment < 3:
        return {"ok": False, "message": f"出勤人数 {shift_enrollment} 不足，无法分配巡检任务", "available": shift_enrollment}

    # 按出勤人数创建巡检计划
    inspect_teams = max(1, shift_enrollment // 3)
    plans = store.rows("inspect_plan")
    created: list[dict[str, Any]] = []
    for i in range(inspect_teams):
        new_id = max((int(row.get("id", 0)) for row in plans), default=0) + 1
        plan = {
            "id": new_id,
            "巡检区域": f"{work_area} 第{i+1}组区域",
            "巡检项目": "安全设施、通风状态、瓦斯浓度",
            "计划日期": date.today().isoformat(),
            "检查班组": f"班次{i+1}组",
            "登记编号": f"INSP-F{foreman_id}-{i+1}",
            "负责人": foreman.get("负责人", "安监员"),
            "生效版本": "v1",
            "备注说明": f"由班前会记录 {foreman_id} 出勤 {shift_enrollment} 人自动分配",
            "status": "已确认",
            "pending": False,
            "abnormal": False,
            "source_foreman_id": foreman_id,
        }
        plans.append(plan)
        created.append(plan)

    return {
        "ok": True,
        "message": f"已创建 {len(created)} 个巡检计划",
        "plans": created,
        "available": shift_enrollment,
    }


# ===========================================================================
# Business validation rules (independent validators)
# ===========================================================================

def validate_gas_threshold(values: dict[str, Any]) -> tuple[bool, str]:
    """校验瓦斯浓度阈值。"""
    gas_str = str(values.get("瓦斯浓度", "0")).replace("%", "")
    try:
        gas_val = float(gas_str)
    except ValueError:
        return False, "瓦斯浓度必须是数值"

    if gas_val >= GAS_EMERGENCY_THRESHOLD:
        return True, f"警报：瓦斯浓度 {gas_val}% 已达紧急停产阈值 {GAS_EMERGENCY_THRESHOLD}%"
    elif gas_val >= GAS_ALERT_THRESHOLD:
        return True, f"预警：瓦斯浓度 {gas_val}% 已达预警阈值 {GAS_ALERT_THRESHOLD}%"
    return True, "正常"


def check_license_expiry() -> list[dict[str, Any]]:
    """检查证照即将过期（30天以内）。"""
    expiring: list[dict[str, Any]] = []
    today = date.today()
    for row in store.rows("license_mgr"):
        if row.get("status") != "已确认":
            continue
        expiry_str = str(row.get("有效期至", ""))
        try:
            expiry = date.fromisoformat(expiry_str)
            days_left = (expiry - today).days
            if days_left <= LICENSE_EXPIRY_WARNING_DAYS:
                expiring.append({**row, "days_left": days_left})
        except ValueError:
            pass
    return expiring


def check_rectify_overdue() -> list[dict[str, Any]]:
    """检查逾期的隐患整改项。"""
    overdue: list[dict[str, Any]] = []
    today = date.today()
    for row in store.rows("hazard_rectify"):
        if row.get("status") in ("已撤回", "已确认"):
            continue
        deadline_str = str(row.get("整改期限", ""))
        try:
            deadline = date.fromisoformat(deadline_str)
            days_overdue = (today - deadline).days
            if days_overdue > RECTIFY_OVERDUE_DAYS:
                overdue.append({**row, "days_overdue": days_overdue})
        except ValueError:
            pass
    return overdue


def get_rectify_overview() -> dict[str, Any]:
    """隐患整改概览。"""
    rows = store.rows("hazard_rectify")
    drafted = sum(1 for r in rows if r.get("status") == "草稿")
    confirmed = sum(1 for r in rows if r.get("status") == "待确认")
    done = sum(1 for r in rows if r.get("status") == "已确认")
    overdue = check_rectify_overdue()
    return {
        "total": len(rows),
        "drafted": drafted,
        "in_progress": confirmed,
        "completed": done,
        "overdue": len(overdue),
    }


# ===========================================================================
# Dashboard / cross-module summary
# ===========================================================================

def cross_module_dashboard() -> dict[str, Any]:
    """跨模块综合看板。"""
    gas_alerts = check_gas_thresholds()
    expiring_licenses = check_license_expiry()
    overdue_rectify = check_rectify_overdue()
    closure_status = check_closure_prerequisites()

    return {
        "gas_alerts": len(gas_alerts),
        "gas_alert_details": [
            {"id": a["id"], "location": a.get("监测位置"), "level": a["alert_level"],
             "gas": a.get("gas_value"), "co": a.get("co_value")}
            for a in gas_alerts
        ],
        "expiring_licenses": len(expiring_licenses),
        "expiring_license_details": [
            {"id": l["id"], "type": l.get("证照类型"), "days_left": l.get("days_left")}
            for l in expiring_licenses
        ],
        "overdue_rectifications": len(overdue_rectify),
        "overdue_details": [
            {"id": r["id"], "desc": r.get("隐患描述"), "days_overdue": r.get("days_overdue")}
            for r in overdue_rectify
        ],
        "closure_ready": closure_status["can_close"],
        "closure_blockers": closure_status["blockers"],
    }


# ===========================================================================
# Persona / role access control
# ===========================================================================

PERSONA_MODULES = {
    "安监员": [
        "mine_register", "gas_monitor", "inspect_plan", "inspect_log",
        "hazard_rectify", "rectify_verify", "training_safe", "env_impact",
    ],
    "矿长": [
        "license_mgr", "emergency_plan", "drill_record", "foreman_shift",
        "accident_log", "supply_chain",
    ],
    "技术专家组": [
        "shaft_plan", "ventilation", "equip_inspect", "closure_audit",
    ],
}

PERSONA_DESC = {
    "安监员": "负责矿山登记、瓦斯监测、巡检计划与记录、隐患排查整改、安全培训和环境影响评估",
    "矿长": "负责证照管理、应急预案、演练记录、班前会管理、事故上报和物资供应审批",
    "技术专家组": "负责井巷设计审核、通风系统核定、设备检测和闭坑审查",
}


def persona_modules(persona: str) -> list[str]:
    """获取指定岗位可访问的模块列表。"""
    return PERSONA_MODULES.get(persona, [])


def check_persona_access(persona: str, module: str) -> bool:
    """检查指定岗位是否有准入规则访问某模块。"""
    return module in PERSONA_MODULES.get(persona, [])