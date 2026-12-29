RATES = {
    "AT": 0.20,
    "DE": 0.19,
    "CH": 0.081,
    "LI": 0.081,
}


def vat_apply(row):
    rate = RATES[row["bill_country"]]
    row["vat_amount"] = round(row["net_amount"] * rate, 2)
    return row
