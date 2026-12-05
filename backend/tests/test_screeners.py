"""筛选器单测（S1-B）：monkeypatch 截面与指标计算，验证 DSL 执行逻辑与统计口径。"""
import pandas as pd
import pytest

from src.analytics import screeners


@pytest.fixture(autouse=True)
def _clean_cache():
    screeners._RESULT_CACHE.clear()
    yield
    screeners._RESULT_CACHE.clear()


@pytest.fixture
def fake(monkeypatch):
    """替换数据依赖：3 只股票截面 + 固定指标值，隔离真实 parquet 数据。"""
    snapshot = pd.DataFrame(
        {
            "code": ["000001", "000002", "000003"],
            "close": [10.0, 20.0, 30.0],
            "open": [9.5, 21.0, 29.0],
            "high": [10.5, 21.5, 31.0],
            "low": [9.0, 19.5, 28.0],
            "preclose": [9.8, 19.0, 29.5],
            "volume": [1e6, 2e6, 3e6],
            "amount": [1e8, 4e8, 9e8],
            "turnover": [1.0, 5.0, 9.0],
            "pct_chg": [1.0, -2.0, 3.0],
        }
    )
    ind_values = {
        "000001": {"ma5": 9.0, "rsi14": 50.0},
        "000002": {"ma5": 21.0, "rsi14": 65.0},
        "000003": {"ma5": 29.0, "rsi14": 75.0},
    }

    monkeypatch.setattr(screeners.market_query, "_latest_bar_date", lambda: "2026-12-03")
    monkeypatch.setattr(
        screeners.market_query,
        "_stock_names",
        lambda: {"000001": "平安银行", "000002": "万科A", "000003": "国农科技"},
    )
    monkeypatch.setattr(screeners, "_snapshot", lambda latest: snapshot.copy())
    monkeypatch.setattr(
        screeners,
        "_calc_many",
        lambda codes, fields: pd.DataFrame(
            [{"code": c, **{f: ind_values[c][f] for f in fields}} for c in codes]
        ),
    )
    return ind_values


def test_原始条件_统计与默认排序(fake):
    out = screeners.screen([{"field": "turnover", "op": ">", "value": 3}])
    assert out["universe"] == 3
    assert out["after_raw_filter"] == 2
    assert out["total"] == 2
    assert [i["code"] for i in out["items"]] == ["000003", "000002"]   # pct_chg 降序
    assert out["items"][0]["values"] == {}                              # 条件字段均在固定基础列
    assert out["cached"] is False


def test_指标条件(fake):
    out = screeners.screen([{"field": "rsi14", "op": "<", "value": 70}])
    assert out["after_raw_filter"] == 3          # 指标条件不能提前过滤
    assert out["total"] == 2
    assert {i["code"] for i in out["items"]} == {"000001", "000002"}
    assert out["items"][0]["values"]["rsi14"] is not None


def test_ref_字段比较(fake):
    out = screeners.screen([{"field": "close", "op": ">", "ref": "ma5"}])
    assert {i["code"] for i in out["items"]} == {"000001", "000003"}
    assert "ma5" in out["items"][0]["values"]


def test_between(fake):
    out = screeners.screen([{"field": "pct_chg", "op": "between", "value": [-2.0, 1.0]}])
    assert {i["code"] for i in out["items"]} == {"000001", "000002"}


def test_混合条件_排序与limit截断(fake):
    out = screeners.screen(
        [
            {"field": "turnover", "op": ">=", "value": 5},
            {"field": "rsi14", "op": "<", "value": 70},
        ],
        limit=1,
    )
    assert out["total"] == 1
    assert out["items"][0]["code"] == "000002"
    assert out["items"][0]["name"] == "万科A"


def test_缓存命中(fake):
    cond = [{"field": "turnover", "op": ">", "value": 3}]
    first = screeners.screen(cond)
    second = screeners.screen(cond)
    assert first["cached"] is False
    assert second["cached"] is True
    assert second["elapsed_ms"] == 0
    assert second["total"] == first["total"]


def test_跳过指标数据不足的股票(fake, monkeypatch):
    # 只有 000001 有指标数据，其余 2 只模拟预热不足/坏文件
    monkeypatch.setattr(
        screeners,
        "_calc_many",
        lambda codes, fields: pd.DataFrame([{"code": "000001", "rsi14": 50.0}]),
    )
    out = screeners.screen([{"field": "rsi14", "op": "<", "value": 70}])
    assert out["skipped"] == 2
    assert out["total"] == 1
    assert out["items"][0]["code"] == "000001"


def test_参数校验错误(fake):
    with pytest.raises(ValueError):
        screeners.screen([])
    with pytest.raises(ValueError):
        screeners.screen([{"field": "nope", "op": ">", "value": 1}])
    with pytest.raises(ValueError):
        screeners.screen([{"field": "close", "op": ">", "value": 1, "ref": "ma5"}])
    with pytest.raises(ValueError):
        screeners.screen([{"field": "close", "op": "between", "value": [1.0]}])
    with pytest.raises(ValueError):
        screeners.screen([{"field": "close", "op": "between", "value": [3.0, 1.0]}])
    with pytest.raises(ValueError):
        screeners.screen([{"field": "close", "op": ">", "value": 1}], limit=0)


def test_字段目录(fake):
    cat = screeners.field_catalog()
    names = {f["name"] for f in cat["fields"]}
    assert {"close", "turnover", "ma20", "rsi14", "volume_ratio"} <= names
    assert {"name": "rsi14", "cn": "RSI14", "kind": "indicator", "unit": ""} in cat["fields"]
    assert cat["latest_date"] == "2026-12-03"
    assert cat["default_limit"] == 50 and cat["max_limit"] == 200
    assert {o["op"] for o in cat["ops"]} == {">", ">=", "<", "<=", "between"}
