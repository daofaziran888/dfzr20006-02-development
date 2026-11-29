"""瓦斯/一氧化碳复测派单流程测试。

覆盖业务规则：
1. 同点瓦斯与一氧化碳分别按各自阈值核定（08:15 CO=24ppm、08:18 瓦斯=1.5%）；
2. 未确认记录不产生可排定复测，正常读数不能派单、也不能清走另一项警情；
3. 派单幂等，两班同时提交只能各办有效警情；
4. 派单交巡检计划排定，支持交错排定/改派；
5. 一次复测回执按实测项核销，缺哪项实测回执就保留哪项待核；
6. 已复测保留当时监测依据，后来确认的告警不能回填为已测；
7. 结果回写到瓦斯监测待复测清单。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "backend"))

import app.seed as seed_module
from app import business_rules as br
from app.store import store

# 同一回风巷的两份已确认记录（见 seed.py）
CO_RECORD_ID = 6      # 08:15 一氧化碳刚达 24ppm，瓦斯 0.42% 正常
GAS_RECORD_ID = 7     # 08:18 瓦斯达 1.5%，一氧化碳 9 正常
LOCATION = "西山-9#回风巷"


def _reset_flow():
    """重置复测流程相关状态，保证用例相互独立。"""
    store.reset_retest_orders()
    # 恢复 gas_monitor 种子行，清掉测试中新增的监测记录
    store.rows("gas_monitor")[:] = [
        dict(row) for row in seed_module.SEED_ROWS["gas_monitor"]
    ]
    # 清掉巡检计划上的复测挂接与追加备注
    for plan in store.rows("inspect_plan"):
        plan.pop("retest_order_ids", None)
    # 清掉测试生成的复测巡检记录
    store.rows("inspect_log")[:] = [
        row for row in store.rows("inspect_log")
        if "retest_plan_id" not in row
    ]


def _make_plan(prefix: str) -> int:
    """新建一条巡检计划承载复测排定，避免污染种子计划。"""
    plans = store.rows("inspect_plan")
    new_id = max((int(r.get("id", 0)) for r in plans), default=0) + 1
    plans.append({
        "id": new_id,
        "巡检区域": f"{LOCATION} {prefix}复测",
        "巡检项目": "瓦斯浓度、一氧化碳浓度复测",
        "计划日期": "2026-11-29",
        "检查班组": "安监班组A",
        "登记编号": f"INSP-RETEST-{prefix}",
        "负责人": "李安监",
        "生效版本": "v1",
        "备注说明": "复测派单排定",
        "status": "已确认",
        "pending": False,
        "abnormal": False,
    })
    return new_id


# ===========================================================================
# 逐指标阈值核定
# ===========================================================================

class TestEvaluateIndicators:
    """分别用现有阈值判断两项读数。"""

    def setup_method(self):
        _reset_flow()

    def test_co_record_hits_only_co(self):
        """08:15 记录只有一氧化碳刚达阈值，瓦斯正常不命中。"""
        row = store.find("gas_monitor", CO_RECORD_ID)
        hit = br.evaluate_gas_indicators(row)
        assert list(hit.keys()) == [br.INDICATOR_CO]
        assert hit[br.INDICATOR_CO]["reading"] == 24
        assert hit[br.INDICATOR_CO]["alert_level"] == "co_alert"

    def test_gas_record_hits_only_gas_emergency(self):
        """08:18 记录瓦斯 1.5% 命中紧急停产阈值，CO 正常不命中。"""
        row = store.find("gas_monitor", GAS_RECORD_ID)
        hit = br.evaluate_gas_indicators(row)
        assert list(hit.keys()) == [br.INDICATOR_GAS]
        assert hit[br.INDICATOR_GAS]["reading"] == 1.5
        assert hit[br.INDICATOR_GAS]["alert_level"] == "emergency"

    def test_boundary_values_are_inclusive(self):
        """阈值采用 >=：24ppm 与 1.0% 都算命中。"""
        co = {"status": "已确认", "瓦斯浓度": "0.5%", "一氧化碳": "24"}
        gas = {"status": "已确认", "瓦斯浓度": "1.0%", "一氧化碳": "0"}
        assert br.INDICATOR_CO in br.evaluate_gas_indicators(co)
        assert br.INDICATOR_GAS in br.evaluate_gas_indicators(gas)

    def test_normal_reading_hits_nothing_and_does_not_clear_other(self):
        """正常读数不产生警情；两项独立，互不清除。"""
        normal = {"status": "已确认", "瓦斯浓度": "0.3%", "一氧化碳": "5"}
        assert br.evaluate_gas_indicators(normal) == {}
        both = {"status": "已确认", "瓦斯浓度": "1.6%", "一氧化碳": "30"}
        hit = br.evaluate_gas_indicators(both)
        assert set(hit.keys()) == {br.INDICATOR_GAS, br.INDICATOR_CO}

    def test_candidates_only_include_confirmed_records(self):
        """候选警情只含已确认记录。"""
        candidates = br.gas_retest_candidates()
        gas_ids = {c["gas_id"] for c in candidates}
        assert {CO_RECORD_ID, GAS_RECORD_ID} <= gas_ids
        # 种子里 id=4 是草稿，绝不能出现
        draft = store.find("gas_monitor", 4)
        assert draft["status"] != "已确认"
        assert 4 not in gas_ids


# ===========================================================================
# 复测派单
# ===========================================================================

class TestDispatch:
    """派单资格与幂等。"""

    def setup_method(self):
        _reset_flow()

    def test_dispatch_co_and_gas_independently(self):
        """两份记录各自派出一个指标的复测单。"""
        co = br.dispatch_gas_retest(CO_RECORD_ID, br.INDICATOR_CO)
        gas = br.dispatch_gas_retest(GAS_RECORD_ID, br.INDICATOR_GAS)
        assert co["ok"] and gas["ok"]
        assert co["order"]["indicator"] == "一氧化碳"
        assert gas["order"]["indicator"] == "瓦斯"
        assert co["order"]["status"] == br.RETEST_STATUS_PENDING
        # 派单固化各自监测时刻与读数依据
        assert co["order"]["监测时刻"] == "2026-11-29T08:15:00"
        assert gas["order"]["监测时刻"] == "2026-11-29T08:18:00"
        assert gas["order"]["basis_reading"] == "1.5%"

    def test_unconfirmed_record_cannot_dispatch(self):
        """未确认记录不产生可排定的复测。"""
        result = br.dispatch_gas_retest(4, br.INDICATOR_GAS)
        assert result["ok"] is False
        assert "未确认" in result["message"]

    def test_normal_indicator_cannot_dispatch(self):
        """正常读数不能派复测（CO 记录的瓦斯正常；瓦斯记录的 CO 正常）。"""
        r1 = br.dispatch_gas_retest(CO_RECORD_ID, br.INDICATOR_GAS)
        r2 = br.dispatch_gas_retest(GAS_RECORD_ID, br.INDICATOR_CO)
        assert r1["ok"] is False and r2["ok"] is False
        assert "未达阈值" in r1["message"]
        assert store.retest_orders() == []

    def test_dispatch_is_idempotent(self):
        """同一预警项重复派单沿用原单，两班同时提交各办各的有效警情。"""
        first = br.dispatch_gas_retest(CO_RECORD_ID, br.INDICATOR_CO)
        again = br.dispatch_gas_retest(CO_RECORD_ID, br.INDICATOR_CO)
        assert first["order"]["id"] == again["order"]["id"]
        assert len(store.retest_orders()) == 1
        # 另一指标是另一张单
        gas = br.dispatch_gas_retest(GAS_RECORD_ID, br.INDICATOR_GAS)
        assert gas["order"]["id"] != first["order"]["id"]
        assert len(store.retest_orders()) == 2

    def test_unknown_indicator_rejected(self):
        result = br.dispatch_gas_retest(CO_RECORD_ID, "氧气")
        assert result["ok"] is False

    def test_missing_record_rejected(self):
        assert br.dispatch_gas_retest(999, br.INDICATOR_GAS)["ok"] is False


# ===========================================================================
# 排定：两班交错提交
# ===========================================================================

class TestSchedule:
    """复测派单交巡检计划排定。"""

    def setup_method(self):
        _reset_flow()

    def test_two_shifts_schedule_separate_plans(self):
        """第一班排 CO、第二班排瓦斯，交错提交互不影响。"""
        co_order = br.dispatch_gas_retest(CO_RECORD_ID, br.INDICATOR_CO)["order"]
        gas_order = br.dispatch_gas_retest(GAS_RECORD_ID, br.INDICATOR_GAS)["order"]
        plan_a = _make_plan("一班CO")
        plan_b = _make_plan("二班瓦斯")

        s1 = br.schedule_gas_retest([co_order["id"]], plan_a)
        s2 = br.schedule_gas_retest([gas_order["id"]], plan_b)
        assert s1["linked"] == [co_order["id"]]
        assert s2["linked"] == [gas_order["id"]]
        assert store.find("inspect_plan", plan_a)["retest_order_ids"] == [co_order["id"]]
        assert store.find("inspect_plan", plan_b)["retest_order_ids"] == [gas_order["id"]]
        assert co_order["status"] == br.RETEST_STATUS_SCHEDULED
        assert gas_order["status"] == br.RETEST_STATUS_SCHEDULED

    def test_combined_retest_carries_both_orders(self):
        """进入同一次复测：一个计划可挂两张派单。"""
        co_order = br.dispatch_gas_retest(CO_RECORD_ID, br.INDICATOR_CO)["order"]
        gas_order = br.dispatch_gas_retest(GAS_RECORD_ID, br.INDICATOR_GAS)["order"]
        plan = _make_plan("合并")
        result = br.schedule_gas_retest([co_order["id"], gas_order["id"]], plan)
        assert result["ok"] is True
        assert store.find("inspect_plan", plan)["retest_order_ids"] == [co_order["id"], gas_order["id"]]

    def test_schedule_idempotent_and_reschedule(self):
        """重复排定幂等；交错改派会从旧计划摘除。"""
        co_order = br.dispatch_gas_retest(CO_RECORD_ID, br.INDICATOR_CO)["order"]
        plan_a = _make_plan("原计划")
        plan_b = _make_plan("改派计划")
        br.schedule_gas_retest([co_order["id"]], plan_a)
        again = br.schedule_gas_retest([co_order["id"]], plan_a)
        assert again["linked"] == [] and again["skipped"]
        # 改派
        moved = br.schedule_gas_retest([co_order["id"]], plan_b)
        assert moved["linked"] == [co_order["id"]]
        assert store.find("inspect_plan", plan_a).get("retest_order_ids", []) == []
        assert store.find("inspect_plan", plan_b)["retest_order_ids"] == [co_order["id"]]
        assert co_order["plan_id"] == plan_b

    def test_schedule_unknown_order_or_plan(self):
        plan = _make_plan("空")
        result = br.schedule_gas_retest([999], plan)
        assert result["ok"] is False and result["missing"] == [999]
        assert br.schedule_gas_retest([1], 999)["ok"] is False

    def test_empty_selection_rejected(self):
        plan = _make_plan("空2")
        assert br.schedule_gas_retest([], plan)["ok"] is False


# ===========================================================================
# 回执核销
# ===========================================================================

class TestReceipt:
    """巡检记录回填实测值，逐项核销、缺项保留。"""

    def setup_method(self):
        _reset_flow()

    def test_partial_receipt_only_closes_measured_indicator(self):
        """同一次复测只测 CO：CO 核销，瓦斯缺回执继续保留待核。"""
        co_order = br.dispatch_gas_retest(CO_RECORD_ID, br.INDICATOR_CO)["order"]
        gas_order = br.dispatch_gas_retest(GAS_RECORD_ID, br.INDICATOR_GAS)["order"]
        plan = _make_plan("合并复测")
        br.schedule_gas_retest([co_order["id"], gas_order["id"]], plan)

        result = br.submit_retest_receipt(plan, {"一氧化碳": "12"})
        assert result["ok"] is True
        assert [c["id"] for c in result["completed"]] == [co_order["id"]]
        assert [r["id"] for r in result["remaining"]] == [gas_order["id"]]
        assert co_order["status"] == br.RETEST_STATUS_DONE
        assert gas_order["status"] == br.RETEST_STATUS_SCHEDULED
        assert gas_order["retest_reading"] is None

    def test_receipt_creates_inspect_log_and_writes_back(self):
        """完成后生成巡检记录，实测值回写到待复测清单。"""
        co_order = br.dispatch_gas_retest(CO_RECORD_ID, br.INDICATOR_CO)["order"]
        plan = _make_plan("单CO")
        br.schedule_gas_retest([co_order["id"]], plan)
        result = br.submit_retest_receipt(plan, {"一氧化碳": "10"})
        log = result["inspect_log"]
        assert log["inspect_plan_id"] == plan
        assert log["retest_readings"] == {"一氧化碳": "10.0"}
        assert co_order["inspect_log_id"] == log["id"]
        # 待复测清单回写
        view = br.list_gas_retest_orders(location=LOCATION)
        done = next(o for o in view["orders"] if o["id"] == co_order["id"])
        assert done["status"] == "已复测" and done["retest_reading"] == "10.0ppm"
        assert view["summary"]["已复测"] == 1

    def test_missing_receipt_keeps_item_for_next_shift(self):
        """两班两计划场景：只回填 CO 回执，下一班仍需办理瓦斯。"""
        co_order = br.dispatch_gas_retest(CO_RECORD_ID, br.INDICATOR_CO)["order"]
        gas_order = br.dispatch_gas_retest(GAS_RECORD_ID, br.INDICATOR_GAS)["order"]
        plan_a = _make_plan("一班")
        plan_b = _make_plan("二班")
        br.schedule_gas_retest([co_order["id"]], plan_a)
        br.schedule_gas_retest([gas_order["id"]], plan_b)

        br.submit_retest_receipt(plan_a, {"一氧化碳": "11"})
        pending = br.list_gas_retest_orders(location=LOCATION)["orders"]
        co_view = next(o for o in pending if o["id"] == co_order["id"])
        gas_view = next(o for o in pending if o["id"] == gas_order["id"])
        assert co_view["status"] == "已复测" and co_view["plan_id"] == plan_a
        assert gas_view["status"] == "已排定" and gas_view["plan_id"] == plan_b
        # 下一班待办只剩瓦斯
        todo = br.list_gas_retest_orders(location=LOCATION, status="已排定")["orders"]
        assert [o["indicator"] for o in todo] == ["瓦斯"]
        # 下一班回填瓦斯后全部核销
        follow = br.submit_retest_receipt(plan_b, {"瓦斯": "0.4%"})
        assert follow["ok"] is True
        assert gas_view["status"] == "已复测"

    def test_full_receipt_closes_both_indicators(self):
        """同一次复测两项都有实测回执时全部核销。"""
        co_order = br.dispatch_gas_retest(CO_RECORD_ID, br.INDICATOR_CO)["order"]
        gas_order = br.dispatch_gas_retest(GAS_RECORD_ID, br.INDICATOR_GAS)["order"]
        plan = _make_plan("全项")
        br.schedule_gas_retest([co_order["id"], gas_order["id"]], plan)
        result = br.submit_retest_receipt(plan, {"一氧化碳": "9", "瓦斯": "0.3%"})
        assert len(result["completed"]) == 2 and result["remaining"] == []

    def test_unknown_indicator_and_empty_receipt_rejected(self):
        co_order = br.dispatch_gas_retest(CO_RECORD_ID, br.INDICATOR_CO)["order"]
        plan = _make_plan("校验")
        br.schedule_gas_retest([co_order["id"]], plan)
        assert br.submit_retest_receipt(plan, {"氧气": "20.9"})["ok"] is False
        assert br.submit_retest_receipt(plan, {})["ok"] is False
        assert br.submit_retest_receipt(plan, {"一氧化碳": "abc"})["ok"] is False

    def test_indicator_not_in_plan_cannot_be_backfilled(self):
        """后来确认/派单的告警未挂本计划，不能借本计划回执回填为已测。"""
        co_order = br.dispatch_gas_retest(CO_RECORD_ID, br.INDICATOR_CO)["order"]
        gas_order = br.dispatch_gas_retest(GAS_RECORD_ID, br.INDICATOR_GAS)["order"]
        plan = _make_plan("只挂CO")
        br.schedule_gas_retest([co_order["id"]], plan)
        # 瓦斯单不在本计划，回填瓦斯被拒绝
        refused = br.submit_retest_receipt(plan, {"瓦斯": "0.5%"})
        assert refused["ok"] is False
        assert "不能回填为已测" in refused["message"]
        assert gas_order["status"] == br.RETEST_STATUS_PENDING

    def test_completed_order_keeps_basis_and_rejects_reschedule(self):
        """已复测保留当时监测依据，且不能再被改派/重复回填。"""
        co_order = br.dispatch_gas_retest(CO_RECORD_ID, br.INDICATOR_CO)["order"]
        plan_a = _make_plan("完成")
        plan_b = _make_plan("另一个")
        br.schedule_gas_retest([co_order["id"]], plan_a)
        br.submit_retest_receipt(plan_a, {"一氧化碳": "8"})
        basis_time = co_order["监测时刻"]
        basis_reading = co_order["basis_reading"]
        # 完成后改派被跳过
        moved = br.schedule_gas_retest([co_order["id"]], plan_b)
        assert moved["linked"] == []
        assert co_order["plan_id"] == plan_a
        # 依据未被覆盖
        assert co_order["监测时刻"] == basis_time
        assert co_order["basis_reading"] == basis_reading
        # 重复回填被拒绝
        again = br.submit_retest_receipt(plan_a, {"一氧化碳": "7"})
        assert again["ok"] is False

    def test_later_confirmed_alert_not_backfilled_as_measured(self):
        """后来确认的新告警即使同点位，也不会被旧回执核销。"""
        gas_order = br.dispatch_gas_retest(GAS_RECORD_ID, br.INDICATOR_GAS)["order"]
        plan = _make_plan("旧复测")
        br.schedule_gas_retest([gas_order["id"]], plan)

        rows = store.rows("gas_monitor")
        new_id = max(r["id"] for r in rows) + 1
        rows.append({
            "id": new_id, "status": "已确认", "pending": False, "abnormal": True,
            "监测位置": LOCATION, "瓦斯浓度": "1.2%", "一氧化碳": "5",
            "监测时刻": "2026-11-29T12:00:00", "登记编号": "GAS-M1-07", "mine_id": 1,
            "负责人": "李安监", "生效版本": "v1.0", "备注说明": "后来确认",
        })
        later = br.dispatch_gas_retest(new_id, br.INDICATOR_GAS)["order"]
        # 旧计划回执只核销挂在计划上的旧单
        result = br.submit_retest_receipt(plan, {"瓦斯": "0.4%"})
        assert [c["gas_id"] for c in result["completed"]] == [GAS_RECORD_ID]
        assert later["status"] == br.RETEST_STATUS_PENDING
        assert later["监测时刻"] == "2026-11-29T12:00:00"

    def test_still_over_threshold_marked_abnormal(self):
        """复测仍超阈值时巡检记录标记异常并给出超阈结论。"""
        gas_order = br.dispatch_gas_retest(GAS_RECORD_ID, br.INDICATOR_GAS)["order"]
        plan = _make_plan("仍超限")
        br.schedule_gas_retest([gas_order["id"]], plan)
        result = br.submit_retest_receipt(plan, {"瓦斯": "1.7%"})
        assert result["inspect_log"]["abnormal"] is True
        assert "紧急停产" in gas_order["retest_conclusion"]
        # 复测合格则不异常
        _reset_flow()
        gas_order = br.dispatch_gas_retest(GAS_RECORD_ID, br.INDICATOR_GAS)["order"]
        plan = _make_plan("合格")
        br.schedule_gas_retest([gas_order["id"]], plan)
        result = br.submit_retest_receipt(plan, {"瓦斯": "0.4%"})
        assert result["inspect_log"]["abnormal"] is False


# ===========================================================================
# 待复测清单与概览
# ===========================================================================

class TestRetestListView:
    """结果回写到瓦斯监测待复测清单。"""

    def setup_method(self):
        _reset_flow()

    def test_overview_marks_dispatch_state(self):
        br.dispatch_gas_retest(CO_RECORD_ID, br.INDICATOR_CO)
        overview = br.gas_retest_overview(location=LOCATION)
        co_candidate = next(c for c in overview["candidates"]
                            if c["gas_id"] == CO_RECORD_ID and c["indicator"] == "一氧化碳")
        gas_candidate = next(c for c in overview["candidates"]
                             if c["gas_id"] == GAS_RECORD_ID and c["indicator"] == "瓦斯")
        assert co_candidate["dispatched"] is True
        assert gas_candidate["dispatched"] is False
        assert overview["summary"]["待复测"] == 1

    def test_filter_by_location_and_status(self):
        co_order = br.dispatch_gas_retest(CO_RECORD_ID, br.INDICATOR_CO)["order"]
        plan = _make_plan("过滤")
        br.schedule_gas_retest([co_order["id"]], plan)
        only_here = br.list_gas_retest_orders(location=LOCATION)
        assert all(LOCATION in o["监测位置"] for o in only_here["orders"])
        scheduled = br.list_gas_retest_orders(status=br.RETEST_STATUS_SCHEDULED)
        assert [o["id"] for o in scheduled["orders"]] == [co_order["id"]]
        assert scheduled["summary"]["待办合计"] == 1
