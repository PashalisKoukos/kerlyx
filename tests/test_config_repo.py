from pathlib import Path

import pytest

from kerlyx.core.models import PeerConfig
from kerlyx.storage.config_repo import ProfileRepository, ProfileStorageError


def test_save_load_list_delete_profile(tmp_path: Path) -> None:
    repo = ProfileRepository(storage_dir=tmp_path)
    profile = PeerConfig(
        name="local-lab",
        interface_name="kerlyx0",
        endpoint="127.0.0.1:51820",
        allowed_ips="10.66.66.0/24",
        client_address="10.66.66.2/32",
        dns="1.1.1.1",
        public_key="AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",
        mtu=1420,
    )

    saved_path = repo.save(profile)
    assert saved_path.exists()
    assert repo.list_profiles() == ["local-lab"]

    loaded = repo.load("local-lab")
    assert loaded == profile

    repo.delete("local-lab")
    assert repo.list_profiles() == []


@pytest.mark.parametrize("bad_name", ["", "../escape", "bad name", "slash/name"])
def test_invalid_profile_names_rejected(tmp_path: Path, bad_name: str) -> None:
    repo = ProfileRepository(storage_dir=tmp_path)
    with pytest.raises(ProfileStorageError):
        repo.load(bad_name)