"""健康检查与数据体检接口（薄路由）。"""
from datetime import datetime

from fastapi import APIRouter

from src.api.schemas import DataHealthOut, HealthOut
from src.storage import query

router = APIRouter(prefix="/api/health", tags=["health"])


@router.get("", response_model=HealthOut, summary="服务健康检查")
def health() -> HealthOut:
    return HealthOut(status="ok", server_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))


@router.get("/data", response_model=DataHealthOut, summary="数据体检")
def data_health() -> DataHealthOut:
    return DataHealthOut(**query.data_health())
