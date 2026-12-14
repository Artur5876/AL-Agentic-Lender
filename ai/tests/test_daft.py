import pandas as pd

from valuation import daft
from valuation.schema import BERS, COUNTIES, PROPERTY_TYPES

LISTING = {"price": "€350,000", "county": "Co. Cork", "floorAreaM2": "110 m²",
           "bedrooms": 3, "propertyType": "Semi-Detached House", "ber": "BER B2"}


def raw(**overrides):
    """One raw row, with the export's column names taken from daft.COLUMNS."""
    row = {**LISTING, **overrides}
    return pd.DataFrame([{daft.COLUMNS[ours]: value for ours, value in row.items()}])


def test_parses_a_normal_listing():
    out = daft.clean(raw())
    assert out.iloc[0].to_dict() == {"county": "Cork", "floorAreaM2": 110.0, "bedrooms": 3,
                                     "propertyType": "semi_detached", "ber": "B2", "price": 350000.0}


def test_square_feet_become_square_metres():
    assert daft.parse_area("1,200 sq ft") == 1200 * daft.SQFT_TO_M2


def test_county_from_address():
    assert daft.parse_county("12 Main St, Navan, Co. Meath") == "Meath"
    assert daft.parse_county("Mullingar, Co. Westmeath") == "Westmeath"
    assert daft.parse_county("Rathmines, Dublin 6") == "Dublin"
    assert daft.parse_county("Belfast") is None
    assert daft.parse_county("Fermanagh") is None


def test_semi_detached_is_not_detached():
    assert daft.parse_type("Semi-Detached House") == "semi_detached"
    assert daft.parse_type("Detached House") == "detached"
    assert daft.parse_type("End of Terrace") == "terraced"
    assert daft.parse_type("Semi-D") == "semi_detached"
    assert daft.parse_type("Site") is None


def test_price_text():
    assert daft.parse_price("AMV: €1,250,000") == 1_250_000
    assert pd.isna(daft.parse_price("€300,000 - €350,000"))
    assert pd.isna(daft.parse_price("Price on Application"))
    assert pd.isna(daft.parse_price("From 420000"))


def test_bedrooms_text():
    assert daft.parse_bedrooms("2,") == 2
    assert daft.parse_bedrooms(4) == 4
    assert pd.isna(daft.parse_bedrooms("two"))


def test_ber_text():
    assert daft.parse_ber("A2") == "A2"
    assert daft.parse_ber("ber c1") == "C1"
    assert daft.parse_ber("SI_666") is None
    assert daft.parse_ber("Exempt") is None
    assert daft.parse_ber("BER_PENDING") is None
    assert daft.parse_ber("A2A3") is None


def test_drops_what_the_model_cannot_use():
    assert daft.clean(raw(price="Price on Application")).empty
    assert daft.clean(raw(ber="SI_666")).empty
    assert daft.clean(raw(price="€9,000,000")).empty
    assert daft.clean(raw(floorAreaM2="5 m²")).empty
    assert daft.clean(raw(county="Belfast")).empty


def test_duplicates_are_dropped():
    assert len(daft.clean(pd.concat([raw(), raw()]))) == 1


def test_committed_listings_match_the_api():
    listings = pd.read_csv(daft.LISTINGS_PATH)
    assert list(listings.columns) == daft.OUTPUT
    assert not listings.isna().any().any()
    assert set(listings["county"]) <= set(COUNTIES)
    assert set(listings["propertyType"]) <= set(PROPERTY_TYPES)
    assert set(listings["ber"]) <= set(BERS)
    assert listings["floorAreaM2"].between(*daft.AREA_RANGE).all()
    assert listings["bedrooms"].between(*daft.BEDROOM_RANGE).all()
    assert listings["price"].between(*daft.PRICE_RANGE).all()
