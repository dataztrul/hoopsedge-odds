"""One snapshot: Pinnacle (moneyline, main spread, main total) and Kambi prices; only changed prices are written.
Polymarket moneyline quotes for European basketball are added at most every 30 minutes (hoopsedge/polymarket.py)."""
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hoopsedge import kambi, pinnacle  # noqa: E402

now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
p = pinnacle.snapshot(now)
k = kambi.snapshot(now)
try:   # never let the extra source stop the Pinnacle/Kambi log
    from hoopsedge import polymarket
    pm = polymarket.snapshot(now)
except Exception as e:  # noqa: BLE001
    pm = {"error": str(e)[:120]}
print(f"{now:%Y-%m-%d %H:%M} pinnacle matchups={p['matchups']} prices={p['prices']} changed={p['changed']} "
      f"kambi={ {x: v for x, v in k.items() if x != 'rows'} } polymarket={pm}")
