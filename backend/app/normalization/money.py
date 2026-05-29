from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re


TWOPLACES = Decimal("0.01")


def parse_money(value: object) -> Decimal | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "null", "-", "--"}:
        return None

    negative = False
    if text.startswith("(") and text.endswith(")"):
        negative = True
        text = text[1:-1]

    text = text.replace("$", "").replace(",", "").strip()
    text = re.sub(r"[^0-9.\-]", "", text)
    if text in {"", ".", "-", "-."}:
        return None

    try:
        amount = Decimal(text)
    except InvalidOperation:
        return None
    if negative:
        amount = -amount
    return round_money(amount)


def round_money(value: Decimal | int | float | str | None) -> Decimal | None:
    if value is None:
        return None
    try:
        decimal_value = Decimal(str(value))
    except InvalidOperation:
        return None
    return decimal_value.quantize(TWOPLACES, rounding=ROUND_HALF_UP)


def money_difference(left: Decimal | None, right: Decimal | None) -> Decimal:
    return round_money((left or Decimal("0")) - (right or Decimal("0"))) or Decimal("0.00")


def decimal_to_float(value: Decimal | None) -> float | None:
    if value is None:
        return None
    return float(round_money(value) or value)
