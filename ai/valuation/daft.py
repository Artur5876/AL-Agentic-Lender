"""Clean a public Daft.ie listings export into the columns the valuation model trains on."""
import argparse
import re
from pathlib import Path

import numpy as np
import pandas as pd

from valuation.schema import BERS, COUNTIES

DATA_DIR = Path(__file__).parent / "data"
DEFAULT_RAW = DATA_DIR / "raw" / "daft-2024.csv"
LISTINGS_PATH = DATA_DIR / "listings.csv"

# Our column -> column in the raw export. Fill in after looking at the file.
# If there is no county column, point "county" at the address column.
COLUMNS = {
    "price": "Price",
    "county": "County",
    "floorAreaM2": "Floor Area (m2)",
    "bedrooms": "Number of Bedrooms",
    "propertyType": "Property Type",
    "ber": "BER Rating",
}

SQFT_TO_M2 = 0.092903
PRICE_RANGE = (50_000, 3_000_000)
AREA_RANGE = (25, 600)
BEDROOM_RANGE = (1, 8)
OUTPUT = ["county", "floorAreaM2", "bedrooms", "propertyType", "ber", "price"]

COUNTY_RE = re.compile(r"\b(" + "|".join(COUNTIES) + r")\b", re.IGNORECASE)
CANONICAL_COUNTY = {c.lower(): c for c in COUNTIES}

TYPE_RULES = [
    ("bungalow", "bungalow"),
    ("semi", "semi_detached"),
    ("terrace", "terraced"),
    ("townhouse", "terraced"),
    ("detached", "detached"),
    ("apartment", "apartment"),
    ("flat", "apartment"),
    ("duplex", "apartment"),
    ("studio", "apartment"),
    ("penthouse", "apartment"),
]


def parse_price(value) -> float:
    if pd.isna(value):
        return np.nan
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().lower()
    if text.startswith("from"):  # starting price of a new-homes scheme, not this home's price
        return np.nan
    numbers = re.findall(r"\d[\d,]*", text)
    if len(numbers) != 1:
        return np.nan
    return float(numbers[0].replace(",", ""))


def parse_area(value) -> float:
    if pd.isna(value):
        return np.nan
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).lower()
    match = re.search(r"\d[\d,]*\.?\d*", text)
    if not match:
        return np.nan
    area = float(match.group().replace(",", ""))
    if "ft" in text:
        area *= SQFT_TO_M2
    return area


def parse_bedrooms(value) -> float:
    """'3' -> 3, '2,' -> 2. Anything else -> NaN."""
    if pd.isna(value):
        return np.nan
    match = re.fullmatch(r"\s*(\d+)\s*,?\s*", str(value))
    return float(match.group(1)) if match else np.nan


def parse_county(value) -> str | None:
    if pd.isna(value):
        return None
    matches = COUNTY_RE.findall(str(value))
    return CANONICAL_COUNTY[matches[-1].lower()] if matches else None  # county comes last in an address


def parse_type(value) -> str | None:
    if pd.isna(value):
        return None
    text = str(value).lower()
    for needle, ptype in TYPE_RULES:
        if needle in text:
            return ptype
    return None


def parse_ber(value) -> str | None:
    if pd.isna(value):
        return None
    text = str(value).upper().replace("BER", "").strip()
    return text if text in BERS else None


def clean(raw: pd.DataFrame) -> pd.DataFrame:
    df = pd.DataFrame({
        "county": raw[COLUMNS["county"]].map(parse_county),
        "floorAreaM2": raw[COLUMNS["floorAreaM2"]].map(parse_area),
        "bedrooms": raw[COLUMNS["bedrooms"]].map(parse_bedrooms),
        "propertyType": raw[COLUMNS["propertyType"]].map(parse_type),
        "ber": raw[COLUMNS["ber"]].map(parse_ber),
        "price": raw[COLUMNS["price"]].map(parse_price),
    })
    df = df.dropna()
    df = df[df["price"].between(*PRICE_RANGE)
            & df["floorAreaM2"].between(*AREA_RANGE)
            & df["bedrooms"].between(*BEDROOM_RANGE)]
    df = df.drop_duplicates()
    df["bedrooms"] = df["bedrooms"].astype(int)
    df["floorAreaM2"] = df["floorAreaM2"].round(1)
    df["price"] = df["price"].round(-3)
    return df[OUTPUT].reset_index(drop=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", nargs="?", type=Path, default=DEFAULT_RAW)
    args = parser.parse_args()

    raw = pd.read_csv(args.raw)
    listings = clean(raw)
    listings.to_csv(LISTINGS_PATH, index=False)

    print(f"raw rows {len(raw)}, kept {len(listings)} ({len(listings) / len(raw):.0%})")
    print(f"counties covered: {listings['county'].nunique()} of {len(COUNTIES)}")
    print(listings.groupby("propertyType")["price"].median().round(-3).to_string())
    print(f"saved to {LISTINGS_PATH}")


if __name__ == "__main__":
    main()