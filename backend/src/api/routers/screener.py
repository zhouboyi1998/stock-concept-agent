"""选股筛选接口：字段目录与条件筛选（薄路由）。"""
from fastapi import APIRouter, HTTPException

from src.analytics import screeners
from src.api.schemas import FieldsOut, ScreenIn, ScreenOut

router = APIRouter(prefix="/api/screener", tags=["screener"])


@router.get("/fields", response_model=FieldsOut, summary="可用筛选字段与操作符")
def fields() -> FieldsOut:
    return FieldsOut(**screeners.field_catalog())


@router.post("/screen", response_model=ScreenOut, summary="按条件 DSL 筛选股票（条件间 AND）")
def screen(payload: ScreenIn) -> ScreenOut:
    try:
        data = screeners.screen(
            conditions=[c.model_dump() for c in payload.conditions],
            order_by=[o.model_dump() for o in payload.order_by] if payload.order_by else None,
            limit=payload.limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ScreenOut(**data)
