"""FastAPI 应用入口：组装路由与 CORS。

启动方式（backend/ 目录下）：
    python main.py api                 # 等价于 uvicorn src.api.app:app --port 8000
    python main.py api --reload        # 开发热重载
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.routers import backtest, chat, health, market, screener, stocks

app = FastAPI(
    title="A股量化分析 Agent API",
    version="0.4.0",
    description="S2：在 S1（三页 + 筛选 DSL + 双均线回测）之上新增自然语言问答 Agent。价格口径：不复权。",
)

# 前端 Vite 开发服务器（:5173）；生产环境经同源代理时可不下发 CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(market.router)
app.include_router(stocks.router)
app.include_router(health.router)
app.include_router(screener.router)
app.include_router(backtest.router)
app.include_router(chat.router)
