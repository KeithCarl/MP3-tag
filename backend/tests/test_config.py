from app.config import Settings


def test_old_settings_are_ignored(tmp_path):
    """MAX_SCAN_FILES was removed, but is still in the .env of existing servers."""
    env = tmp_path / ".env"
    env.write_text("ALLOWED_ROOT=/songs\nMAX_SCAN_FILES=5000\n")
    assert Settings(_env_file=env).allowed_root == "/songs"
