"""Exact log IDs and immutable relative weights for standard speed."""

from typing import NamedTuple


class Weights(NamedTuple):
    cache: float
    output: float

    def tokens(self, uncached, cached, output):
        return uncached + self.cache * cached + self.output * output


# Keep legacy imports independent of future changes to the CLI default.
V1_MODEL = "gpt-6.3-astra"
DEFAULT_MODEL = "gpt-6.3-astra"
# Standard credit ratios, see METHODS.md. Never infer a new model from its name.
MODELS = {
    "gpt-6.3-astra": Weights(0.05, 5),
    "gpt-6.2-astra": Weights(0.05, 5),
}


def model_of(rows):
    models = {r.model for r in rows}
    if len(models) != 1 or not models.issubset(MODELS):
        raise ValueError("Expected observations for exactly one supported model")
    return models.pop()
