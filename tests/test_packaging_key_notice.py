"""The package installs a key-setup notice and never carries or reads a key."""
from pathlib import Path

from adverge.paths import app_root, checkout_root

ROOT = app_root()           # application tree: adverge/ gui/ scripts/ docs/
CHECKOUT = checkout_root()  # four-root repository: design/ releases/ .github/
POSTINST = ROOT / "packaging/deb/postinst"


def _source() -> str:
    return POSTINST.read_text(encoding="utf-8")


def test_the_postinst_tells_the_user_where_keys_go_and_where_to_type_them():
    source = _source()
    assert "Settings -> Providers" in source
    assert "secrets.env" in source
    assert "key-setup-notice.txt" in source
    assert "0600" in source


def test_the_postinst_tries_a_desktop_popup_but_never_fails_the_install():
    source = _source()
    assert "notify-send" in source
    assert "DBUS_SESSION_BUS_ADDRESS" in source
    assert "|| true" in source


def test_the_postinst_checks_existence_only_and_never_reads_or_stores_a_key():
    source = _source()
    assert '[ -s "$_keyfile" ]' in source
    for forbidden in ('cat "$_keyfile"', '> "$_keyfile"', '>> "$_keyfile"',
                      "sk-", "nvapi-", "xai-"):
        assert forbidden not in source, forbidden
    assert "unix:path=$_bus" in source
