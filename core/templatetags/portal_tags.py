from decimal import Decimal, InvalidOperation

from django import template
from django.conf import settings

register = template.Library()


@register.filter
def money(value):
    """Format a number as currency, e.g. $1,234.50."""
    try:
        amount = Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        return ""
    return f"{settings.CURRENCY_SYMBOL}{amount:,.2f}"


@register.filter
def stars(value):
    """Render a numeric rating as ★★★★☆."""
    try:
        count = int(round(float(value)))
    except (TypeError, ValueError):
        count = 0
    count = max(0, min(5, count))
    return "★" * count + "☆" * (5 - count)


@register.filter
def status_badge(status):
    """Map a status string to a Bootstrap badge colour class."""
    return {
        "pending": "warning text-dark",
        "confirmed": "success",
        "cancelled": "secondary",
        "approved": "success",
        "rejected": "danger",
    }.get(status, "secondary")
