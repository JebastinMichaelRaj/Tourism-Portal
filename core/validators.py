from django.core.validators import RegexValidator

phone_validator = RegexValidator(
    regex=r"^\+?[0-9][0-9\s\-]{6,19}$",
    message="Enter a valid phone number (digits, spaces and dashes; optional leading +).",
)
