"""Exact log IDs and fixed relative token weights. See METHODS.md for sources."""

from typing import NamedTuple


class Weights(NamedTuple):
    # Keep ratios as integers. In particular, v1 uses (20u + c + 100o) / 20.
    input: int
    cache: int
    output: int

    def tokens(self, uncached, cached, output):
        return (self.input * uncached + self.cache * cached + self.output * output) / self.input


V1_MODEL = "gpt-6.3-astra"
V2_MODELS = (V1_MODEL, "gpt-6.2-astra")
DEFAULT_MODEL = V1_MODEL
ALL = "all"
# A description of the input size only. No subscription surcharge is assumed.
SHORT_LIMIT = 272_000
# Some clients omit the tier. Preserve that uncertainty in the public record.
SPEEDS = {"standard", "unrecorded", "fast", "priority", "ultrafast", "flex"}
STANDARD = {"standard", "unrecorded"}

# Derived from standard credit ratios. Never change a published weighting in place.
MODELS = {
    "gpt-6.3-astra": Weights(20, 1, 100),
    "gpt-6.2-astra": Weights(20, 1, 100),
    "gpt-6.2-sol": Weights(20, 1, 100),
    "gpt-6.1-sol": Weights(20, 1, 100),
    "gpt-6.1-terra": Weights(20, 1, 100),
    "gpt-6-astra": Weights(10, 1, 50),
    "gpt-6-sol": Weights(10, 1, 50),
    "gpt-6-luna": Weights(10, 1, 50),
}


def model_of(rows):
    models = {r.model for r in rows}
    if len(models) != 1 or not models.issubset(MODELS):
        raise ValueError("Expected observations for exactly one supported model")
    return models.pop()
