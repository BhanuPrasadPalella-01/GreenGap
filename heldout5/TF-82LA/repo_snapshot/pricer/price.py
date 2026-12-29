LINES = (1, 2, 3)


def line_factors(parcels: list[dict]) -> dict[int, float]:
    """Mean weight per sorting line, used to scale volumetric prices."""
    out = {}
    for line in LINES:
        group = [p for p in parcels if p["line"] == line]
        out[line] = sum(p["grams"] for p in group) / len(group)
    return out
