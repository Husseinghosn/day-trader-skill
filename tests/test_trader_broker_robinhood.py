"""Robinhood mapping in the day-trader skill's trader-broker/ticket.py."""
import importlib.util
import pathlib

import pytest

_PATH = pathlib.Path(__file__).resolve().parents[1] / "trader-broker/ticket.py"
_spec = importlib.util.spec_from_file_location("trader_ticket", _PATH)
ticket = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ticket)

CFG = {"broker": "robinhood", "paper": False, "account_number": "000000000"}
BRACKET = {"symbol": "f", "side": "buy", "qty": "2", "type": "market", "time_in_force": "day",
           "order_class": "bracket", "take_profit_limit_price": "11.60",
           "stop_loss_stop_price": "10.50", "plan": {"entry": 11.0, "stop": 10.5}}


def test_bracket_becomes_entry_then_oco():
    calls = ticket.rh_calls(BRACKET, CFG, "2026-12-14")
    assert [c["tool"] for c in calls] == ["review_equity_order", "place_equity_order",
                                          "review_advanced_order", "place_advanced_order"]
    entry = calls[1]["input"]
    assert entry["symbol"] == "F" and entry["quantity"] == "2"
    assert entry["time_in_force"] == "gfd" and entry["account_number"] == "000000000"
    assert "take_profit_limit_price" not in entry  # legs never ride on the entry
    oco = calls[3]["input"]
    assert oco["side"] == "sell" and oco["stop_loss_stop_price"] == "10.50"
    assert oco["ref_id"] != entry["ref_id"]
    # regular hours only, and the OCO outlives a missed flatten run
    assert all(c["input"]["market_hours"] == "regular_hours" for c in calls)
    assert oco["time_in_force"] == "gtc"


def test_ref_id_is_stable_per_order_and_day():
    a = ticket.rh_calls(BRACKET, CFG, "2026-12-14")[1]["input"]["ref_id"]
    b = ticket.rh_calls(dict(BRACKET), CFG, "2026-12-14")[1]["input"]["ref_id"]
    c = ticket.rh_calls(BRACKET, CFG, "2026-12-15")[1]["input"]["ref_id"]
    d = ticket.rh_calls(dict(BRACKET, qty="3"), CFG, "2026-12-14")[1]["input"]["ref_id"]
    assert a == b and a != c and a != d


def test_plain_sell_has_no_oco_and_limit_maps():
    sell = {"symbol": "F", "side": "sell", "qty": "2", "type": "limit", "limit_price": 11.2,
            "time_in_force": "gtc"}
    calls = ticket.rh_calls(sell, CFG, "2026-12-14")
    assert len(calls) == 2
    assert calls[1]["input"]["type"] == "limit" and calls[1]["input"]["limit_price"] == "11.2"
    assert calls[1]["input"]["time_in_force"] == "gtc"


@pytest.mark.parametrize("bad", [{"type": "trailing_stop"}, {"time_in_force": "ioc"},
                                 {"extended_hours": True}])
def test_unsupported_orders_refused(bad):
    order = {"symbol": "F", "side": "buy", "qty": "1", "type": "market", "time_in_force": "day"}
    order.update(bad)
    with pytest.raises(ticket.TicketError):
        ticket.rh_calls(order, CFG, "2026-12-14")


def test_fingerprint_unchanged_by_broker_choice():
    # trader-risk matches verdicts by fingerprint; the Robinhood path must not alter it
    assert ticket.fingerprint(BRACKET) == ticket.fingerprint(dict(BRACKET))
    j = ticket.ticket_json(BRACKET, 1, CFG, None, {"orders": []}, "2026-12-14")
    assert j["tool"] == "place_equity_order" and j["ready"] is False


class _Args:
    index = 1
    reply = None


@pytest.mark.parametrize("cfg", [dict(CFG, live_orders=False), dict(CFG, live_orders=True, paper=True),
                                 {"broker": "alpaca", "paper": False, "live_orders": True}])
def test_standing_needs_robinhood_live_orders(monkeypatch, cfg):
    monkeypatch.setattr(ticket, "_load", lambda a: ([BRACKET], cfg, {}, {}, "2026-12-17", None))
    with pytest.raises(ticket.TicketError):
        ticket.cmd_standing(_Args())


def test_standing_records_owner_setting_not_a_user_reply(monkeypatch):
    cfg = dict(CFG, live_orders=True)
    seen = {}
    monkeypatch.setattr(ticket, "_load", lambda a: ([BRACKET], cfg, {}, {}, "2026-12-17", None))
    monkeypatch.setattr(ticket, "cmd_approve", lambda a, standing=False: seen.update(reply=a.reply, standing=standing) or 0)
    assert ticket.cmd_standing(_Args()) == 0
    assert seen == {"reply": ticket.STANDING_REPLY, "standing": True}
    assert "account owner" in ticket.STANDING_REPLY
