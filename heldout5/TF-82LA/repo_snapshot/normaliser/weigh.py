def normalise(reading):
    grams = reading.get("gross_weight_g")
    if grams is None:
        return None  # counted as no_weight
    return {"parcel": reading["parcel"], "line": reading["line"],
            "grams": grams, "volume_cm3": reading["volume_cm3"]}
