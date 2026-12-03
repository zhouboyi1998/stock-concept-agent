<h1 align="center">📈 stock-concept-agent</h1>

<p align="center">
<a target="_blank" href="https://github.com/zhouboyi1998/stock-concept-agent"> 
<img src="https://img.shields.io/github/stars/zhouboyi1998/stock-concept-agent?logo=github">
</a>
</p>

<p align="center">
A股量化分析 Agent —— 数据管道 → 量化分析 → 智能问答的渐进式项目（Monorepo：<code>backend/</code> + <code>frontend/</code>）
</p>

## 🧰 技术栈

### 后端

<p align="center">
<img src="https://img.shields.io/badge/Python-3.10-3776AB?logo=python&logoColor=white">
<img src="https://img.shields.io/badge/FastAPI-0.162-009688?logo=fastapi&logoColor=white">
<img src="https://img.shields.io/badge/Uvicorn-0.54-444444">
<img src="https://img.shields.io/badge/Pandas-2.3-150458?logo=pandas&logoColor=white">
<img src="https://img.shields.io/badge/NumPy-2.2-013243?logo=numpy&logoColor=white">
<img src="https://img.shields.io/badge/DuckDB-1.5-FFF000?logo=duckdb&logoColor=black">
<img src="https://img.shields.io/badge/PyArrow-25.0-EE4C2C">
</p>

<p align="center">
<img src="https://img.shields.io/badge/AkShare-1.18-2E8B57">
<img src="https://img.shields.io/badge/BaoStock-0.9-1E90FF">
<img src="https://img.shields.io/badge/Pydantic-2.14-E92063?logo=pydantic&logoColor=white">
<img src="https://img.shields.io/badge/Loguru-0.8-C71585">
<img src="https://img.shields.io/badge/Tenacity-9.2-BDB76B">
</p>

### 前端

<p align="center">
<img src="https://img.shields.io/badge/React-19.3-61DAFB?logo=react&logoColor=black">
<img src="https://img.shields.io/badge/TypeScript-7.0-3178C6?logo=typescript&logoColor=white">
<img src="https://img.shields.io/badge/Vite-8.4-646CFF?logo=vite&logoColor=white">
<img src="https://img.shields.io/badge/Ant%20Design-6.7-0170FE?logo=antdesign&logoColor=white">
<img src="https://img.shields.io/badge/ECharts-6.1-AA344D?logo=apacheecharts&logoColor=white">
</p>

<p align="center">
<img src="https://img.shields.io/badge/React%20Router-7.18-CA4245?logo=reactrouter&logoColor=white">
<img src="https://img.shields.io/badge/TanStack%20Query-5.108-FF4154?logo=reactquery&logoColor=white">
<img src="https://img.shields.io/badge/Axios-1.22-5A29E4?logo=axios&logoColor=white">
<img src="https://img.shields.io/badge/Day.js-1.11-FF5F4C">
</p>

## ⌛ 开始

### 0. 环境要求

| 工具 | 版本要求 | 说明 |
|---|---|---|
| Python | 3.10+ | 开发环境使用 3.10.11 |
| Node.js | 18+（建议 20/22） | 前端构建，开发环境使用 22 |
| Git | 较新版本即可 | 克隆仓库 |

### 1. 获取代码

```bash
# Gitee（国内推荐）
git clone https://gitee.com/zhouboyi/stock-concept-agent.git
# 或 GitHub
git clone https://github.com/zhouboyi1998/stock-concept-agent.git

cd stock-concept-agent
```

### 2. 后端：创建虚拟环境并安装依赖

```bash
cd backend

# 创建虚拟环境（约定路径：backend/src/venv，已被 .gitignore 忽略）
python -m venv src/venv

# 激活虚拟环境
# Windows:
src\venv\Scripts\activate
# macOS / Linux:
# source src/venv/bin/activate

# 安装依赖
pip install -r requirements.txt
```

> 💡 国内网络建议使用镜像并仅安装二进制包（避免中文 Windows 下旧版源码构建触发 GBK 编码报错）：
> ```bash
> pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple --only-binary :all:
> ```

### 3. 后端：拉取行情数据

数据保存在 `backend/data/`（已 git 忽略，不随仓库分发），首次使用必须自行拉取：

```bash
# 首次运行：全量初始化（交易日历 + 股票列表 + 全市场约 5500 只日线，耗时较长）
python main.py update --mode init

# 日常增量更新（建议收盘后运行）
python main.py update

# 常用数据检查命令
python main.py status            # 数据概况（文件数 / 行数 / 大小 / 最新日期）
python main.py inspect 600519    # 查看单只股票最近 10 行日线
python main.py snapshot          # 全市场实时快照
```

> 说明：数据源按 AkShare（新浪）→ BaoStock → 东财 多源自动降级重试；失败记录写入 `data/failed_codes.txt`，可在「数据体检」页查看。

### 4. 后端：启动 API 服务

```bash
# 默认 http://127.0.0.1:8000
python main.py api

# 开发模式（代码热重载）
python main.py api --reload
```

验收：浏览器打开 `http://127.0.0.1:8000/docs` 查看 OpenAPI 文档，或访问 `http://127.0.0.1:8000/api/health` 应返回 `{"status": "ok", ...}`。

### 5. 前端：安装依赖并启动

另开一个终端，回到仓库根目录：

```bash
cd frontend

npm install
npm run dev        # http://localhost:5173
```

> - npm 下载慢可加镜像：`npm install --registry=https://registry.npmmirror.com`
> - 前端 dev server 已配置 `/api` 代理到 `http://127.0.0.1:8000`（见 `vite.config.ts`），**请先启动后端**再打开页面。

### 6. 访问验收

打开 `http://localhost:5173`：

| 页面 | 路由 | 内容 |
|---|---|---|
| 市场概览 | `/` | 指标卡 / 涨跌幅分布 / 涨跌统计 / 成交额与换手率 TOP20 |
| 个股行情 | `/stocks` | 代码或名称搜索 / K线（MA+成交量）/ 区间统计 |
| 数据体检 | `/data-health` | 数据集概况 / 停更清单 / 失败清单 / 缺失统计 |

## 💼 项目模块

### 架构总览

```
┌──────────────┐     /api 代理（开发）     ┌─────────────────────────────────────┐
│   frontend   │ ───────────────────────→ │  backend                            │
│  React SPA   │                          │  FastAPI routers（薄层，参数校验）     │
│  V0 三页     │ ←─────────────────────── │    ↓                                │
└──────────────┘          JSON            │  storage/query.py（DuckDB 聚合+缓存） │
                                          │    ↓                                │
                                          │  data/*.parquet（本地数据）           │
                                          │    ↑                                │
                                          │  pipeline/update.py（增量更新）       │
                                          │    ↑                                │
                                          │  datasource（AkShare/BaoStock/东财）  │
                                          └─────────────────────────────────────┘
```

### 后端 `backend/`

| 模块 | 路径 | 职责 |
|---|---|---|
| CLI 入口 | `main.py` | `update / snapshot / status / inspect / api` 子命令 |
| 全局配置 | `src/config.py` | 数据路径、并发数、代理绕行（NO_PROXY） |
| 数据源适配 | `src/datasource/ak_client.py` | AkShare（新浪）/ BaoStock / 东财多源自动降级 |
| 数据管道 | `src/pipeline/update.py` | 交易日历、股票列表、日线增量更新与数据检查 |
| 存储 | `src/storage/store.py` | Parquet 读写（按股票一文件，代码在文件名中） |
| 查询服务 | `src/storage/query.py` | DuckDB 全市场聚合 + TTL 缓存：概览 / 体检 / 搜索 / 日线 |
| API 服务 | `src/api/` | FastAPI 应用（`app.py`）、pydantic 契约（`schemas.py`）、routers：`market / stocks / health`（`screener / backtest / chat` 为 V1/V2 预留） |

### 前端 `frontend/`

| 模块 | 路径 | 职责 |
|---|---|---|
| 路由地图 | `src/routes.tsx` | `/`、`/stocks`、`/data-health` |
| 全局布局 | `src/layouts/AppLayout.tsx` | 侧边导航 + 顶栏（数据口径 / API 状态） |
| API 层 | `src/api/` | `client.ts`（axios）、`hooks.ts`（TanStack Query）、`types.ts`（与后端 `schemas.py` 一一对应的类型契约） |
| 通用组件 | `src/components/` | `KlineChart`（K线+MA+成交量）、`MetricCard`、`RankTable` |
| 页面 | `src/pages/` | `MarketOverview / StockDetail / DataHealth`（V0）；`Screener / Backtest`（V1）、`Chat`（V2）预留 |

### 里程碑与规划

| 阶段 | 内容 | 状态 |
|---|---|---|
| M1 数据管道 | 多源日线获取 + Parquet 存储 + CLI | ✅ 已完成 |
| V0 可视化 | FastAPI 五端点 + React 三页 | ✅ 已完成 |
| M2 分析工具 | 指标计算 / 筛选 DSL / 回测引擎 | 🚧 规划中 |
| V1 分析可视化 | 选股筛选页 / 策略回测页 | 🚧 规划中 |
| M3 Agent | LangGraph 编排 + 工具接入 + AI 问答页 | 规划 |
| M4 增强 | 定时报告 / 自选监控 / 部署 | 规划 |

详细设计（数据管道、分析层、Agent、四阶段可视化方案）见 [PLAN.md](PLAN.md)。
