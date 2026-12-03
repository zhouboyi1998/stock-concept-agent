# A股量化分析 Agent 实现方案

> 本文档为项目设计方案（v2）。落地过程中如有调整，以代码为准。
> 当前进度：**M1 数据管道已完成** —— AkShare + BaoStock 多源降级、全市场 5583 只股票日线（2015 至今）已落库；仓库已重组为 **Monorepo**（`backend/` + `frontend/`），前端可视化方案定稿 React（详见第十节）。

## 一、总体架构

```mermaid
graph TB
    subgraph 数据源
        A1[AkShare 免费接口]
        A2[Tushare Pro 备用]
    end
    subgraph 数据层
        B[采集调度器 增量更新] --> C[本地数据仓库 Parquet + SQLite/DuckDB]
    end
    subgraph 分析层
        D[指标/因子计算] --> E[选股筛选器]
        E --> F[回测引擎 绩效评估]
    end
    subgraph Agent层
        G[LangGraph 状态机 规划-调工具-校验-汇总] --> H[工具注册表 9类工具]
    end
    subgraph 展示层
        I[React Web 界面]
        J[Markdown/图表报告]
    end
    A1 --> B
    A2 --> B
    C --> D
    C --> H
    D --> H
    F --> H
    G --> J
    G --> I
```

核心原则：**LLM 只负责规划、调用工具和解释结果，所有数值计算由确定性代码完成**，从根本上避免幻觉数据。

## 二、技术选型

| 模块 | 选型 | 理由 |
|---|---|---|
| 数据源 | **AkShare**（主）+ Tushare Pro（备） | AkShare 免费、覆盖 A 股全字段（行情/概念板块/资金流/财务）；Tushare 数据质量高做兜底 |
| 存储 | 起步 **Parquet + SQLite**；进阶 PostgreSQL + DuckDB | 日线数据用 Parquet 列存 + DuckDB 查询，速度极快，零运维 |
| 计算 | pandas / numpy / **mytt 或 pandas-ta** | mytt 轻量、无编译依赖，适合 A 股指标 |
| 回测 | 起步自研向量化回测；进阶 vectorbt | 需专门处理 T+1、涨跌停、停牌等 A 股规则 |
| Agent | **LangGraph** + OpenAI 兼容 LLM（DeepSeek / Qwen 等） | 状态机可控、易调试，国内模型接口便宜且兼容 |
| 前端 | **React 18 + TypeScript + Vite + Ant Design + ECharts** | 数据密集型后台标配；ECharts 单库覆盖 K线/曲线/热力/树图，支撑 V0~V3 全部图表（详见第十节） |
| 服务 | FastAPI + APScheduler | 薄 API 层复用 Python 业务代码；APScheduler 夜间调度拉数据 |
| 工程 | pydantic / tenacity / loguru / pytest | 重试限频、结构化日志 |

## 三、目录结构

```
stock-concept-agent/         # Monorepo 单仓库双目录
├── PLAN.md                  # 本方案文档
├── backend/                 # Python 后端（数据/分析/Agent/API）
│   ├── main.py              # CLI 入口（update / status / inspect / snapshot / api）
│   ├── requirements.txt
│   ├── src/
│   │   ├── config.py
│   │   ├── datasource/      # 数据源适配：多源降级+重试+限频+字段清洗
│   │   ├── storage/         # 落库、增量合并、交易日历
│   │   ├── pipeline/        # 更新管道与数据查看
│   │   ├── analytics/       # M2：indicators.py / screeners.py / backtest.py / metrics.py
│   │   ├── agent/           # M3：tools.py（工具注册）/ prompts/ / graph.py（LangGraph）
│   │   ├── api/             # FastAPI：app.py / schemas.py
│   │   │   └── routers/     # market / stocks / health / screener / backtest / chat（后三者 V1/V2 预留）
│   │   └── scheduler/       # 定时任务（收盘后增量更新）
│   ├── data/                # 本地数据仓库（parquet），gitignore
│   ├── logs/
│   └── scripts/
├── frontend/                # React 前端（V0 起逐步搭建，见第十节）
└── tests/
```

## 四、数据层设计（最关键，先做）

**数据范围**（按优先级）：

1. 股票列表与基础信息（代码、名称、行业、上市日期、ST 标记）
2. 日线行情（开高低收、成交量额、换手率、**存不复权价 + 复权因子**）
3. 实时快照（盘中查询用）
4. 概念/行业板块及成分股
5. 资金流向（北向、主力净流入）
6. 财务指标（PE/PB/ROE/营收利润增速）
7. 交易日历（`tool_trade_date_hist_sina`）

**关键工程处理**：

- **增量更新**：每张表记录 `last_update_date`，只拉缺失区间；收盘后 18:00 由调度器统一跑
- **复权**：库中存原始价 + 复权因子，分析时动态前复权，避免用未来数据
- **限频与容错**：所有接口走统一 `fetch_with_retry`（tenacity 重试 + 随机退避），批量任务串行 + sleep
- **数据体检**：缺失值、停牌日、退市股处理；拉取后校验行数与日期连续性

## 五、分析层设计

- **技术指标**：MA/EMA、MACD、RSI、KDJ、BOLL、ATR、量比、换手率、动量、波动率
- **因子**：估值（PE/PB 分位）、成长（营收/利润增速）、动量（20/60 日收益）、波动率、流动性
- **选股筛选器**：设计一个条件 DSL，例如

  ```json
  {"conditions": [{"field": "close", "op": ">", "ref": "ma20"},
                  {"field": "rsi14", "op": "<", "value": 70}],
   "universe": "concept:半导体", "top_n": 10}
  ```

- **回测引擎**（自研轻量版即可起步）：必须建模 **T+1 卖出限制、涨跌停不可成交、停牌、手续费（万2.5+印花税0.05%）+ 滑点**
- **绩效指标**：年化收益、最大回撤、夏普、胜率、盈亏比、换手率

## 六、Agent 设计

**模式**：Plan-and-Execute + ReAct 混合。LangGraph 状态流：

```
理解意图 → 规划步骤 → 循环(调工具→观察) → 数值校验 → 生成报告
```

**工具清单**（每个都是结构化 JSON 返回，LLM 只消费摘要）：

| 工具 | 功能 |
|---|---|
| `search_stock` | 按代码/名称/概念搜股票 |
| `get_quote` | 区间行情（自动复权） |
| `calc_indicators` | 计算指定指标并返回序列/最新值 |
| `screen_stocks` | 执行筛选条件 DSL，返回候选股 |
| `get_board_members` | 概念板块成分股 |
| `get_fund_flow` | 资金流向 |
| `get_financials` | 财务指标 |
| `run_backtest` | 运行策略回测返回绩效 |
| `make_chart` / `generate_report` | 出图、出 Markdown 报告 |

**防幻觉三道防线**：

1. 系统提示词强制：*任何数字必须来自工具返回，禁止自行推算或编造*
2. 工具返回附带 `data_quality` 字段（如 "截至 2026-12-02 收盘"），报告末尾自动附数据来源与时间
3. 关键数值（如收益率）在代码层再算一遍与工具结果比对

**典型交互示例**：

> 用户："帮我找今天半导体板块里 MACD 金叉且放量的股票，分析下最强的 3 只"
> Agent 规划 → `get_board_members(半导体)` → `calc_indicators(MACD, 量比)` → `screen_stocks` → 对 Top3 拉行情+资金流+财务 → 生成对比报告+图表

## 七、实施路线（建议 4 个里程碑）

| 里程碑 | 内容 | 验收标准 | 状态 |
|---|---|---|---|
| **M1 数据管道**（约 3-5 天） | akshare 封装、全市场股票列表+日线+板块落库、增量更新、交易日历 | `python main.py update` 可全量拉取并增量更新，数据校验通过 | **已完成**（多源降级：AkShare 新浪/BaoStock/东财） |
| **M2 分析工具**（3-5 天） | 指标计算、筛选 DSL、向量化回测引擎 | 给定条件能筛出股票；回测一个双均线策略并输出绩效 | 待开始 |
| **M3 Agent**（3-5 天） | LangGraph 编排、9 个工具接入、React 问答页 | 自然语言问"XX 股票近一年走势如何"能正确调工具并回答 | 待开始 |
| **M4 增强**（持续） | 定时报告、多轮记忆/用户偏好、新闻情绪（可选）、Web 部署 | 每日自动生成选股报告 | 待开始 |

## 八、依赖清单

```
# 后端（backend/requirements.txt）
akshare, tushare, pandas, numpy, pyarrow, duckdb,
mytt, langgraph, langchain-openai, pydantic,
fastapi, uvicorn, apscheduler, tenacity, loguru, pytest

# 前端（frontend/package.json）
react, typescript, vite, antd, echarts, echarts-for-react,
react-router-dom, @tanstack/react-query, axios
```

## 九、主要风险与对策

| 风险 | 对策 |
|---|---|
| AkShare 接口频繁变动/失效 | 数据源做适配器抽象层 + 锁定版本 + Tushare 兜底 |
| 接口限频被封 | 本地缓存优先、增量拉取、夜间错峰批量 |
| 回测前视/幸存者偏差 | 复权因子与成分股用历史时点数据，禁止用当前板块成分回测历史 |
| A 股交易规则复杂 | 回测引擎显式建模 T+1、涨跌停、停牌、ST |
| LLM 编造数字 | 数值全部走工具 + 提示词约束 + 报告强制标注数据时点 |

## 十、前端可视化方案（React，定稿）

**总体原则**：每完成一块后端能力，立即配一个可视化页面验收——**直观看到成果后，再进下一步**。**V0 即按终态骨架搭建**：统一导航、分层架构、组件库一次到位，后续每个里程碑只新增页面/组件，不重构骨架。

### 10.1 四阶段路线（与后端里程碑对齐）

| 阶段 | 对应后端 | 可视化内容 | 验收标准 |
|---|---|---|---|
| **V0** | M1 数据管道 ✅ | 市场概览 / 个股行情 / 数据体检 | 三页数字与 CLI（status / inspect）一致 |
| **V1** | M2 分析工具 | 选股筛选（DSL 表单化）/ 策略回测（净值/回撤/绩效卡/交易明细） | 筛选结果与回测曲线可视化 |
| **V2** | M3 Agent | AI 问答（工具调用轨迹 + 报告图表渲染，SSE 流式） | 自然语言问答出图出报告 |
| **V3** | M4 增强 | 报告中心 / 自选监控 / 概念板块热力 | 每日自动报告可浏览 |

### 10.2 最终信息架构（导航一次到位，未实现页面暂不显示）

```
【数据】市场概览 | 个股行情 | 数据体检          ← V0
【分析】选股筛选 | 策略回测 | 因子看板(可选)     ← V1
【智能】AI 问答 | 报告中心 | 自选监控            ← V2 / V3
【设置】数据源状态 | 偏好设置
```

### 10.3 技术栈

| 层 | 选型 | 理由 |
|---|---|---|
| 构建 | Vite + React 18 + TypeScript | 启动秒级；TS 保证前后端接口类型安全 |
| UI 组件 | Ant Design v5 | 数据密集型后台标配：Table（筛选结果/交易明细）、Form（DSL 筛选表单/回测参数）支撑全部未来页面 |
| 图表 | ECharts（echarts-for-react） | 单库覆盖 K线（dataZoom/十字光标）、净值/回撤曲线、涨跌分布、热力图、treemap |
| 路由 | React Router v6 | 按最终页面地图配置 |
| 服务端状态 | TanStack Query | 接口数据缓存/重取/loading 统一管理 |
| 后端 API | FastAPI + uvicorn + DuckDB | 薄 API 复用现有 Python 业务；OpenAPI 契约；V2 用 SSE 流式输出 |

### 10.4 前后端分层与扩展纪律

```mermaid
graph TB
    subgraph 前端 frontend
        P[pages 只组装] --> C[components 图表/控件复用]
        P --> A[api 层 + TanStack Query]
    end
    subgraph 后端 backend
        R[FastAPI routers 薄层] --> S[service: pipeline/storage/analytics/agent]
        S --> D[(Parquet + DuckDB)]
    end
    A --> R
```

1. **后端**：routers 只做参数校验与序列化，业务全在 service 层（复用 pipeline / storage / analytics）
2. **前端**：页面不直接 fetch（走 `api/` 层 + TanStack Query）；图表不内联配置（走 `components/` 封装）——V2 问答页渲染报告图表时复用同一批组件
3. **类型契约**：`backend/src/api/schemas.py`（pydantic）↔ `frontend/src/api/types.ts` 一一对应；起步手写，后续可用 openapi-typescript 自动生成
4. **长任务**（回测、Agent 推理）：统一 hooks 管理 loading/进度；V2 对话走 `POST /api/chat/stream`（SSE），位置已预留

### 10.5 V0 页面设计（本次落地范围）

**市场概览**：指标卡（最新交易日 / 股票数 / 总行数 / 数据大小）；当日涨跌家数与涨跌幅分布直方图；成交额 Top20、换手率 Top20 榜单；20 日新高/新低家数。

**个股行情**：代码/名称模糊搜索；K 线 + MA5/10/20/60 + 成交量副图（**红涨绿跌**：涨 `#ef232a` / 跌 `#14b143`）；信息卡（最新价/涨跌幅/换手率/区间涨跌幅/年化波动）；区间选择；数据表 + CSV 下载；标注**不复权价格**口径。

**数据体检**：全局统计（文件数/行数/大小/列表与日历更新时间）；**停更股票清单**（最新日期落后全市场）；失败清单（failed_codes.txt）；缺失值统计（按需扫描）。

### 10.6 前端目录结构（终态）

```
frontend/
├── vite.config.ts              # proxy: /api → localhost:8000
└── src/
    ├── routes.tsx              # 最终页面地图一次配置
    ├── layouts/AppLayout.tsx   # 侧边导航四大分组
    ├── api/                    # 每后端 router 一个 client + types.ts 契约
    ├── components/             # StockPicker / KlineChart / MetricCard / RankTable
    ├── pages/
    │   ├── MarketOverview/     # V0
    │   ├── StockDetail/        # V0
    │   ├── DataHealth/         # V0
    │   ├── Screener/           # V1
    │   ├── Backtest/           # V1
    │   └── Chat/               # V2
    └── hooks/
```

### 10.7 V0 实施步骤

1. 后端：FastAPI 骨架 + V0 五端点（市场概览聚合 / 个股日线 / 股票搜索 / 数据体检 / 健康检查），引入 DuckDB 做全市场截面聚合
2. 前端：Vite 脚手架 + antd / ECharts / Router / TanStack Query + proxy 配置
3. 前端骨架：最终导航布局 + api 层 + KlineChart 组件封装
4. 三页实现（市场概览 / 个股行情 / 数据体检）
5. 联调验收（后端 :8000，前端 :5173）+ commit

### 10.8 启动方式

```
后端：cd backend && python main.py api    # 或 uvicorn src.api.app:app --reload --port 8000
前端：cd frontend && npm run dev          # http://localhost:5173（/api 代理到 8000）
```
