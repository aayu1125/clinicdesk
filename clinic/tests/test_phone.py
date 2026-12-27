import pytest
from django.core.exceptions import ValidationError

from clinic.validators import normalise_phone


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("+977 984-1234567", "9841234567"),
        ("9841234567", "9841234567"),
        ("984 123 4567", "9841234567"),
        ("+9779741234567", "9741234567"),
        ("  984-123-4567  ", "9841234567"),
        ("98 41 23 45 67", "9841234567"),
    ],
)
def test_good_phone_numbers_are_normalised(raw, expected):
    assert normalise_phone(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "12345",
        "98412345678",
        "9641234567",
        "984123456a",
        "+977 1234567890",
        "0984123456",
        "+1 9841234567",
    ],
)
def test_bad_phone_numbers_are_refused(raw):
    with pytest.raises(ValidationError):
        normalise_phone(raw)
