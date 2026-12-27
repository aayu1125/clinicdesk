import re

from django.core.exceptions import ValidationError

# Nepal mobile number: exactly 10 digits, starting with 97 or 98.
MOBILE_NUMBER = re.compile(r"9[78][0-9]{8}")


def normalise_phone(value):
    """Return a phone number as 10 digits, or raise ValidationError.

    Accepts "+977 984-1234567", "9841234567" and "984 123 4567".
    Everything else is refused.
    """
    cleaned = str(value).strip().replace(" ", "").replace("-", "")
    if cleaned.startswith("+977"):
        cleaned = cleaned[4:]
    if not MOBILE_NUMBER.fullmatch(cleaned):
        raise ValidationError(
            "Enter a 10 digit mobile number starting with 97 or 98.",
            code="invalid_phone",
        )
    return cleaned
