"""Tests für die Update-Funktion – ohne echten Netzwerkzugriff."""

import io
import json

from bikefunk import updater


def test_parse_and_compare_versions():
    assert updater.parse_version("v0.1.3") == (0, 1, 3)
    assert updater.parse_version("0.2.0") == (0, 2, 0)
    assert updater.is_newer("v0.1.3", "0.1.2")
    assert updater.is_newer("v0.2.0", "0.1.9")
    assert not updater.is_newer("v0.1.2", "0.1.2")
    assert not updater.is_newer("v0.1.1", "0.1.2")


def test_asset_for_platform(monkeypatch):
    assets = [
        {"name": "BikeFunk-v0.1.3-macOS.zip", "url": "u1"},
        {"name": "BikeFunk-v0.1.3-Windows.zip", "url": "u2"},
        {"name": "BikeFunk-v0.1.3-Linux.tar.gz", "url": "u3"},
    ]
    monkeypatch.setattr(updater.sys, "platform", "darwin")
    assert updater.asset_for_platform(assets)["name"].endswith("macOS.zip")
    monkeypatch.setattr(updater.sys, "platform", "win32")
    assert updater.asset_for_platform(assets)["name"].endswith("Windows.zip")
    monkeypatch.setattr(updater.sys, "platform", "linux")
    assert updater.asset_for_platform(assets)["name"].endswith("Linux.tar.gz")


class _FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def _fake_release(tag="v9.9.9"):
    return {
        "tag_name": tag,
        "html_url": f"https://github.com/{updater.REPO}/releases/tag/{tag}",
        "body": "Testnotizen",
        "assets": [
            {"name": f"BikeFunk-{tag}-macOS.zip",
             "browser_download_url": "https://example/mac.zip", "size": 10},
        ],
    }


def test_fetch_latest_parses(monkeypatch):
    payload = json.dumps(_fake_release("v9.9.9")).encode()
    monkeypatch.setattr(updater.urllib.request, "urlopen",
                        lambda *a, **k: _FakeResp(payload))
    info = updater.fetch_latest()
    assert info["tag"] == "v9.9.9"
    assert info["version"] == "9.9.9"
    assert info["assets"][0]["url"] == "https://example/mac.zip"


def test_check_only_when_newer(monkeypatch):
    monkeypatch.setattr(updater.urllib.request, "urlopen",
                        lambda *a, **k: _FakeResp(json.dumps(_fake_release("v9.9.9")).encode()))
    assert updater.check(current="0.1.0") is not None
    monkeypatch.setattr(updater.urllib.request, "urlopen",
                        lambda *a, **k: _FakeResp(json.dumps(_fake_release("v0.0.1")).encode()))
    assert updater.check(current="0.1.0") is None


def test_bless_sets_executable_bit(tmp_path, monkeypatch):
    import os
    import pytest
    if os.name != "posix":
        pytest.skip("Ausführbar-Bit ist ein POSIX-Konzept (unter Windows kein chmod +x)")
    # Fake-App mit NICHT ausführbarer Hauptdatei (so wie nach kaputtem Entpacken)
    app = tmp_path / "BikeFunk.app"
    macos = app / "Contents" / "MacOS"
    macos.mkdir(parents=True)
    exe = macos / "BikeFunk"
    exe.write_bytes(b"\x00")
    exe.chmod(0o644)
    monkeypatch.setattr(updater.sys, "platform", "darwin")
    # xattr/codesign dürfen fehlen (CI/Linux) – best effort, kein Fehler
    updater._bless_macos_app(app)
    assert exe.stat().st_mode & 0o111, "Ausführbar-Recht muss gesetzt sein"


def test_bless_is_noop_off_macos(tmp_path, monkeypatch):
    monkeypatch.setattr(updater.sys, "platform", "linux")
    updater._bless_macos_app(tmp_path)  # darf einfach nichts tun
