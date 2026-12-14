"""trader-pricecheck: Robinhood vs Yahoo comparison."""
import importlib.util
import json
import pathlib

_PATH = pathlib.Path(__file__).resolve().parents[1] / "trader-pricecheck/pricecheck.py"
_spec = importlib.util.spec_from_file_location("trader_pricecheck", _PATH)
pc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pc)

# shape verified against a live get_equity_quotes response (2026-12-14)
RH = {"data": {"results": [
    {"symbol": "F", "quote": {"symbol": "F", "last_trade_price": "11.670000",
                              "venue_last_trade_time": "2026-12-11T20:59:59.979941825Z",
                              "has_traded": True, "state": "active"}},
    {"symbol": "KEY", "quote": {"symbol": "KEY", "last_trade_price": "17.920000",
                                "venue_last_trade_time": "2026-12-11T20:59:58.865667989Z",
                                "has_traded": True, "state": "active"}},
    {"symbol": "ZZZ", "quote": {"symbol": "ZZZ", "last_trade_price": "5.0", "state": "halted"}}]}}


def chart(price, ts=1765486800):  # 2025-12-11T21:00Z-ish; only the gap matters in tests
    return {"chart": {"result": [{"meta": {"regularMarketPrice": price, "regularMarketTime": ts}}]}}


def test_rh_parser_reads_nested_quote_and_nanoseconds():
    rh = pc.rh_prices(RH)
    assert rh["F"][0] == 11.67 and rh["F"][1].isoformat() == "2026-12-11T20:59:59.979941"
    assert rh["ZZZ"] == (None, None)  # not active -> no price


def test_compare_ok_and_flagged():
    rh = {"F": (11.67, None), "KEY": (17.92, None), "X": (10.0, None), "Y": (None, None)}
    yh = {"F": (11.67, None), "KEY": (17.91, None), "X": (10.2, None), "Y": (3.0, None)}
    rows = {r["symbol"]: r for r in pc.compare(rh, yh, 0.5)}
    assert rows["F"]["verdict"] == "OK" and rows["KEY"]["verdict"] == "OK"
    assert rows["X"]["verdict"] == "FLAGGED" and "differ" in rows["X"]["reason"]
    assert rows["Y"]["verdict"] == "FLAGGED"


def test_stale_quote_flagged():
    import datetime as dt
    t = dt.datetime(2026, 12, 15, 15, 20)
    rows = pc.compare({"F": (11.6, t)}, {"F": (11.6, t - dt.timedelta(minutes=40))}, 0.5)
    assert rows[0]["verdict"] == "FLAGGED" and "stale" in rows[0]["reason"]


def test_end_to_end_writes_prices_for_ok_only(tmp_path):
    rh_file = tmp_path / "rh.json"
    rh_file.write_text(json.dumps(RH))
    yahoo = tmp_path / "y.json"
    yahoo.write_text(json.dumps({"F": chart(11.67), "KEY": chart(18.5), "ZZZ": chart(5.0)}))
    prices, state = tmp_path / "prices.json", tmp_path / "pc.json"
    code = pc.main(["--rh", str(rh_file), "--yahoo-offline", str(yahoo), "--max-skew-min", "1e9",
                    "--prices-out", str(prices), "--state-out", str(state)])
    assert code == 1  # KEY gap and ZZZ halted are flagged
    p = json.loads(prices.read_text())
    assert p["prices"] == {"F": 11.67}
    assert set(json.loads(state.read_text())["flagged"]) == {"KEY", "ZZZ"}


def test_yahoo_optional_passes_missing_yahoo_but_not_a_gap():
    rh = {"F": (11.67, None), "X": (10.0, None)}
    yh = {"F": (None, None), "X": (10.2, None)}
    rows = {r["symbol"]: r for r in pc.compare(rh, yh, 0.5, yahoo_optional=True)}
    assert rows["F"]["verdict"] == "OK" and "not cross-checked" in rows["F"]["reason"]
    assert rows["X"]["verdict"] == "FLAGGED"
