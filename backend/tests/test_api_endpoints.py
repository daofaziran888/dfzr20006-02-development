"""跨模块API端点测试。"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "backend"))

from app.main import app

client = TestClient(app)


class TestHealthAndOverview:
    """基础端点。"""

    def test_health(self):
        resp = client.get("/api/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] is True
        assert data["modules"] == 18

    def test_overview(self):
        resp = client.get("/api/overview")
        assert resp.status_code == 200
        data = resp.json()
        assert "cards" in data
        assert "modules" in data


class TestModuleCRUD:
    """CRUD基本操作。"""

    def test_list_mine_register(self):
        resp = client.get("/api/mine_register")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 5

    def test_get_mine_entry(self):
        resp = client.get("/api/mine_register/1")
        assert resp.status_code == 200
        assert resp.json()["矿山名称"] == "西山煤业一号矿"

    def test_create_entry_missing_fields(self):
        resp = client.post("/api/mine_register", json={"values": {"矿山名称": "测试"}})
        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] is False

    def test_create_entry_success(self):
        resp = client.post("/api/mine_register", json={
            "values": {"矿山名称": "测试矿山", "开采矿种": "测试矿", "设计产能": "100吨"}
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] is True

    def test_run_action(self):
        resp = client.post("/api/mine_register/3/actions", json={"action": "核定矿山"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] is True
        assert data["entry"]["status"] == "已确认"


class TestCrossModuleEndpoints:
    """跨模块端点。"""

    def test_mine_to_license(self):
        resp = client.get("/api/cross/mine-to-license/1")
        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] is True

    def test_license_to_shaft_valid(self):
        resp = client.get("/api/cross/license-to-shaft/1")
        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] is True

    def test_license_to_shaft_invalid(self):
        resp = client.get("/api/cross/license-to-shaft/999")
        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] is False

    def test_gas_thresholds(self):
        resp = client.get("/api/cross/gas-thresholds")
        assert resp.status_code == 200
        data = resp.json()
        assert data["count"] >= 2

    def test_gas_trigger_inspect(self):
        resp = client.post("/api/cross/gas-trigger-inspect/2")
        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] is True

    def test_inspect_to_hazard(self):
        resp = client.post("/api/cross/inspect-to-hazard/2")
        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] is True

    def test_hazard_verify(self):
        resp = client.get("/api/cross/hazard-verify/1")
        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] is False  # 已有验收记录

    def test_equip_to_supply(self):
        resp = client.post("/api/cross/equip-to-supply/2")
        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] is True

    def test_accident_to_hazard(self):
        resp = client.post("/api/cross/accident-to-hazard/1")
        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] is True

    def test_closure_prerequisites(self):
        resp = client.get("/api/cross/closure-prerequisites")
        assert resp.status_code == 200
        data = resp.json()
        assert "can_close" in data

    def test_env_for_closure(self):
        resp = client.get("/api/cross/env-for-closure/1")
        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] is True

    def test_foreman_to_inspect(self):
        resp = client.post("/api/cross/foreman-to-inspect/1")
        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] is True

    def test_dashboard(self):
        resp = client.get("/api/cross/dashboard")
        assert resp.status_code == 200
        data = resp.json()
        assert "gas_alerts" in data

    def test_license_expiry(self):
        resp = client.get("/api/cross/license-expiry")
        assert resp.status_code == 200
        data = resp.json()
        assert "expiring" in data

    def test_rectify_overdue(self):
        resp = client.get("/api/cross/rectify-overdue")
        assert resp.status_code == 200
        data = resp.json()
        assert "overdue" in data

    def test_rectify_overview(self):
        resp = client.get("/api/cross/rectify-overview")
        assert resp.status_code == 200
        data = resp.json()
        assert "total" in data

    def test_persona_modules(self):
        resp = client.get("/api/cross/persona-modules?persona=安监员")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["modules"]) == 8

    def test_persona_check(self):
        resp = client.get("/api/cross/persona-check?persona=安监员&module=mine_register")
        assert resp.status_code == 200
        data = resp.json()
        assert data["access"] is True

    def test_all_snapshots(self):
        resp = client.get("/api/cross/all-snapshots")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 18


class TestExport:
    """导出功能测试。"""

    def test_export_csv(self):
        resp = client.get("/api/mine_register/export")
        assert resp.status_code == 200
        assert "text/csv" in resp.headers["content-type"]


class TestGasRetestDispatch:
    """复测派单：瓦斯监测 → 巡检计划 → 巡检记录回执 → 待复测清单。"""

    def _reset(self):
        from app.store import store
        store.reset_retest_orders()
        import app.seed as seed_module
        store.rows("gas_monitor")[:] = [
            dict(row) for row in seed_module.SEED_ROWS["gas_monitor"]
        ]
        for plan in store.rows("inspect_plan"):
            plan.pop("retest_order_ids", None)
        store.rows("inspect_log")[:] = [
            row for row in store.rows("inspect_log") if "retest_plan_id" not in row
        ]

    def test_retest_overview_lists_two_indicators(self):
        self._reset()
        resp = client.get("/api/cross/gas-retest/overview")
        assert resp.status_code == 200
        data = resp.json()
        pairs = {(c["gas_id"], c["indicator"]) for c in data["candidates"]}
        assert (6, "一氧化碳") in pairs
        assert (7, "瓦斯") in pairs

    def test_dispatch_rejects_unconfirmed_and_normal(self):
        self._reset()
        # 未确认记录不产生可排定复测
        resp = client.post("/api/cross/gas-retest/dispatch",
                           json={"gas_id": 4, "indicator": "瓦斯"})
        assert resp.json()["ok"] is False
        # 正常读数不能派单（记录6的瓦斯正常）
        resp = client.post("/api/cross/gas-retest/dispatch",
                           json={"gas_id": 6, "indicator": "瓦斯"})
        assert resp.json()["ok"] is False

    def test_two_shifts_interleaved_dispatch_schedule_receipt(self):
        self._reset()
        # 第一班派 CO，第二班派瓦斯
        d1 = client.post("/api/cross/gas-retest/dispatch",
                         json={"gas_id": 6, "indicator": "一氧化碳"}).json()
        d2 = client.post("/api/cross/gas-retest/dispatch",
                         json={"gas_id": 7, "indicator": "瓦斯"}).json()
        assert d1["ok"] and d2["ok"]
        # 幂等：重复派单返回同一单号
        again = client.post("/api/cross/gas-retest/dispatch",
                            json={"gas_id": 6, "indicator": "一氧化碳"}).json()
        assert again["order"]["id"] == d1["order"]["id"]

        # 交错排定到两个巡检计划
        s1 = client.post("/api/cross/gas-retest/schedule",
                         json={"order_ids": [d1["order"]["id"]], "plan_id": 1}).json()
        s2 = client.post("/api/cross/gas-retest/schedule",
                         json={"order_ids": [d2["order"]["id"]], "plan_id": 2}).json()
        assert s1["linked"] == [d1["order"]["id"]]
        assert s2["linked"] == [d2["order"]["id"]]

        # 回填一次只测 CO 的回执
        receipt = client.post("/api/cross/gas-retest/receipt",
                              json={"plan_id": 1, "readings": {"一氧化碳": "12"}}).json()
        assert receipt["ok"] is True
        assert [c["indicator"] for c in receipt["completed"]] == ["一氧化碳"]
        assert receipt["remaining"] == []

        # 待复测清单：CO 已复测，瓦斯仍已排定待核
        orders = client.get("/api/cross/gas-retest/orders").json()["orders"]
        co = next(o for o in orders if o["id"] == d1["order"]["id"])
        gas = next(o for o in orders if o["id"] == d2["order"]["id"])
        assert co["status"] == "已复测" and co["retest_reading"] == "12.0ppm"
        assert gas["status"] == "已排定" and gas["retest_reading"] is None
        # 已复测保留当时监测依据
        assert co["basis_reading"] == "24"
        assert co["监测时刻"] == "2026-11-29T08:15:00"

    def test_combined_retest_partial_receipt_keeps_missing_item(self):
        self._reset()
        d1 = client.post("/api/cross/gas-retest/dispatch",
                         json={"gas_id": 6, "indicator": "一氧化碳"}).json()
        d2 = client.post("/api/cross/gas-retest/dispatch",
                         json={"gas_id": 7, "indicator": "瓦斯"}).json()
        # 进入同一次复测
        client.post("/api/cross/gas-retest/schedule",
                    json={"order_ids": [d1["order"]["id"], d2["order"]["id"]], "plan_id": 3})
        receipt = client.post("/api/cross/gas-retest/receipt",
                              json={"plan_id": 3, "readings": {"一氧化碳": "10"}}).json()
        assert [c["id"] for c in receipt["completed"]] == [d1["order"]["id"]]
        assert [r["id"] for r in receipt["remaining"]] == [d2["order"]["id"]]
        # 缺哪项实测回执就继续保留哪项待核
        gas_order = client.get(
            "/api/cross/gas-retest/orders?status=已排定").json()["orders"]
        assert [o["id"] for o in gas_order] == [d2["order"]["id"]]

    def test_receipt_rejects_indicator_outside_plan(self):
        self._reset()
        d1 = client.post("/api/cross/gas-retest/dispatch",
                         json={"gas_id": 6, "indicator": "一氧化碳"}).json()
        client.post("/api/cross/gas-retest/schedule",
                    json={"order_ids": [d1["order"]["id"]], "plan_id": 1})
        # 瓦斯不在本计划待核项，不能回填为已测
        resp = client.post("/api/cross/gas-retest/receipt",
                           json={"plan_id": 1, "readings": {"瓦斯": "0.5%"}})
        assert resp.json()["ok"] is False