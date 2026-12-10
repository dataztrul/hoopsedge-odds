"""Polymarket moneyline quotes for European basketball (public Gamma API, no key).

Polymarket lists most European leagues (EuroLeague, EuroCup, ABA, LKL, VTB, Pro A/B, Serie A/A2, ACB, ...) about
six days before the game, earlier than Pinnacle. Liquidity is thin and the bid-ask is wide, so this is logged to
find out (a) whether the ask is ever better than Pinnacle's price on the side we want and (b) whether the mid says
anything about where Pinnacle will open or move. One request per league series, at most every EVERY_MIN minutes;
only quotes that changed are written to data/polymarket/<date>.csv.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import time
import urllib.request

from .util import DATA

API = "https://gamma-api.polymarket.com"
EVERY_MIN = 30
COLS = ["ts", "sport", "event_id", "market_id", "start", "team_1", "team_2", "bid_1", "ask_1", "price_1", "liquidity", "volume"]
# leagues outside Europe (and national-team qualifiers) that share the "bk" prefix
SKIP = {"bkjpn", "bkarg", "bknbl", "bkcba", "bkkbl", "bkbsn", "bkcebl", "bkvensl", "bknznbl", "bkligarg", "bknbb", "bkmex", "bkibl",
        "bkfibaqaf", "bkfibaqam", "bkfibaqas", "bkfibaw", "bkkaz", "bkkz2", "bklnbp"}
STATE = DATA / "state" / "polymarket_last.json"


def _get(url: str, pause: float = 0.0):
    """Plain GET (the API answers 406 to the Accept header util.get sends). None on any failure."""
    for attempt in range(2):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=25) as r:
                body = r.read()
            if pause:
                time.sleep(pause)
            return json.loads(body)
        except Exception:  # noqa: BLE001
            time.sleep(1.5)
    return None


def _series() -> dict[str, str]:
    s = _get(f"{API}/sports") or []
    return {x["sport"]: str(x["series"]) for x in s
            if (x.get("sport", "").startswith("bk") or x.get("sport") == "euroleague") and x.get("sport") not in SKIP and x.get("series")}


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _rows(sport: str, events, now: dt.datetime) -> list[dict]:
    out = []
    for e in events or []:
        for m in e.get("markets") or []:
            if (m.get("sportsMarketType") or "moneyline") != "moneyline" or m.get("closed"):
                continue
            try:
                teams = json.loads(m.get("outcomes") or "[]")
                prices = json.loads(m.get("outcomePrices") or "[]")
            except ValueError:
                continue
            start = m.get("gameStartTime") or e.get("startTime") or ""
            if len(teams) != 2 or not start:
                continue
            try:
                st = dt.datetime.fromisoformat(start.replace(" ", "T").replace("+00", "+00:00").replace("Z", "+00:00"))
            except ValueError:
                continue
            if st.tzinfo is None:
                st = st.replace(tzinfo=dt.timezone.utc)
            if st <= now:
                continue
            out.append(dict(ts=now.isoformat(), sport=sport, event_id=e.get("id"), market_id=m.get("id"), start=st.isoformat(),
                            team_1=teams[0], team_2=teams[1], bid_1=_f(m.get("bestBid")), ask_1=_f(m.get("bestAsk")),
                            price_1=_f(prices[0]) if prices else None, liquidity=_f(m.get("liquidity")), volume=_f(m.get("volume"))))
    return out


def snapshot(now: dt.datetime) -> dict:
    try:
        last = json.loads(STATE.read_text())
    except (OSError, ValueError):
        last = {}
    prev_ts = last.get("ts")
    if prev_ts and (now - dt.datetime.fromisoformat(prev_ts)).total_seconds() < EVERY_MIN * 60 - 30:
        return {"skipped": "recent"}
    quotes = last.get("quotes", {})
    rows, n_series = [], 0
    for sport, sid in _series().items():
        ev = _get(f"{API}/events?series_id={sid}&closed=false&limit=50&order=startDate&ascending=false", pause=0.15)
        if ev is None:
            continue
        n_series += 1
        rows += _rows(sport, ev, now)
    changed, seen = [], {}
    for r in rows:
        key = str(r["market_id"])
        sig = [r["bid_1"], r["ask_1"], r["price_1"]]
        seen[key] = sig
        if quotes.get(key) != sig:
            changed.append(r)
    if changed:
        f = DATA / "polymarket" / f"{now:%Y-%m-%d}.csv"
        f.parent.mkdir(parents=True, exist_ok=True)
        new = not f.exists()
        with f.open("a", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=COLS)
            if new:
                w.writeheader()
            w.writerows(changed)
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps({"ts": now.isoformat(), "quotes": seen}))
    return {"series": n_series, "markets": len(rows), "changed": len(changed)}
