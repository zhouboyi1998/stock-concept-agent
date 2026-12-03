"""市场概览接口（薄路由：参数校验与序列化，业务在 storage/query）。"""
from fastapi import APIRouter

from src.api.schemas import MarketOverviewOut
from src.storage import query

router = APIRouter(prefix="/api/market", tags=["market"])


@router.get("/overview", response_model=MarketOverviewOut, summary="市场概览聚合")
def market_overview() -> MarketOverviewOut:
    return MarketOverviewOut(**query.market_overview())
