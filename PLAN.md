# A股量化分析 Agent 实现方案

> 本文档为项目设计方案（**v3，纵向贯通优先**）。落地过程中如有调整，以代码为准。
> 当前进度：**S0 已完成** —— 基础数据管道（全市场日线 + 交易日历 + 多源降级）✅ + V0 可视化三页 ✅；
> 下一步：**S1 分析核心最小集**（指标 → 筛选 → 回测，两个新页面）。

## 〇、总体规划思路（v3 核心决策）

### 0.1 从「横向里程碑」转向「纵向贯通」

旧路线（v2）的问题：每个模块都追求完整——数据层先补全复权/板块/资金流/财务，再去分析层，再去 Agent。任何一环的增强项都可能无限膨胀，**系统迟迟无法端到端跑通**。

新路线（v3）的核心原则：

1. **每一步只实现"能让主流程跑起来"的核心最小集**，完成即进入下一步；
2. **先让 数据 → 分析 → Agent → 前端 全链路贯通（系统能跑）**，再回头逐项增强（结果变准）；
3. 优先级判定标准只有一条：**"没有它，系统还能跑吗？"** 能跑就后移——哪怕跑出来的结果不完全准确；
4. 后移项不丢弃，全部登记在 7.2 增强阶段（E1~E4），按"对 Agent 判断准确性的影响"排序补回。

```mermaid
graph LR
    subgraph 旧路线横向铺开
        A1[数据层做全] --> A2[分析层做全] --> A3[Agent做全] --> A4[才首次端到端]
    end
    subgraph 新路线纵向贯通
        B1[S0 数据基座] --> B2[S1 分析最小集] --> B3[S2 Agent最小闭环] --> B4[S3 端到端验收]
        B4 --> E[E1~E4 回头增强]
    end
```

### 0.2 增强项判定示例

| 能力 | 没有它系统能跑吗 | 影响 | 结论 |
|---|---|---|---|
| 复权因子 | 能跑 | 分红除权日附近指标失真 | 后移 E1 |
| 概念板块成分 | 能跑 | Agent 无法按板块圈定股票池 | 后移 E1 |
| 资金流 / 财务指标 | 能跑 | 回答缺少资金面/基本面维度 | 后移 E1 |
| 实时快照 | 能跑 | 只能收盘后分析 | 后移 E1 |
| KDJ/BOLL 等全部指标 | 能跑 | MA/MACD/RSI 已够筛选用 | 后移 E2 |
| 回测滑点/停牌/ST 精细建模 | 能跑 | 回测收益略乐观 | 后移 E2 |
| Agent 多轮记忆 / SSE 流式 | 能跑 | 单轮问答 + 一次性返回也能用 | 后移 E3 |
| 定时报告 / 部署 | 能跑 | 手动启动也能用 | 后移 E4 |

## 一、总体架构

```mermaid
graph TB
    subgraph 数据源
        A1[AkShare 免费接口]
        A2[BaoStock 备用]
    end
    subgraph 数据层
        B[采集调度器 增量更新] --> C[本地数据仓库 Parquet + DuckDB]
    end
    subgraph 分析层
        D[指标/因子计算] --> E[选股筛选器]
        E --> F[回测引擎 绩效评估]
    end
    subgraph Agent层
        G[LangGraph 状态机 规划-调工具-校验-汇总] --> H[工具注册表]
    end
    subgraph 展示层
        I[React Web 界面]
        J[Markdown 报告]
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

| 模块 | 选型 | 说明 |
|---|---|---|
| 数据源 | **AkShare**（主）+ BaoStock（备） | 已实现多源降级（新浪/东财/BaoStock）；Tushare 可选后补 |
| 存储 | **Parquet + DuckDB** | 日线按股票分文件列存 + DuckDB 全市场截面聚合 |
| 计算 | pandas / numpy | 指标自研向量化实现，S1 不引入 mytt，减少依赖 |
| 回测 | 自研向量化回测 | vectorbt 后移（E2 评估） |
| Agent | **LangGraph** + OpenAI 兼容 LLM（DeepSeek / Qwen 等） | 状态机可控、易调试，国内模型接口便宜 |
| 前端 | **React 19 + TypeScript + Vite + Ant Design v6 + ECharts** | 实际锁定版本：antd 6.7 / echarts 6.1 / Router 7.18 / TanStack Query 5.108 |
| 服务 | FastAPI + uvicorn | APScheduler 定时任务后移（E4） |
| 工程 | pydantic / tenacity / loguru / pytest | 重试限频、结构化日志 |

## 三、目录结构（含现状标注）

```
stock-concept-agent/           # Monorepo 单仓库双目录
├── PLAN.md                    # 本方案文档
├── README.md                  # 技术栈徽章 + 构建教程 + 模块说明
├── backend/                   # Python 后端（数据/分析/Agent/API）
│   ├── main.py                # CLI 入口（update / status / inspect / snapshot / api）
│   ├── requirements.txt
│   ├── src/
│   │   ├── config.py          # ✅ 路径与常量配置
│   │   ├── datasource/        # ✅ 多源降级 + 重试 + 限频（ak_client.py）
│   │   ├── storage/           # ✅ store.py 落库/增量合并; query.py 查询聚合
│   │   ├── pipeline/          # ✅ update.py 增量更新管道
│   │   ├── analytics/         # 🔨 S1：indicators.py / screeners.py / backtest.py / metrics.py
│   │   ├── agent/             # 🔨 S2：tools.py（工具注册）/ graph.py（LangGraph）/ prompts/
│   │   ├── api/               # ✅ app.py / schemas.py
│   │   │   └── routers/       # ✅ market / stocks / health；🔨 screener / backtest / chat（S1/S2）
│   │   └── scheduler/         # ⏳ E4：收盘后定时更新
│   ├── data/                  # 本地数据仓库（parquet），gitignore
│   ├── logs/
│   └── scripts/
├── frontend/                  # React 前端
│   └── src/
│       ├── routes.tsx         # ✅ 路由配置
│       ├── layouts/           # ✅ AppLayout 侧边导航
│       ├── api/               # ✅ types.ts / client.ts / hooks.ts
│       ├── components/        # ✅ KlineChart / MetricCard / RankTable
│       └── pages/             # ✅ MarketOverview / StockDetail / DataHealth
│                              #    🔨 Screener / Backtest（S1）/ Chat（S2）
└── tests/
```

## 四、数据层设计

### 4.1 已完成（S0 基础数据基座）

| 数据 | 状态 | 说明 |
|---|---|---|
| 股票列表 | ✅ | 代码/名称/最新价等基础字段，约 5583 只 |
| 日线行情 | ✅ | 开高低收/量额/换手率/涨跌幅，**不复权**，2015 至今约 1152 万行 |
| 交易日历 | ✅ | 含预排的未来日期（覆盖至 2026 年底） |
| 增量更新 | ✅ | `python main.py update`，只拉缺失区间 |
| 限频与容错 | ✅ | `fetch_with_retry`（tenacity 重试 + 退避），批量串行 + sleep |
| 数据体检 | ✅ | 停更清单 / 失败清单 / 缺失值统计（CLI + `/api/health/data`） |

### 4.2 增强项（E1，贯通后按序补）

| 增强项 | 缺失影响 | 补法要点 |
|---|---|---|
| 复权因子 | 除权除息日前后价格断层，均线/MACD/回测收益失真 | AkShare 复权因子接口 → 落 factor 列 → 分析时动态前/后复权 |
| 概念/行业板块成分 | Agent 无法"按板块圈股"，筛选 universe 受限 | `stock_board_concept_cons_em` 等接口落板块成员表 |
| 资金流向 | 缺少主力/北向资金维度 | 东财资金流接口，按日增量 |
| 财务指标 | 缺少 PE/PB/ROE/增速等基本面 | 财务指标接口，更新频率低（季度） |
| 实时快照 | 仅支持收盘后分析，盘中无法查询 | 实时行情接口 + 短 TTL 缓存 |

> 口径原则：增强项补回前，报告与页面必须标注当前口径（**不复权、无板块/资金/财务**），避免误导。

## 五、分析层设计

### 5.1 核心最小集（S1 实现范围）

**技术指标**（`analytics/indicators.py`，只做筛选与回测必需的）：

- 均线族：MA5/10/20/60、EMA12/26
- MACD(12,26,9)：DIF / DEA / HIST
- RSI6 / RSI14
- 量能：5/10 日均量、量比（当日量 ÷ 5 日均量）
- 统计：5/20/60 日涨跌幅（动量）、20/60 日年化波动率
- 已有字段直接可用：收盘价、涨跌幅、换手率、成交额

**选股筛选器**（`analytics/screeners.py`，DSL v0）：

```json
{
  "conditions": [
    {"field": "close",   "op": ">", "ref": "ma20"},
    {"field": "rsi14",   "op": "<", "value": 70},
    {"field": "turnover","op": ">", "value": 3}
  ],
  "order_by": [{"field": "pct_chg", "desc": true}],
  "limit": 50
}
```

- 条件之间仅 **AND**；`op` ∈ `> >= < <= between`；右侧支持 `ref`（指标字段）或 `value`（常数）
- 基于最新交易日截面，DuckDB/pandas 全市场一次过滤（秒级）
- 端点：`POST /api/screener/screen`（提交条件→命中股票+指标值）、`GET /api/screener/fields`（字段/算子/中文名，供前端动态渲染表单）
- **后移**：OR/嵌套条件、universe 板块圈股、跨周期条件 → E2

**回测引擎**（`analytics/backtest.py` + `metrics.py`，最小版）：

- 内置策略先只做 **双均线交叉**（`ma_cross`，参数 fast/slow），单股票、日频
- A 股规则最小建模：信号次日成交（T+1）、涨停不买/跌停不卖（按涨跌停价判断）、佣金万 2.5 + 卖出印花税 0.05%
- 输出：净值曲线、回撤曲线、交易明细、绩效（总收益/年化/最大回撤/夏普/胜率/交易次数）
- 端点：`POST /api/backtest/run`
- **后移**：滑点、停牌日、ST 标记、多股票组合、自定义策略 DSL、参数寻优 → E2

### 5.2 增强项（E2）

指标扩容（KDJ/BOLL/ATR/OBV…）→ 因子库（估值/成长/动量/波动率/流动性）→ DSL 高级版（OR/嵌套/universe/top_n 复杂排序）→ 回测精细化（滑点/停牌/ST/vectorbt 评估）→ 参数寻优与组合回测。

## 六、Agent 设计

### 6.1 核心最小闭环（S2 实现范围）

**模式**：LangGraph 单轮 Plan-and-Execute：

```
理解意图 → 规划(LLM 输出 JSON 工具调用计划) → 循环(调工具→观察) → 汇总(LLM 生成报告)
```

**工具注册表**（`agent/tools.py`，先 6 个，全部结构化 JSON 返回）：

| 工具 | 功能 |
|---|---|
| `search_stock` | 按代码/名称搜股票 |
| `get_quote` | 区间行情（不复权口径，标注数据时点） |
| `calc_indicators` | 计算指定指标并返回序列/最新值 |
| `screen_stocks` | 执行筛选 DSL v0，返回候选股 |
| `run_backtest` | 运行双均线回测，返回绩效+净值 |
| `get_market_overview` | 市场概览聚合（复用 query.py） |

**防幻觉三道防线**（最小版先做前两道）：

1. 系统提示词强制：*任何数字必须来自工具返回，禁止自行推算或编造*
2. 工具返回附带 `data_quality` 字段（如 "截至 2026-12-02 收盘 · 不复权"），报告末尾自动附数据来源与时间
3. （E3）关键数值代码层复核

**接口与页面**：`POST /api/chat`（同步返回完整回答 + 工具调用轨迹）；Chat 页 = 输入框 + 工具轨迹折叠面板 + Markdown 报告渲染。
**后移**：多轮记忆/用户偏好、SSE 流式、出图工具、板块/资金流/财务工具、报告中心 → E3。

**典型交互示例**（S2 验收场景）：

> 用户："帮我看看贵州茅台近一年的走势，再用双均线回测一下"
> Agent 规划 → `search_stock(茅台)` → `get_quote(600519, 近一年)` → `run_backtest(ma_cross)` → 生成带数值与数据时点的简报

### 6.2 增强项（E3）

多轮对话记忆 / 用户偏好 → 工具全量扩充（板块成分、资金流、财务、出图）→ SSE 流式输出 → 数值复核防线 → 图表自动渲染 → 报告中心。

## 七、实施路线（v3）

### 7.1 主线：纵向贯通（核心最小集，完成即下一段）

| 阶段 | 内容（只列核心最小集） | 验收标准（能跑即可） | 状态 |
|---|---|---|---|
| **S0 数据+可视化基座** | M1 基础管道（列表/日线/日历/增量）+ V0 三页 | CLI 可更新可查数；三页数字与 CLI 一致 | **✅ 已完成** |
| **S1 分析核心** | indicators 最小集 + screener DSL v0 + 回测最小版；Screener/Backtest 两页 | 页面上组合 3 个条件能筛出股票；双均线回测能出净值曲线与绩效卡 | **下一步** |
| **S2 Agent 闭环** | LangGraph 状态机 + 6 工具 + `POST /api/chat` + Chat 页 | 自然语言问"茅台近一年走势"能正确调工具并给出带数据时点的回答 | 待开始 |
| **S3 端到端验收** | 一句问题 → 工具链 → 报告 → 页面展示，全链路联调 | 演示场景跑通，可对外 demo | 待开始 |

### 7.2 增强阶段（贯通后按序，每项独立可交付）

| 阶段 | 内容（按优先级） | 目标 |
|---|---|---|
| **E1 数据增强** | 复权因子 → 概念板块成分 → 资金流 → 财务指标 → 实时快照 | Agent 判断准确性 |
| **E2 分析增强** | 指标扩容 → 因子库 → DSL 高级版 → 回测精细化 | 策略表达力与回测可信度 |
| **E3 Agent 增强** | 多轮记忆 → 工具全量 → SSE 流式 → 防幻觉强化 → 图表/报告中心 | 交互体验与回答质量 |
| **E4 产品化/工程** | 定时调度与日报 → 自选监控 → 部署 → bundle 按需引入等工程优化 | 可长期运行与对外可用 |

### 7.3 节奏纪律

> 每段主线只做最小集 → **冒烟验收（能跑）→ 立即进入下一段** → 全部贯通后，再按 E1→E4 逐个增强。
> 任何"看起来很重要但可后移"的想法，先登记进 7.2，不在主线阶段插队。

## 八、下一步行动建议（S1 详细拆解）

S1 拆成两个纵向切片，**先筛选闭环，再回测闭环**，各自完成即验收：

| 步骤 | 内容 | 验收 |
|---|---|---|
| **S1-A** | `analytics/indicators.py`：MA/EMA/MACD/RSI/量比/动量/波动率（向量化，pytest 单测对照手算值） | 单测通过 |
| **S1-B** | `analytics/screeners.py` DSL v0 + `routers/screener.py` 两端点 + schemas | `curl` 提交 3 条件返回命中股 |
| **S1-C** | 前端 Screener 页：字段下拉（fields 接口驱动）+ 条件行 + 结果 Table + 跳个股 | 页面筛选出结果，与 curl 一致 |
| **S1-D** | `analytics/backtest.py` + `metrics.py`：双均线回测 + `POST /api/backtest/run` | curl 跑通茅台双均线返回绩效 |
| **S1-E** | 前端 Backtest 页：参数表单 + 净值/回撤 ECharts + 绩效卡 + 交易明细 | 页面出曲线与绩效 |
| **S1-F** | 联调冒烟 + 提交 | 全链路可演示 |

**为什么 S1 不先补复权/板块/资金流**：现有"不复权日线 + 全市场截面"已足以让筛选、回测、Agent 跑通全部流程；复权因子属于 E1 第一优先，届时回测口径随之升级，前端只需在数据口径 Tag 处改文案。

## 九、依赖清单（按阶段引入）

```
# 已有（backend/requirements.txt）
akshare, baostock, pandas, numpy, pyarrow, duckdb, pydantic,
fastapi, uvicorn, tenacity, loguru, pytest, requests

# S1 新增：无（指标自研，不引入 mytt）
# S2 新增：langgraph, langchain-openai

# 前端（已有）：react, typescript, vite, antd, echarts, echarts-for-react,
#               react-router-dom, @tanstack/react-query, axios, dayjs
```

## 十、主要风险与对策

| 风险 | 对策 |
|---|---|
| AkShare 接口频繁变动/失效 | 数据源适配器抽象层 + 锁定版本 + BaoStock 兜底 |
| 接口限频被封 | 本地缓存优先、增量拉取、夜间错峰批量 |
| 回测前视/幸存者偏差 | 复权因子与成分股用历史时点数据（E1 补数据后严格执行） |
| A 股交易规则复杂 | 回测引擎显式建模 T+1、涨跌停（最小集）；停牌/ST 后移 E2 |
| LLM 编造数字 | 数值全部走工具 + 提示词约束 + 报告强制标注数据时点 |
| **贯通优先导致结果口径不全** | 报告/页面统一标注"不复权 · 无板块/资金流"；E1 按优先级补数据并更新口径文案 |

## 十一、前端可视化方案

**总体原则**：每完成一块后端能力，立即配一个（最小）可视化页面验收；**骨架一次到位，后续只加页面不重构**。

### 11.1 阶段路线

| 阶段 | 对应后端 | 内容 | 状态 |
|---|---|---|---|
| **V0** | S0 | 市场概览 / 个股行情 / 数据体检 | **✅ 已完成** |
| **V1** | S1 | 选股筛选（表单化 DSL）/ 策略回测（净值/回撤/绩效卡/交易明细） | **✅ 已完成** |
| **V2** | S2 | AI 问答（工具调用轨迹 + Markdown 报告，同步返回） | **✅ 已完成** |
| **V3** | E1~E4 | 报告中心 / 自选监控 / 板块热力 / SSE 流式 | 后移 |

### 11.2 信息架构（导航一次到位，未实现页面不显示）

```
【数据】市场概览 | 个股行情 | 数据体检          ← ✅ V0
【分析】选股筛选 | 策略回测                     ← ✅ S1
【智能】AI 问答                                ← ✅ S2
【设置】数据源状态 | 偏好设置                    ← E4
```

### 11.3 分层与扩展纪律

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
2. **前端**：页面不直接 fetch（走 `api/` 层 + TanStack Query）；图表不内联配置（走 `components/` 封装）
3. **类型契约**：`backend/src/api/schemas.py`（pydantic）↔ `frontend/src/api/types.ts` 一一对应；起步手写
4. **长任务**（回测、Agent 推理）：统一 hooks 管理 loading；SSE 位置预留给 E3

### 11.4 V0 页面（已完成，验收基线）

- **市场概览**：4 指标卡 + 12 档涨跌幅分布图 + 涨跌统计（含 20 日新高/新低）+ 成交额/换手率双 TOP20
- **个股行情**：搜索 + K 线（MA5/10/20/60 + 成交量）+ 7 张区间统计卡；**红涨 `#ef232a` / 绿跌 `#14b143`**；标注不复权口径
- **数据体检**：文件数/行数/体积/列表与日历时间 + 停更清单 + 失败清单 + 缺失统计

### 11.5 启动方式

```
后端：cd backend && python main.py api    # 或 uvicorn src.api.app:app --reload --port 8000
前端：cd frontend && npm run dev          # http://localhost:5173（/api 代理到 8000）
```
