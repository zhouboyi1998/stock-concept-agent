"""回测接口：双均线单股票回测（薄路由）。"""
from fastapi import APIRouter, HTTPException

from src.analytics import backtest
from src.api.schemas import BacktestIn, BacktestOut

router = APIRouter(prefix="/api/backtest", tags=["backtest"])


@router.post("/run", response_model=BacktestOut, summary="运行双均线回测（单股票·日频·全仓）")
def run(payload: BacktestIn) -> BacktestOut:
    try:
        data = backtest.run(
            code=payload.code,
            strategy=payload.strategy,
            fast=payload.fast,
            slow=payload.slow,
            start=payload.start,
            end=payload.end,
            initial_cash=payload.initial_cash,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return BacktestOut(**data)
