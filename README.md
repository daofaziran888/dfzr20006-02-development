# 矿山安全监察管理平台

安监员、矿长和技术专家组共同管理矿山登记、井下巡检与隐患整改，确保每一座矿山从开工到闭坑全程合规运行。

这是一个前后端分离的管理平台：前端 Vue 3 + Vite + TypeScript，后端 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 矿山登记 | `mine_register` | 矿山 | 矿山名称、开采矿种、设计产能 |
| 证照管理 | `license_mgr` | 许可证 | 证照类型、发证机关、有效期至 |
| 井巷设计 | `shaft_plan` | 巷道方案 | 巷道类型、断面尺寸、支护方式 |
| 通风系统 | `ventilation` | 通风方案 | 风量设计、风机型号、风路长度 |
| 瓦斯监测 | `gas_monitor` | 监测记录 | 监测位置、瓦斯浓度、一氧化碳 |
| 巡检计划 | `inspect_plan` | 巡检任务 | 巡检区域、巡检项目、计划日期 |
| 巡检记录 | `inspect_log` | 检查结果 | 检查点位、检查项目、检查结论 |
| 隐患整改 | `hazard_rectify` | 隐患单 | 隐患描述、风险等级、整改措施 |
| 整改验收 | `rectify_verify` | 验收记录 | 对应隐患、验收日期、验收结论 |
| 应急预案 | `emergency_plan` | 预案方案 | 预案类型、响应等级、指挥架构 |
| 演练记录 | `drill_record` | 演练活动 | 演练日期、参演人数、演练科目 |
| 设备检测 | `equip_inspect` | 检测记录 | 设备名称、检测标准、检测结果 |
| 班前会管理 | `foreman_shift` | 班前记录 | 当班班次、出勤人数、作业面 |
| 事故上报 | `accident_log` | 事故记录 | 事故类型、发生时间、伤亡人数 |
| 安全培训 | `training_safe` | 培训记录 | 培训主题、培训讲师、参训人次 |
| 环境影响 | `env_impact` | 环评记录 | 影响因子、监测频率、达标状况 |
| 闭坑审查 | `closure_audit` | 闭坑方案 | 闭坑范围、回填方案、复垦面积 |
| 物资供应 | `supply_chain` | 物资申请 | 物资名称、规格型号、申请数量 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 每个模块仍保留独立`backend/app/services/<模块>.py`；纯前端保留
  `frontend/src/domain/<模块>.ts`，负责各模块的业务逻辑。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 瓦斯复测派单流程

瓦斯监测能显示超阈值记录，复测派单在此基础上补齐「按同点瓦斯及一氧化碳读数核定复测警情」
的办理，跨瓦斯监测、巡检计划、巡检记录三个模块：

1. **逐指标核定**：同一点位的瓦斯（≥1.0% 预警、≥1.5% 紧急停产）与一氧化碳（≥24ppm 报警）
   分别按各自阈值判断，一条记录可命中 0~2 个警情；只有「已确认」记录且真正超阈值的指标可派单，
   未确认记录不产生可排定复测，正常读数既不能派单、也不会清走另一项警情。
2. **复测派单（幂等）**：按（监测记录, 指标）派单，派单固化当时的监测位置、监测时刻与读数依据；
   两班同时提交同一预警项只返回原单，各办各的有效警情。
3. **巡检计划排定**：派单交巡检计划排定，状态从「待复测」变「已排定」；同一次复测可挂多张派单，
   支持交错提交与改派，已复测完成的派单不允许再改派。
4. **回执核销**：巡检记录回填一次复测回执，按实测指标逐项核销——填了哪项实测值核销哪项，
   缺哪项实测回执就继续保留哪项待核；不在本计划待核项内的指标（含后来才确认/派单的告警）
   不能回填为已测。
5. **结果回写**：核销结果与实测值回写到瓦斯监测待复测清单；已复测派单保留当时监测依据，
   后来确认的告警不能回填为已经测过。

接口（前缀 `/api/cross/gas-retest`）：

| 方法 | 路径 | 作用 |
| --- | --- | --- |
| GET | `/overview` | 可派警情 + 派单清单 + 状态汇总（支持 `location` 过滤） |
| GET | `/orders` | 瓦斯监测待复测清单（支持 `location`、`status` 过滤） |
| POST | `/dispatch` | 按 `{gas_id, indicator}` 下达复测派单（幂等） |
| POST | `/schedule` | 按 `{order_ids, plan_id}` 交巡检计划排定 |
| POST | `/receipt` | 按 `{plan_id, readings}` 回填实测回执并逐项核销 |

前端在侧边栏「瓦斯复测派单」（路由 `/gas_retest`）办理；复测派单是流程单据，
存于 `Store.retest_orders()`，不计入 18 个业务模块。相关测试见
`backend/tests/test_gas_retest_dispatch.py`。
