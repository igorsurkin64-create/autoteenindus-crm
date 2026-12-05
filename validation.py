"""Strict input validation. Every value that reaches the database goes through here."""
from __future__ import annotations

import json
import math
import re
from datetime import date
from typing import Any, Iterable
from urllib.parse import urlparse


class ValidationError(ValueError):
    """Invalid user input. The message is safe to show to the user (Estonian)."""


MAX_MONEY = 100_000.0

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_PHONE_RE = re.compile(r"^[0-9+()\-\s]*$")
_VIN_RE = re.compile(r"^[A-Z0-9]*$")
# Control characters except \t \n \r.
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _reject_constant(name: str) -> Any:
    raise ValidationError("Vigane JSON (NaN/Infinity pole lubatud)")


def parse_json_body(raw: bytes) -> dict[str, Any]:
    try:
        data = json.loads(raw.decode("utf-8"), parse_constant=_reject_constant)
    except ValidationError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
        raise ValidationError("Vigane JSON") from None
    if not isinstance(data, dict):
        raise ValidationError("Oodati JSON-objekti")
    return data


def text(value: Any, label: str, *, max_len: int = 200, required: bool = False, multiline: bool = False) -> str:
    if value is None:
        value = ""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise ValidationError(f"{label}: vigane väärtus")
    cleaned = _CONTROL_RE.sub("", str(value)).strip()
    if not multiline:
        cleaned = " ".join(cleaned.split())
    if required and not cleaned:
        raise ValidationError(f"{label} on kohustuslik")
    if len(cleaned) > max_len:
        raise ValidationError(f"{label} on liiga pikk (max {max_len} märki)")
    return cleaned


def integer(value: Any, label: str, *, min_value: int, max_value: int, required: bool = False) -> int | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            raise ValidationError(f"{label} on kohustuslik")
        return None
    if isinstance(value, bool):
        raise ValidationError(f"{label}: vigane arv")
    try:
        if isinstance(value, float):
            if not value.is_integer():
                raise ValueError
            number = int(value)
        else:
            number = int(str(value).strip())
    except (TypeError, ValueError):
        raise ValidationError(f"{label}: vigane arv") from None
    if not min_value <= number <= max_value:
        raise ValidationError(f"{label}: lubatud vahemik {min_value}…{max_value}")
    return number


def money(value: Any, label: str, *, allow_negative: bool = False, default: float | None = 0.0) -> float:
    if value is None or (isinstance(value, str) and not value.strip()):
        if default is None:
            raise ValidationError(f"{label} on kohustuslik")
        return default
    if isinstance(value, bool):
        raise ValidationError(f"{label}: vigane summa")
    try:
        number = float(value.replace(",", ".")) if isinstance(value, str) else float(value)
    except (TypeError, ValueError):
        raise ValidationError(f"{label}: vigane summa") from None
    if not math.isfinite(number):
        raise ValidationError(f"{label}: vigane summa")
    number = round(number, 2)
    lowest = -MAX_MONEY if allow_negative else 0.0
    if not lowest <= number <= MAX_MONEY:
        raise ValidationError(f"{label}: lubatud vahemik {lowest:g}…{MAX_MONEY:g}")
    return number


def iso_date(value: Any, label: str, *, required: bool = True) -> str:
    cleaned = text(value, label, max_len=10, required=required)
    if not cleaned:
        return ""
    if not _DATE_RE.match(cleaned):
        raise ValidationError(f"{label}: vigane kuupäev")
    try:
        date.fromisoformat(cleaned)
    except ValueError:
        raise ValidationError(f"{label}: vigane kuupäev") from None
    return cleaned


def hhmm(value: Any, label: str, *, default: str = "09:00") -> str:
    cleaned = text(value, label, max_len=5)
    if not cleaned:
        return default
    if not _TIME_RE.match(cleaned):
        raise ValidationError(f"{label}: vigane kellaaeg")
    return cleaned


def choice(value: Any, allowed: Iterable[str], label: str) -> str:
    cleaned = text(value, label, max_len=40)
    if cleaned not in tuple(allowed):
        raise ValidationError(f"{label}: vigane valik")
    return cleaned


def http_url(value: Any, label: str, *, required: bool = False) -> str:
    cleaned = text(value, label, max_len=300, required=required)
    if not cleaned:
        return ""
    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValidationError(f"{label}: peab algama http:// või https://")
    return cleaned


def phone(value: Any, label: str = "Telefon") -> str:
    cleaned = text(value, label, max_len=32)
    if not _PHONE_RE.match(cleaned):
        raise ValidationError(f"{label}: lubatud ainult numbrid ja + - ( )")
    return cleaned


def vin(value: Any, label: str = "VIN") -> str:
    cleaned = text(value, label, max_len=32).upper().replace(" ", "")
    if not _VIN_RE.match(cleaned):
        raise ValidationError(f"{label}: lubatud ainult tähed ja numbrid")
    return cleaned


_EST_PLATE_RE = re.compile(r"^(\d{1,4})([A-Z]{2,3})$")


def plate(value: Any, label: str = "Registreerimisnumber") -> str:
    cleaned = text(value, label, max_len=16, required=True).upper()
    compact = "".join(cleaned.split())
    if not 2 <= len(compact) <= 12 or not all(ch.isalnum() or ch == "-" for ch in compact):
        raise ValidationError(f"{label}: vigane number")
    match = _EST_PLATE_RE.match(compact)
    if match:
        return f"{match.group(1)} {match.group(2)}"
    return cleaned


def pin_value(value: Any) -> str:
    cleaned = text(value, "PIN", max_len=12)
    if len(cleaned) < 4:
        raise ValidationError("PIN peab olema vähemalt 4 märki")
    return cleaned
