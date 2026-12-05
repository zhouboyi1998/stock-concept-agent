# 开发待办记录

> 只记录与**功能代码**相关的编程待办，按时间顺序排列。
> 每个待办项下缩进列出该步骤最终改动的文件，格式为可点击链接 `[**文件名**](./相对路径)`（相对仓库根）；依赖安装、验证、数据操作等不改代码的步骤不列文件。
> 不含：git 提交、远程仓库、文档撰写、规划调整等非功能事项。

---

## 1. M1 数据管道（数据获取与存储）

- [x] 总体架构设计与技术选型（AkShare 为主 + BaoStock 兜底）
- [x] 创建项目结构（config / datasource / storage / pipeline）+ 配置文件
  - [**config.py**](./backend/src/config.py)
- [x] 环境准备：Python 3.10 venv + 安装核心依赖（akshare / pandas / pyarrow 等）
- [x] datasource/ak_client.py：AkShare 封装（限频 + tenacity 重试 + 随机退避）
  - [**ak_client.py**](./backend/src/datasource/ak_client.py)
- [x] storage/store.py：Parquet 存储层（原子写入、增量合并去重、最后日期查询）
  - [**store.py**](./backend/src/storage/store.py)
- [x] pipeline/update.py：更新管道（全量初始化 + 增量更新）
  - [**update.py**](./backend/src/pipeline/update.py)
- [x] main.py CLI 重构（update / status / inspect / snapshot）
  - [**main.py**](./backend/main.py)
- [x] 环境验证发现问题：东财接口失败（系统代理 + IP 限流双重原因）
- [x] 修复：NO_PROXY 强制国内站点直连
  - [**config.py**](./backend/src/config.py)
- [x] 多源降级改造：新浪 → BaoStock → 东财 自动切换
  - [**ak_client.py**](./backend/src/datasource/ak_client.py)
- [x] 小批量测试验证字段口径一致
- [x] 全量数据初始化（5583 只股票日线，2015 至今）

## 2. V0 后端：FastAPI 五端点

- [x] FastAPI 骨架（app.py + CORS）
  - [**app.py**](./backend/src/api/app.py)
- [x] storage/query.py：DuckDB 全市场截面聚合服务 + TTL 内存缓存
  - [**query.py**](./backend/src/storage/query.py)
- [x] api/schemas.py：13 个 pydantic 契约模型
  - [**schemas.py**](./backend/src/api/schemas.py)
- [x] routers/：市场概览 / 个股日线+搜索 / 数据体检 / 健康检查 五个端点
  - [**market.py**](./backend/src/api/routers/market.py)
  - [**stocks.py**](./backend/src/api/routers/stocks.py)
  - [**health.py**](./backend/src/api/routers/health.py)
- [x] main.py 新增 api 子命令（启动 uvicorn）
  - [**main.py**](./backend/main.py)
- [x] 五端点 curl 验证全部 200

## 3. V0 前端：脚手架搭建

- [x] 删除 frontend/.gitkeep，create-vite 生成 React+TS 模板（规避交互卡住：--no-interactive 等参数）
  - [**package.json**](./frontend/package.json)
  - [**vite.config.ts**](./frontend/vite.config.ts)
  - [**index.html**](./frontend/index.html)
  - [**main.tsx**](./frontend/src/main.tsx)
- [x] 安装依赖：antd / echarts / echarts-for-react / react-router-dom / @tanstack/react-query / axios / dayjs（npmmirror 镜像）
- [x] vite.config.ts 配置 proxy（:5173 → :8000）
  - [**vite.config.ts**](./frontend/vite.config.ts)
- [x] 启动 dev server，curl 验证 /api 代理连通

## 4. V0 前端：应用骨架

- [x] api/types.ts：13 个接口类型（与 schemas.py 一一对应）
  - [**types.ts**](./frontend/src/api/types.ts)
- [x] api/client.ts：axios 实例（baseURL /api）+ 5 个请求函数
  - [**client.ts**](./frontend/src/api/client.ts)
- [x] api/hooks.ts：TanStack Query hooks（useHealth / useMarketOverview / useStockSearch / useStockDaily / useDataHealth）
  - [**hooks.ts**](./frontend/src/api/hooks.ts)
- [x] layouts/AppLayout.tsx：侧边导航（数据组三项）+ 页面标题 + API 状态 Tag
  - [**AppLayout.tsx**](./frontend/src/layouts/AppLayout.tsx)
- [x] routes.tsx：createBrowserRouter 三路由 + 404 重定向
  - [**routes.tsx**](./frontend/src/routes.tsx)
- [x] main.tsx 改造：ConfigProvider(zhCN) + QueryClientProvider + RouterProvider
  - [**main.tsx**](./frontend/src/main.tsx)
- [x] index.css 全局重置、index.html 中文化、删除模板 App.tsx/App.css
  - [**index.css**](./frontend/src/index.css)
  - [**index.html**](./frontend/index.html)
- [x] components/：KlineChart（K线+MA+成交量）/ MetricCard / RankTable
  - [**KlineChart.tsx**](./frontend/src/components/KlineChart.tsx)
  - [**MetricCard.tsx**](./frontend/src/components/MetricCard.tsx)
  - [**RankTable.tsx**](./frontend/src/components/RankTable.tsx)
- [x] 三页占位 + tsc/build 验证通过
  - [**MarketOverview/index.tsx**](./frontend/src/pages/MarketOverview/index.tsx)
  - [**StockDetail/index.tsx**](./frontend/src/pages/StockDetail/index.tsx)
  - [**DataHealth/index.tsx**](./frontend/src/pages/DataHealth/index.tsx)

## 5. V0 前端：三页功能实现

- [x] utils/format.ts：红涨绿跌常量（#ef232a / #14b143）、字节/百分比格式化、错误提取
  - [**format.ts**](./frontend/src/utils/format.ts)
- [x] 市场概览页：4 指标卡 + 12 档涨跌幅分布图（前 6 档绿后 6 档红）+ 涨跌统计（含 20 日新高/新低）+ 成交额/换手率双 TOP20 榜单
  - [**MarketOverview/index.tsx**](./frontend/src/pages/MarketOverview/index.tsx)
- [x] 个股行情页：AutoComplete 搜索（默认 600519）+ 7 张区间统计卡 + K 线图
  - [**StockDetail/index.tsx**](./frontend/src/pages/StockDetail/index.tsx)
- [x] 数据体检页：9 项全局统计 + 停更股票表 + 抓取失败清单 + 缺失值统计
  - [**DataHealth/index.tsx**](./frontend/src/pages/DataHealth/index.tsx)
- [x] 组件联动微调：RankTable/KlineChart 改用 format 常量、MetricCard value 类型放宽
  - [**RankTable.tsx**](./frontend/src/components/RankTable.tsx)
  - [**KlineChart.tsx**](./frontend/src/components/KlineChart.tsx)
  - [**MetricCard.tsx**](./frontend/src/components/MetricCard.tsx)
- [x] tsc -b 零错误 + vite build 成功
- [x] curl 实测四接口（overview / daily / health / search）数据正确

## 6. S1-A 分析层：技术指标模块

- [x] 安装 pytest（清华镜像）
- [x] analytics/indicators.py：19 个指标向量化实现（MA5/10/20/60、EMA12/26、MACD 三列、RSI6/14、5/10 日均量、量比、5/20/60 日动量、20/60 日年化波动率）
  - [**__init__.py**](./backend/src/analytics/__init__.py)
  - [**indicators.py**](./backend/src/analytics/indicators.py)
- [x] 指标注册表 INDICATORS + compute_indicators（支持按需算子集）+ latest_values（NaN→None）
  - [**indicators.py**](./backend/src/analytics/indicators.py)
- [x] tests/test_indicators.py：11 个单测（手算值对照：EMA 递推、MACD 恒等、RSI 边界、波动率手算等）
  - [**pytest.ini**](./backend/pytest.ini)
  - [**test_indicators.py**](./backend/tests/test_indicators.py)
- [x] pytest 全部通过 + 茅台真实数据冒烟（数值自洽）+ 50 只批量性能测试（≈20ms/只）

## 7. S1-B 分析层：选股筛选器（DSL v0）

- [x] analytics/screeners.py：DSL v0 执行引擎（条件间 AND、value/ref 二选一、between、order_by、limit）
  - [**screeners.py**](./backend/src/analytics/screeners.py)
- [x] 两级过滤策略：DuckDB 最新截面 → 原始字段条件先过滤 → 仅对剩余股票并行计算引用到的指标（8 线程）→ 指标条件 → 排序
  - [**screeners.py**](./backend/src/analytics/screeners.py)
- [x] 结果缓存 60s + 字段目录（28 字段：9 原始 + 19 指标）
  - [**screeners.py**](./backend/src/analytics/screeners.py)
- [x] api/schemas.py 追加 8 个契约模型（ConditionIn / ScreenIn / ScreenOut / FieldsOut 等）
  - [**schemas.py**](./backend/src/api/schemas.py)
- [x] routers/screener.py：GET /api/screener/fields + POST /api/screener/screen，注册到 app.py
  - [**screener.py**](./backend/src/api/routers/screener.py)
  - [**app.py**](./backend/src/api/app.py)
- [x] tests/test_screeners.py：9 个单测（原始/指标/ref 比较/between/排序截断/缓存/skipped/校验/字段目录）
  - [**test_screeners.py**](./backend/tests/test_screeners.py)
- [x] pytest 20 passed + curl 验证：fields 200；screen 全市场 5577→1717→命中 1225 只（首次 12.8s，缓存 0ms）；非法字段返回 400

## 8. S1-C 前端：选股筛选页

- [x] api/types.ts：筛选器 8 个契约类型（ScreenerField / ScreenerOp / ScreenFieldsOut / ScreenConditionIn / ScreenOrderByIn / ScreenIn / ScreenItem / ScreenOut）
  - [**types.ts**](./frontend/src/api/types.ts)
- [x] api/client.ts + hooks.ts：fetchScreenerFields / runScreen + useScreenerFields（5min 缓存）/ useScreen（mutation）
  - [**client.ts**](./frontend/src/api/client.ts)
  - [**hooks.ts**](./frontend/src/api/hooks.ts)
- [x] pages/Screener/index.tsx：字段分组下拉（原始/指标，fields 接口驱动）+ 条件行（数值/字段二选一、between 双边界）+ 3 个预设（均线多头/放量上攻/超跌区）+ 排序条数 + 结果表（动态指标列、红涨绿跌、点击行跳个股）
  - [**Screener/index.tsx**](./frontend/src/pages/Screener/index.tsx)
- [x] routes.tsx 注册 /screener；AppLayout 新增「分析」导航组（选股筛选）
  - [**routes.tsx**](./frontend/src/routes.tsx)
  - [**AppLayout.tsx**](./frontend/src/layouts/AppLayout.tsx)
- [x] StockDetail 支持 ?code= 直达（筛选结果行点击跳转个股行情页）
  - [**StockDetail/index.tsx**](./frontend/src/pages/StockDetail/index.tsx)
- [x] tsc -b 零错误 + vite build 成功
- [x] 冒烟验收：fields 经代理 200；screen 全市场 5577 → 命中 2805（首次 33s 冷读盘，缓存 9ms 秒回）；条件/排序/动态列全对

## 9. S1-D 后端：双均线回测引擎

- [x] analytics/metrics.py：绩效指标纯函数（总收益/年化/最大回撤/夏普/胜率/交易轮次）
  - [**metrics.py**](./backend/src/analytics/metrics.py)
- [x] analytics/backtest.py：双均线回测引擎（目标仓位法 T+1 次日开盘成交、涨跌停顺延、佣金万 2.5 + 卖出印花税 0.05%、净值/回撤/交易明细）
  - [**backtest.py**](./backend/src/analytics/backtest.py)
- [x] api/schemas.py 追加回测契约（BacktestIn / EquityPoint / TradeOut / MetricsOut / BacktestOut）
  - [**schemas.py**](./backend/src/api/schemas.py)
- [x] routers/backtest.py：POST /api/backtest/run，注册到 app.py
  - [**backtest.py**](./backend/src/api/routers/backtest.py)
  - [**app.py**](./backend/src/api/app.py)
- [x] tests/test_backtest.py：单测（合成 K 线手算对照：T+1 成交/涨跌停顺延/费用/净值/回撤/绩效公式）
  - [**test_backtest.py**](./backend/tests/test_backtest.py)
- [x] pytest 全部通过（34 passed）
- [x] curl 冒烟：600519 双均线（fast=5/slow=20，100 万本金）返回 949 交易日 / 65 笔成交（32 轮平仓）/ 净值与绩效自洽（注意：茅台一手约 17 万，10 万本金买不起一手会 0 交易）

## 10. S1-E 前端：策略回测页

- [x] api/types.ts：回测契约类型（BacktestIn / EquityPoint / TradeOut / MetricsOut / BacktestOut）
  - [**types.ts**](./frontend/src/api/types.ts)
- [x] api/client.ts + hooks.ts：runBacktest + useBacktest（mutation）
  - [**client.ts**](./frontend/src/api/client.ts)
  - [**hooks.ts**](./frontend/src/api/hooks.ts)
- [x] utils/format.ts 提取 formatBig（亿/万缩写），筛选页改为复用
  - [**format.ts**](./frontend/src/utils/format.ts)
  - [**Screener/index.tsx**](./frontend/src/pages/Screener/index.tsx)
- [x] components/BacktestChart.tsx：净值 + 回撤双联图（ECharts 折线/面积 + tooltip 联动 + 初始净值参考线）
  - [**BacktestChart.tsx**](./frontend/src/components/BacktestChart.tsx)
- [x] pages/Backtest/index.tsx：参数表单（股票搜索/快慢线/区间/本金）+ 7 张绩效卡 + 图表 + 交易明细表 + 口径标注
  - [**Backtest/index.tsx**](./frontend/src/pages/Backtest/index.tsx)
- [x] routes.tsx 注册 /backtest；AppLayout「分析」组新增策略回测入口
  - [**routes.tsx**](./frontend/src/routes.tsx)
  - [**AppLayout.tsx**](./frontend/src/layouts/AppLayout.tsx)
- [x] tsc -b 零错误 + vite build 成功
- [x] 冒烟验收：SPA /backtest 200；接口经代理 200（600519 全历史 2896 交易日 / 177 笔成交 / 88 轮平仓，240ms），与 S1-D 口径一致

## 11. S2-A Agent 共享工具层（6 工具 + 契约 + 单测）

- [x] config.py 增加 LLM 配置（env 注入 API Key / Base URL / 模型名，无 Key 降级不崩溃）；requirements.txt 追加 langgraph / langchain-openai
  - [**config.py**](./backend/src/config.py)
  - [**requirements.txt**](./backend/requirements.txt)
  - [**.env.example**](./backend/.env.example)（模板不含真实 Key；.gitignore 加 `!.env.example` 例外放行）
  - [**.gitignore**](./.gitignore)
- [x] agent/tools.py：共享工具层 6 工具（search_stock / get_quote / calc_indicators / screen_stocks / run_backtest / get_market_overview），统一返回 {ok, tool, args, data, data_quality}；面向 LLM 裁剪返回体（不返全量K线/净值）
  - [**tools.py**](./backend/src/agent/tools.py)
- [x] agent/contracts.py：工具输出与调用轨迹的基础结构（ToolResult / ToolTrace）
  - [**contracts.py**](./backend/src/agent/contracts.py)
- [x] tests/test_agent_tools.py：工具层单测（12 个：注册表/参数校验/本地数据冒烟），全量 pytest 46 passed
  - [**test_agent_tools.py**](./backend/tests/test_agent_tools.py)

## 12. S2-B Agent 图状态机（LangGraph Plan-and-Execute + prompts）

- [x] 安装依赖：langgraph（1.2.25）/ langchain-openai（1.7.4）/ python-dotenv 入 venv
  - [**requirements.txt**](./backend/requirements.txt)
- [x] agent/langgraph_impl/prompts.py：规划提示词（注入工具目录与最新交易日，约束 JSON 计划）+ 汇总提示词（防幻觉：数字只来自工具、末尾强制数据时点）
  - [**prompts.py**](./backend/src/agent/langgraph_impl/prompts.py)
- [x] agent/langgraph_impl/graph.py：状态机 plan → execute 循环 → summarize；LLM 可注入（离线测试）；计划解析容错（代码围栏/寒暄/非法条目）；未知工具与参数错误只记失败轨迹；无 Key 抛 AgentNotConfiguredError；汇总漏写口径时用最后一步成功结果的 data_quality 兜底
  - [**graph.py**](./backend/src/agent/langgraph_impl/graph.py)
  - [**__init__.py**](./backend/src/agent/langgraph_impl/__init__.py)
- [x] tests/test_agent_graph.py：fake LLM 离线测试 9 个（JSON 解析容错 / 多步工具循环 / 部分失败继续 / 空计划跳过工具 / 未知工具 / 口径兜底 / 无 Key 降级）
  - [**test_agent_graph.py**](./backend/tests/test_agent_graph.py)
- [x] pytest 全量通过（55 passed）

## 13. S2-C Chat API（POST /api/chat + 503 降级）

- [x] api/schemas.py 追加 ChatIn（问题去首尾空白、1~500 字）/ ChatOut（answer + tool_trace + data_quality + elapsed_ms + model）
  - [**schemas.py**](./backend/src/api/schemas.py)
- [x] api/routers/chat.py：POST /api/chat；未配置 Key 503、AgentNotConfiguredError 503、其他异常 500；同步 def 路由（线程池执行，不阻塞事件循环）
  - [**chat.py**](./backend/src/api/routers/chat.py)
- [x] app.py 注册 chat 路由，版本 0.4.0，描述更新到 S2
  - [**app.py**](./backend/src/api/app.py)
- [x] tests/test_chat_api.py：8 个 TestClient 用例（空白/超长 422、去空白、无 Key 503、竞态 503、200 契约、500、路由注册），全量 63 passed
  - [**test_chat_api.py**](./backend/tests/test_chat_api.py)
- [x] 冒烟：真实 Key 走通 `POST /api/chat`（deepseek-chat，规划 2 步 get_quote + calc_indicators，7.08s，答案带数据口径）；无 Key 503 由单测覆盖；顺手修正轨迹摘要区间起点显示为「截至 最新日」

## 14. S2-D 前端 Chat 页（Markdown 简报 + 工具轨迹）

- [x] 安装 react-markdown + remark-gfm（答案含表格，需 GFM）
- [x] api/types.ts 追加 ToolTrace / ChatIn / ChatOut；client.ts runChat（180s 超时）；hooks.ts useChat（mutation）
  - [**types.ts**](./frontend/src/api/types.ts)
  - [**client.ts**](./frontend/src/api/client.ts)
  - [**hooks.ts**](./frontend/src/api/hooks.ts)
- [x] pages/Chat/index.tsx：问题输入（Ctrl+Enter 发送）+ 示例问题 + Markdown 简报 + 工具轨迹折叠（状态/参数/摘要/耗时）+ 模型与口径标签 + 503 配置引导
  - [**Chat/index.tsx**](./frontend/src/pages/Chat/index.tsx)
- [x] index.css 追加 .md-body 样式（表格/代码块/引用）
  - [**index.css**](./frontend/src/index.css)
- [x] routes.tsx 注册 /chat；AppLayout 新增「智能」组 → AI 问答
  - [**routes.tsx**](./frontend/src/routes.tsx)
  - [**AppLayout.tsx**](./frontend/src/layouts/AppLayout.tsx)
- [x] tsc -b + vite build 零错误（echarts 大 chunk 警告为既有现象）
- [x] 启动前后端冒烟：SPA /chat 200；经 Vite 代理 POST /api/chat 200（deepseek-chat，17.1s，get_market_overview 首算 12.2s，答案含 Markdown 表格）

## 15. S2-E 联调收尾（回测/筛选问答 + 文档同步）

- [x] 冒烟：双均线回测问答（run_backtest，600519 5/20，100 万）——规划参数准确（fast=5 / slow=20 / initial_cash=1000000），工具 258ms，指标与 S1-D 一致（累计 231.75% / 年化 11.00% / 回撤 -51.66% / 88 轮），答案带数据口径
- [x] 冒烟：条件筛选问答（screen_stocks）发现并修复字段名臆造：规划器生成 `turnover_rate`（实际为 `turnover`），工具正确拒绝并如实报错；修复方式——工具描述注入合法字段清单 + 规划提示词补字段约束规则；重测通过（close>ma60 且 turnover>2%，命中 630 只 / 全市场 5577 只，按换手率降序取前 10，16.3s）
  - [**tools.py**](./backend/src/agent/tools.py)
  - [**prompts.py**](./backend/src/agent/langgraph_impl/prompts.py)
  - [**test_agent_tools.py**](./backend/tests/test_agent_tools.py)
- [x] README 同步到 S2：技术栈补 LangGraph / DeepSeek；新增「配置 AI 问答 Key」步骤（.env.example 模板 + 配置项表 + 503 说明）；访问验收表补 /screener /backtest /chat；模块表补 analytics / agent；里程碑 M2 / V1 / M3 勾选
  - [**README.md**](./README.md)
- [x] PLAN.md 11.1 阶段状态更新（V1 / V2 已完成，V3 后移）
  - [**PLAN.md**](./PLAN.md)
- [x] pytest 全量通过（64 passed，含新增字段清单断言）
