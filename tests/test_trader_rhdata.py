"""trader-rhdata: Robinhood bars -> offline chart files the scanner/entry read."""
import importlib.util
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("trader_rhbars", ROOT / "trader-rhdata/rhbars.py")
rb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rb)

T = ["14:30", "14:35", "14:40", "14:45", "14:50", "14:55", "15:00", "15:05"]
# real Robinhood AAL bars, Fri 2026-12-11 9:30-10:05 ET (shape verified live)
AAL = [("12.45", "12.485", "12.52", "12.26"), ("12.485", "12.60", "12.65", "12.45"),
       ("12.60", "12.5551", "12.605", "12.425"), ("12.55", "12.515", "12.585", "12.47"),
       ("12.515", "12.6118", "12.639", "12.515"), ("12.6199", "12.665", "12.70", "12.5901"),
       ("12.67", "12.685", "12.6999", "12.63"), ("12.685", "12.685", "12.70", "12.635")]


def resp(rows, interp_at=None):
    bars = [{"begins_at": "2026-12-11T%s:00Z" % T[i], "open_price": o, "close_price": c, "high_price": h,
             "low_price": l, "volume": 1000, "session": "reg"} for i, (o, c, h, l) in enumerate(rows)]
    if interp_at is not None:
        bars[interp_at]["interpolated"] = True
    return {"data": {"results": [{"symbol": "AAL", "interval": "5minute", "bounds": "regular", "bars": bars}]}}


def test_to_chart_layout():
    ch = rb.to_chart(resp(AAL)["data"]["results"][0], prev_close=12.4)["chart"]["result"][0]
    assert ch["meta"]["symbol"] == "AAL" and ch["meta"]["dataGranularity"] == "5m"
    assert ch["timestamp"][0] == 1796999400  # 2026-12-11T14:30:00Z
    assert ch["meta"]["regularMarketTime"] == ch["timestamp"][-1] + 300
    assert ch["indicators"]["quote"][0]["high"][1] == 12.65
    assert ch["meta"]["previousClose"] == 12.4


def test_interpolated_bars_dropped():
    ch = rb.to_chart(resp(AAL, interp_at=3)["data"]["results"][0])["chart"]["result"][0]
    assert len(ch["timestamp"]) == len(AAL) - 1


def test_scanner_finds_breakout_on_robinhood_bars(tmp_path):
    src = tmp_path / "rh.json"
    src.write_text(json.dumps(resp(AAL)))
    out = tmp_path / "bars"
    assert rb.main([str(src), "--out", str(out)]) == 0
    r = subprocess.run([sys.executable, "-I", str(ROOT / "trader-scanner/scan.py"), "orb",
                        "--offline", str(out), "--now", "2026-12-11 10:10", "--min-price", "1", "--no-write"],
                       capture_output=True, text=True, cwd=tmp_path)
    assert "AAL" in r.stdout and "range 12.26 to 12.65" in r.stdout, r.stdout + r.stderr
