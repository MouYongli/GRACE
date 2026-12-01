"""Decision rules of the preregistration protocol (section 2) and the agreement statement between
the interval rule and the mixed-model test (section 7, "Disagreement").

Pure functions of numbers; no file is read here.

- `interval_verdict`: supported (the interval lies entirely on the predicted side of the
  threshold), contradicted (entirely on the other side), not supported (it contains the
  threshold; a bound equal to the threshold is not beyond it).
- `h1a_verdict`: supported only when the interval lies entirely above 0 and every conversation
  shows a positive difference; a difference of exactly 0 is not positive.
- `combine`: a hypothesis with several components (H2a: gold and extracted graphs; H2b: two
  citation-based strategies; H2c: two benchmarks) is supported only if every component is;
  otherwise the result counts against it.
- `agreement`: the registered cases of agreement and disagreement.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

from grace.eval.analysis.registered.mixed_model import ALPHA

SUPPORTED = "supported"
CONTRADICTED = "contradicted"
NOT_SUPPORTED = "not supported"
NOT_TESTED = "not tested"
COUNTS_AGAINST = "counts against"                       # not supported or contradicted
NOT_PROVIDED = "not provided"
NOT_EVALUATED = "not evaluated: an input is not provided"
BLOCKED = "withheld until the soundness miss is explained"
ERROR = "error"
H1A_LABEL_NOTE = ("The H1a cell of the protocol table says \"not supported\" for a setting in "
                  "which the lower bound is at or below 0 or the co-requirement fails. An "
                  "interval that lies entirely below 0 is labelled \"contradicted\" here, "
                  "under the general rule of section 2.")
ABOVE = "point estimate above the threshold"            # H2c on LoCoMo: no test
NOT_ABOVE = "point estimate at or below the threshold"


def interval_verdict(ci95: Sequence[float], direction: int, threshold: float = 0.0) -> str:
    """`direction` +1: the hypothesis predicts a value above the threshold; -1: below."""
    if direction not in (1, -1):
        raise ValueError("direction must be +1 or -1")
    low, high = ci95
    if not (math.isfinite(low) and math.isfinite(high) and low <= high):
        raise ValueError(f"not an interval: {ci95!r}")
    above, below = low > threshold, high < threshold
    if (above and direction == 1) or (below and direction == -1):
        return SUPPORTED
    if above or below:
        return CONTRADICTED
    return NOT_SUPPORTED


def point_outcome(value: float, threshold: float) -> str:
    """H2c on LoCoMo (8 clusters): read from the point estimate; it is not a test."""
    return ABOVE if value > threshold else NOT_ABOVE


def conversation_differences(rows: Mapping[str, Sequence[tuple[float, float]]]
                             ) -> dict[str, dict[str, Any]]:
    """Per conversation: mean value of the first system minus mean value of the second over the
    conversation's paired reads. `rows`: conversation -> (first, second) per read. The sign is
    taken from the correctly rounded sum of the stored values (`math.fsum`), so that a
    difference of exactly 0 is 0 and not a rounding residue."""
    out = {}
    for name in sorted(rows):
        pairs = rows[name]
        if not pairs:
            raise ValueError(f"{name}: no reads")
        total = math.fsum([a for a, _ in pairs] + [-b for _, b in pairs])
        out[name] = {"reads": len(pairs), "difference": total / len(pairs),
                     "positive": total > 0}
    return out


def co_requirement(differences: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """The second condition of H1a: every conversation shows a positive difference."""
    positive = sorted(c for c, v in differences.items() if v["positive"])
    zero = sorted(c for c, v in differences.items() if v["difference"] == 0 and not v["positive"])
    negative = sorted(set(differences) - set(positive) - set(zero))
    return {"conversations": len(differences), "positive": len(positive), "zero": len(zero),
            "negative": len(negative), "not_positive": sorted(zero + negative),
            "all_positive": bool(differences) and len(positive) == len(differences)}


def h1a_verdict(ci95: Sequence[float], requirement: Mapping[str, Any]) -> str:
    general = interval_verdict(ci95, 1)
    if general == SUPPORTED and not requirement["all_positive"]:
        return NOT_SUPPORTED
    return general


def combine(components: Mapping[str, str]) -> dict[str, Any]:
    """Verdict of a hypothesis from the verdicts of its components (name -> verdict).

    Protocol section 2: "H2a holds only if it holds on gold and on extracted graphs, and H2b
    only if it holds against both citation-based strategies"; for H2c the result that counts
    against it is "The lower bound of the interval is at or below 0.5 on LongMemEval-S, or the
    point estimate is at or below 0.5 on LoCoMo"; "\"Counts against\" in the table means not
    supported or contradicted."

    Supported exactly when every component is supported (LoCoMo in H2c: point estimate above
    one half). Otherwise "counts against"; the component verdicts are always stated. A
    component that is not tested, withheld, not provided or ended in an input error leaves the
    hypothesis without a verdict; when a component that was analysed already counts against,
    the note says that the hypothesis cannot be supported."""
    if not components:
        raise ValueError("no component")
    against = [name for name, v in components.items()
               if v in (NOT_SUPPORTED, CONTRADICTED, NOT_ABOVE)]
    states = set(components.values())
    out: dict[str, Any] = {"component_verdicts": dict(components)}
    if states <= {SUPPORTED, ABOVE}:
        out["verdict"] = SUPPORTED
    elif states <= {SUPPORTED, ABOVE, NOT_SUPPORTED, CONTRADICTED, NOT_ABOVE}:
        out["verdict"] = COUNTS_AGAINST
        out["description"] = "; ".join(f"{name}: {components[name]}" for name in against)
    else:
        out["verdict"] = (ERROR if ERROR in states else BLOCKED if BLOCKED in states else
                          NOT_TESTED if NOT_TESTED in states else NOT_EVALUATED)
        if against:
            out["note"] = "cannot be supported: " + "; ".join(
                f"component {name} counts against ({components[name]})" for name in against)
    return out


def agreement(verdict: str, test: Mapping[str, Any], direction: int) -> dict[str, Any]:
    """The statement of section 7. `test`: a result of `mixed_model_test`; `direction`: the
    predicted side of the estimate of mu (+1 above 0, -1 below 0)."""
    if verdict not in (SUPPORTED, CONTRADICTED, NOT_SUPPORTED):
        raise ValueError(f"no agreement statement for the verdict {verdict!r}")
    if not test["available"]:
        return {"status": "test not available", "disagreement": False,
                "statement": f"The test is not available: {test['reason']}. "
                             "This is not a disagreement."}
    significant = test["p"] < ALPHA
    predicted = test["mu"] * direction > 0
    other = test["mu"] * direction < 0
    side = ("on the predicted side" if predicted else
            "on the other side" if other else "exactly 0")
    described = (f"p = {test['p']:.3g} ({'<' if significant else '>='} {ALPHA}), "
                 f"estimate of mu {side}")
    if verdict == SUPPORTED:
        agrees = significant and predicted
    elif verdict == CONTRADICTED:
        agrees = significant and other
    else:
        agrees = not significant
    return {"status": "agrees" if agrees else "disagrees", "disagreement": not agrees,
            "statement": f"The test {'agrees' if agrees else 'disagrees'} with the verdict "
                         f"\"{verdict}\" of the interval rule: {described}."}
