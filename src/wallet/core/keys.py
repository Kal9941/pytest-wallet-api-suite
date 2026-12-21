"""Pix-style keys: normalization, validation and masking."""

import re
import unicodedata
from typing import Literal

ALIAS_PATTERN = re.compile(r"[a-z0-9._]{3,30}")

KeyType = Literal["email", "alias"]


def normalize_email(raw: str) -> str:
    # NFC, like the signup validator, so "é" matches in composed or decomposed form.
    return unicodedata.normalize("NFC", raw.strip()).lower()


def normalize_alias(raw: str) -> str:
    return raw.strip().lower()


def is_valid_alias(value: str) -> bool:
    return ALIAS_PATTERN.fullmatch(value) is not None


def mask_email(email: str) -> str:
    local, _, domain = email.partition("@")
    return f"{local[:1]}***@{domain}"


def classify_key(raw: str) -> tuple[KeyType, str]:
    if "@" in raw:
        return "email", normalize_email(raw)
    return "alias", normalize_alias(raw)
