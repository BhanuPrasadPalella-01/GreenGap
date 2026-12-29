import pandas as pd

TARIFF = "gs://nordpak-tariff-ref/hs_codes.parquet"


def build(lines: pd.DataFrame) -> pd.DataFrame:
    codes = pd.read_parquet(TARIFF)
    foreign = lines[lines["dest_country"] != "NO"]
    return foreign.merge(codes, on="hs_code", how="left")
