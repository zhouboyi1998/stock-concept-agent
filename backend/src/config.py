"""全局配置：路径、数据范围与请求参数。"""
import os
from pathlib import Path

# ---- 网络：国内财经数据源强制直连，绕过系统代理 ----
# 本机若开启了系统代理（如 127.0.0.1:10808），requests 默认会带上代理，
# 而东财/新浪等国内站点经代理访问会失败或极慢，因此统一加入 NO_PROXY。
NO_PROXY_DOMAINS = ",".join([
    "eastmoney.com", "sina.com.cn", "sina.cn", "10jqka.com.cn",
    "hexun.com", "cninfo.com.cn", "sse.com.cn", "szse.cn", "bse.cn",
    "csindex.com.cn", "legulegu.com", "163.com", "qq.com", "gtimg.cn",
    "baidu.com", "jisilu.cn", "localhost", "127.0.0.1",
])
for _k in ("NO_PROXY", "no_proxy"):
    _old = os.environ.get(_k, "")
    os.environ[_k] = f"{_old},{NO_PROXY_DOMAINS}" if _old else NO_PROXY_DOMAINS

# ---- 路径 ----
BASE_DIR = Path(__file__).resolve().parent.parent

# ---- .env 加载（可选）：Key 等敏感配置只走环境变量，不入仓库 ----
try:
    from dotenv import load_dotenv

    load_dotenv(BASE_DIR / ".env")  # 不覆盖已存在的环境变量
except ImportError:  # dotenv 未安装时仅使用系统环境变量
    pass
DATA_DIR = BASE_DIR / "data"
STOCK_DAILY_DIR = DATA_DIR / "stock_daily"   # 每只股票一个 parquet 文件
LOG_DIR = BASE_DIR / "logs"
SNAPSHOT_FILE = DATA_DIR / "stock_snapshot.parquet"
STOCK_LIST_FILE = DATA_DIR / "stock_list.parquet"
CALENDAR_FILE = DATA_DIR / "trade_calendar.parquet"

for _d in (DATA_DIR, STOCK_DAILY_DIR, LOG_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# ---- 数据范围 ----
# 全量初始化时的历史起点（2015 年足以覆盖一轮完整牛熊）
HISTORY_START = "20150101"

# ---- 请求控制 ----
REQUEST_INTERVAL = 0.3   # 两次请求之间的最小间隔（秒），防封禁
MAX_RETRIES = 3          # 单个接口最大重试次数
MAX_WORKERS = 4          # 并发线程数（配合限频器，实际 QPS 受 REQUEST_INTERVAL 控制）
REQUEST_TIMEOUT = 30     # 单请求超时（秒），akshare 内部 requests 使用

# ---- Agent / LLM（S2）：OpenAI 兼容接口，Key 仅从环境变量或 backend/.env 读取 ----
AGENT_LLM_API_KEY = os.environ.get("AGENT_LLM_API_KEY", "")
AGENT_LLM_BASE_URL = os.environ.get("AGENT_LLM_BASE_URL", "https://api.deepseek.com/v1")
AGENT_LLM_MODEL = os.environ.get("AGENT_LLM_MODEL", "deepseek-chat")
AGENT_MAX_STEPS = int(os.environ.get("AGENT_MAX_STEPS", "8"))  # 工具循环最大轮数


def llm_configured() -> bool:
    """是否已配置 LLM Key（未配置时 /api/chat 返回 503 降级提示）。"""
    return bool(AGENT_LLM_API_KEY.strip())
