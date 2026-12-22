import hashlib
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest

from wallet.core.config import Settings
from wallet.core.security import (
    InvalidTokenError,
    create_access_token,
    decode_access_token,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    verify_password,
)

pytestmark = pytest.mark.unit


def test_password_hash_is_argon2id_and_verifies() -> None:
    h = hash_password("correct horse")
    assert h.startswith("$argon2id$")
    assert verify_password("correct horse", h)
    assert not verify_password("wrong horse", h)


def test_access_token_round_trip(settings_stub: Settings) -> None:
    uid = uuid4()
    assert decode_access_token(create_access_token(uid, settings_stub), settings_stub) == uid


def test_access_token_lives_900_seconds(settings_stub: Settings) -> None:
    now = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)
    token = create_access_token(uuid4(), settings_stub, now=now)
    claims = jwt.decode(token, options={"verify_signature": False})
    assert claims["exp"] - claims["iat"] == 900


def test_access_token_expires_after_900_seconds(settings_stub: Settings) -> None:
    old = datetime.now(UTC) - timedelta(seconds=901)
    with pytest.raises(InvalidTokenError):
        decode_access_token(create_access_token(uuid4(), settings_stub, now=old), settings_stub)


@pytest.mark.parametrize("forge", ["other_secret", "alg_none", "garbage", "no_sub", "bad_sub"])
def test_forged_access_tokens_are_rejected(settings_stub: Settings, forge: str) -> None:
    secret = settings_stub.jwt_secret.get_secret_value()
    exp = 2**40
    token = {
        "other_secret": jwt.encode({"sub": str(uuid4()), "exp": exp}, "y" * 32, "HS256"),
        "alg_none": jwt.encode({"sub": str(uuid4()), "exp": exp}, None, "none"),
        "garbage": "not.a.jwt",
        "no_sub": jwt.encode({"exp": exp}, secret, "HS256"),
        "bad_sub": jwt.encode({"sub": "not-a-uuid", "exp": exp}, secret, "HS256"),
    }[forge]
    with pytest.raises(InvalidTokenError):
        decode_access_token(token, settings_stub)


def test_refresh_tokens_are_random_and_only_the_hash_is_derivable() -> None:
    a, b = new_refresh_token(), new_refresh_token()
    assert a != b
    assert len(a) >= 43
    assert hash_refresh_token(a) == hashlib.sha256(a.encode()).hexdigest()
