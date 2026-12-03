"""CLI 入口。

用法:
    python main.py update                  # 增量更新（日历 + 股票列表 + 日线）
    python main.py update --mode init      # 全量初始化历史日线（首次运行用这个）
    python main.py update --limit 10       # 只更新前 10 只（调试用）
    python main.py snapshot                # 更新全市场实时快照
    python main.py status                  # 查看本地数据概况
    python main.py inspect 000001          # 查看单只股票数据（加 --csv 导出 Excel 可读文件）
    python main.py api                     # 启动 FastAPI 服务（默认 http://127.0.0.1:8000）
"""
import argparse
import sys

from loguru import logger

from src.config import LOG_DIR, MAX_WORKERS
from src.pipeline.update import (
    show_status,
    show_stock,
    update_calendar,
    update_daily_bars,
    update_snapshot,
    update_stock_list,
)


def setup_logging() -> None:
    logger.remove()
    logger.add(sys.stdout, level="INFO", format="<green>{time:HH:mm:ss}</green> | <level>{level: <7}</level> | {message}")
    logger.add(LOG_DIR / "app.log", rotation="10 MB", retention=5, level="DEBUG", encoding="utf-8")


def cmd_update(args: argparse.Namespace) -> None:
    update_calendar()
    if not args.skip_list:
        update_stock_list()
    update_daily_bars(init=(args.mode == "init"), limit=args.limit, workers=args.workers)


def cmd_api(args: argparse.Namespace) -> None:
    """启动 FastAPI 服务（uvicorn）。"""
    import uvicorn

    uvicorn.run("src.api.app:app", host=args.host, port=args.port, reload=args.reload)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="A股数据管道")
    sub = parser.add_subparsers(dest="command", required=True)

    p_update = sub.add_parser("update", help="更新日线数据")
    p_update.add_argument("--mode", choices=["incremental", "init"], default="incremental",
                          help="incremental=增量更新(默认), init=全量初始化历史")
    p_update.add_argument("--limit", type=int, default=None, help="只处理前 N 只股票（调试）")
    p_update.add_argument("--workers", type=int, default=MAX_WORKERS, help=f"并发线程数，默认 {MAX_WORKERS}")
    p_update.add_argument("--skip-list", action="store_true", help="跳过股票列表更新，复用本地列表")

    sub.add_parser("snapshot", help="更新全市场实时快照")
    sub.add_parser("status", help="查看本地数据概况")

    p_inspect = sub.add_parser("inspect", help="查看单只股票本地日线数据")
    p_inspect.add_argument("code", help="股票代码，如 000001；多只用逗号分隔，如 000001,600519")
    p_inspect.add_argument("--rows", type=int, default=10, help="显示最近 N 行，默认 10")
    p_inspect.add_argument("--csv", action="store_true", help="导出完整历史为 CSV 到 data/exports/（Excel 可打开）")

    p_api = sub.add_parser("api", help="启动 FastAPI 服务（前端可视化后端）")
    p_api.add_argument("--host", default="127.0.0.1", help="监听地址，默认 127.0.0.1")
    p_api.add_argument("--port", type=int, default=8000, help="端口，默认 8000")
    p_api.add_argument("--reload", action="store_true", help="代码热重载（开发用）")
    return parser


def main() -> None:
    setup_logging()
    args = build_parser().parse_args()
    if args.command == "status":
        show_status()
    elif args.command == "snapshot":
        update_snapshot()
    elif args.command == "update":
        cmd_update(args)
    elif args.command == "inspect":
        for code in args.code.split(","):
            show_stock(code.strip(), rows=args.rows, export=args.csv)
            print()
    elif args.command == "api":
        cmd_api(args)


if __name__ == "__main__":
    main()
