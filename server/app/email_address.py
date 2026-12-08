"""Shared account address validation for web signup and operator invitations."""

import re


_EMAIL_ADDRESS_INPUT = re.compile(r'[^@\s<>(),;:\[\]"]+@[^@\s<>(),;:\[\]"]+\.[^@\s<>(),;:\[\]"]+')


def normalize_account_email(value: str) -> str:
    normalized = value.strip().casefold()
    if (len(normalized) > 254 or not _EMAIL_ADDRESS_INPUT.fullmatch(normalized)
            or any(ord(character) < 32 or ord(character) == 127 for character in normalized)):
        raise ValueError("이메일 주소를 확인해 주세요.")
    return normalized
