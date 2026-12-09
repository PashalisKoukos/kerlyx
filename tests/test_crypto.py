from pathlib import Path

import pytest

from kerlyx.core.crypto import (
    KeyValidationError,
    is_valid_wireguard_key,
    load_key_from_file,
    validate_wireguard_key,
)

# 32 zero bytes encoded in standard base64 (44 chars)
VALID_TEST_KEY = "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="


def test_valid_wireguard_key_accepted() -> None:
    assert is_valid_wireguard_key(VALID_TEST_KEY) is True
    assert validate_wireguard_key(f"  {VALID_TEST_KEY}\n") == VALID_TEST_KEY


@pytest.mark.parametrize(
    "bad_key",
    [
        "",
        "short-key",
        "A" * 43 + "!",
        "A" * 44,  # missing '=' padding
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA==",  # decodes to 31 bytes
    ],
)
def test_invalid_wireguard_key_rejected(bad_key: str) -> None:
    assert is_valid_wireguard_key(bad_key) is False
    with pytest.raises(KeyValidationError):
        validate_wireguard_key(bad_key)


def test_load_key_from_file_success(tmp_path: Path) -> None:
    key_file = tmp_path / "client.pub"
    key_file.write_text(f"{VALID_TEST_KEY}\n", encoding="utf-8")

    loaded = load_key_from_file(key_file, label="public key")
    assert loaded == VALID_TEST_KEY


def test_load_key_from_file_missing(tmp_path: Path) -> None:
    with pytest.raises(KeyValidationError):
        load_key_from_file(tmp_path / "missing.key")