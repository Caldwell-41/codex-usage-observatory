"""Frozen Standard API list prices in US cents per million text tokens."""

from typing import NamedTuple

from .models import STANDARD


class Prices(NamedTuple):
    uncached: int
    cached: int
    output: int

    def cost(self, activity):
        return (
            self.uncached * activity["uncached"]
            + self.cached * activity["cached"]
            + self.output * activity["output"]
        )


# Each row is (short, long). Keep old snapshots intact. See METHODS.md for sources.
REFERENCE = "2026-12-19"
PRICE_CARDS = {
    "2026-12-19": {
        "gpt-6.3-astra": (Prices(800, 40, 4000), Prices(1600, 80, 6000)),
        "gpt-6.2-astra": (Prices(800, 40, 4000), Prices(1600, 80, 6000)),
        "gpt-6.2-sol": (Prices(200, 10, 1000), Prices(400, 20, 1500)),
        "gpt-6.1-sol": (Prices(200, 10, 1000), Prices(400, 20, 1500)),
        "gpt-6.1-terra": (Prices(100, 5, 500), Prices(200, 10, 750)),
        "gpt-6-astra": (Prices(1000, 100, 5000), Prices(2000, 200, 7500)),
        "gpt-6-sol": (Prices(200, 20, 1000), Prices(400, 40, 1500)),
        "gpt-6-luna": (Prices(10, 1, 50), Prices(20, 2, 75)),
    }
}


def api_per_point(model, tokens, points, reference=REFERENCE):
    """Return USD per point and the same comparison at short rates for every request."""
    prices = PRICE_CARDS[reference].get(model)
    if not prices or not points:
        return None, None
    short, long = prices
    actual = flat = 0
    for a in tokens:
        if (
            a["context"] not in ("short", "long")
            or a["speed"] not in STANDARD
            or a["writes"]
            or a["model"] != model
        ):
            # Dropping just this activity would still leave its points in the denominator.
            return None, None
        actual += (long if a["context"] == "long" else short).cost(a)
        flat += short.cost(a)
    divisor = points * 100_000_000
    return actual / divisor, flat / divisor
