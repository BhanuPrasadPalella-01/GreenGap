from decimal import Decimal


def lines(rows, rates):
    for row in rows:
        duty = Decimal(row["value_eur"]) * rates[row["hs_code"]]
        if not duty:
            continue
        yield {"declaration": row["declaration"], "hs_code": row["hs_code"], "duty_eur": duty}
