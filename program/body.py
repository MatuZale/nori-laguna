"""Inherited morphology and its effects on locomotion in the weather aquarium."""

BODY_TRAITS = ("body_depth", "fin_span")
FOUNDER_FINS = {"nori": (0.25, 0.39), "figa": (0.89, 0.92), "mango": (0.57, 0.48)}
# Pigment, length, tail, markings, body depth and dorsal fin height of the five other founders.
FOUNDER_FORMS = (
    (0.53, 0.75, 0.43, 0.14, 0.19, 0.23),
    (0.12, 0.39, 0.68, 0.41, 0.93, 0.94),
    (0.04, 0.51, 0.90, 0.83, 0.60, 0.66),
    (0.42, 0.81, 0.32, 0.64, 0.29, 0.31),
    (0.78, 0.49, 0.88, 0.61, 0.71, 0.85),
)


def complete_traits(traits):
    """Derive missing loci from the original hereditary traits, without drawing random numbers."""
    depth = 0.52 + 0.87 * (traits["tail"] - .5) - 0.79 * (traits["length"] - .5) + .25 * (traits["pattern"] - .5)
    span = 0.14 + 0.86 * traits["tail"] + 0.25 * (traits["pattern"] - .5)
    traits.setdefault("body_depth", min(.96, max(.04, depth)))
    traits.setdefault("fin_span", min(.96, max(.04, span)))
    return traits


def agility(traits):
    offset = .31 * (traits["body_depth"] - .5) + .38 * (traits["fin_span"] - .5) - .21 * (traits["length"] - .5)
    return .5 + offset / .90


def swim_factors(traits):
    """Return max angular speed in radians/s, relative cruise speed and relative drag."""
    length = traits["length"] - .5
    depth = traits["body_depth"] - .5
    fin = traits["fin_span"] - .5
    tail = traits["tail"] - .5
    turn = 3.8 * (1 + .90 * (agility(traits) - .5))
    cruise = 1 + .22 * length - .26 * depth + .16 * tail
    drag = 1 + .40 * depth + .18 * fin - .17 * length
    return turn, cruise, drag


def snout_reach(fish):
    growth = .54 + .46 * min(1.0, fish["age"] / 32)
    return 20.6 * (.82 + .44 * fish["traits"]["length"]) * growth
