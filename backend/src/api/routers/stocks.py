"""个股接口：搜索与日线（薄路由）。"""
from fastapi import APIRouter, HTTPException, Query

from src.api.schemas import SearchOut, StockDailyOut
from src.storage import query

router = APIRouter(prefix="/api/stocks", tags=["stocks"])


@router.get("/search", response_model=SearchOut, summary="按代码/名称搜索股票")
def search(
    q: str = Query("", description="代码或名称关键字"),
    limit: int = Query(20, ge=1, le=100, description="返回条数上限"),
) -> SearchOut:
    return SearchOut(items=query.stock_search(q, limit))


@router.get("/{code}/daily", response_model=StockDailyOut, summary="个股日线（含均线，不复权）")
def daily(
    code: str,
    start: str | None = Query(None, description="起始日期 YYYY-MM-DD"),
    end: str | None = Query(None, description="结束日期 YYYY-MM-DD"),
) -> StockDailyOut:
    try:
        data = query.stock_daily(code, start, end)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if data is None:
        raise HTTPException(status_code=404, detail=f"本地无 {code} 的日线数据，请先运行 update")
    return StockDailyOut(**data)
