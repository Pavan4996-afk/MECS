import stat

from mecs.config import load_settings


def test_data_dir_is_private_and_vault_path_set(tmp_path):
    settings = load_settings(tmp_path / "data")
    mode = stat.S_IMODE(settings.data_dir.stat().st_mode)
    assert mode == 0o700
    assert settings.vault_path == settings.data_dir / "mecs.vault"


def test_existing_world_readable_dir_is_tightened(tmp_path):
    d = tmp_path / "data"
    d.mkdir(mode=0o755)
    load_settings(d)
    assert stat.S_IMODE(d.stat().st_mode) == 0o700
