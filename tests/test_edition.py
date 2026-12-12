"""ASOP Overlay, ASOP's edition of Smart Citizen (src/utils/edition.py).

Locks the edition's identity in every place that carries it, the signed
update feed (update_feed.py, app_updater.py), the first-run copy from an
existing Smart Citizen install (edition_import.py), and that nothing in the
app or the installer writes to or deletes Smart Citizen's own folders or
registry node.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
from pathlib import Path

import pytest

from src.utils import edition, edition_import, update_feed

ROOT = Path(__file__).resolve().parent.parent


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


# ── Identity ─────────────────────────────────────────────────────────────

class TestIdentity:
    def test_names(self):
        assert edition.PRODUCT_NAME == "ASOP Overlay"
        assert edition.EXE_BASENAME == "ASOPOverlay"
        assert edition.INSTALLER_REG_PATH == r"Software\ASOP\ASOP Overlay"

    def test_settings_node_is_the_editions(self):
        from src.utils.settings import AppSettings
        assert (AppSettings.ORG_NAME, AppSettings.APP_NAME) == ("ASOP", "ASOP Overlay")
        assert (AppSettings.ORG_NAME, AppSettings.APP_NAME) != (
            edition.UPSTREAM_ORG_NAME, edition.UPSTREAM_APP_NAME)

    def test_default_folders(self, monkeypatch, tmp_path):
        from src.utils.settings import AppSettings
        monkeypatch.setattr("src.utils.build_mode.IS_PORTABLE", False)
        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
        assert AppSettings.get_default_dataforge_cache_base() == tmp_path / "ASOP Overlay"

    def test_onedrive_suggestion(self, monkeypatch, tmp_path):
        from src.utils import onedrive
        monkeypatch.setenv("USERPROFILE", str(tmp_path))
        assert onedrive.suggest_local_data_dir() == tmp_path / "Documents" / "ASOP Overlay"

    def test_installer_identity(self):
        iss = _read("installer.iss")
        assert "AppName=ASOP Overlay" in iss
        assert "AppId={{707F7B64-4A49-4B1D-B523-684BA39C9E8F}" in iss
        assert "OutputBaseFilename=ASOPOverlay-{#AppVer}-Setup" in iss
        assert r"DefaultDirName={localappdata}\ASOP\ASOP Overlay" in iss
        assert '"ASOP_VERSION.TXT"' in iss
        assert r"SCRegNode = 'Software\ASOP\ASOP Overlay';" in iss
        assert "AppFolderName = 'ASOP Overlay';" in iss
        assert r'Source: "dist\ASOPOverlay\*"' in iss
        assert r"ExpandConstant('{app}\ASOPOverlay.exe')" in iss

    def test_build_names(self):
        spec = _read("SmartCitizen.spec")
        assert spec.count("name='ASOPOverlay'") == 2
        assert "('ASOP_VERSION.TXT', '.')" in spec
        build = _read("scripts/build/build_exe.py")
        assert '"ASOPOverlay"' in build and "ASOP_VERSION.TXT" in build

    def test_workflows_use_the_edition_names(self):
        for wf in ("installer-preview.yml", "release.yml"):
            text = _read(f".github/workflows/{wf}")
            assert "ASOP_VERSION.TXT" in text
            assert "ASOPOverlay-" in text


class TestInstallerLeavesSmartCitizenAlone:
    """The installer may read Smart Citizen's node, never write or delete it,
    and never names Smart Citizen's program or data folders as its own."""

    iss = _read("installer.iss")

    def test_upstream_node_is_read_only(self):
        assert r"SCLegacyRegNode = 'Software\Osiris DevWorks\Smart Citizen';" in self.iss
        for line in self.iss.splitlines():
            if "SCLegacyRegNode" in line or "LegacyRegPath" in line:
                assert "RegWrite" not in line and "RegDelete" not in line, line
        assert not re.search(r"RegWrite\w*\(\s*HKCU,\s*\n?\s*SCLegacyRegNode", self.iss)

    def test_no_legacy_documents_folder(self):
        body = self.iss.split("function GetLegacyDocumentsDir(): String;", 1)[1]
        body = body.split("end;", 1)[0]
        assert "Result := '';" in body
        # An empty folder must never reach CanonDir (it expands to the current folder).
        assert "CanonDir(GetLegacyDocumentsDir())" not in self.iss

    def test_only_its_own_program_is_deleted(self):
        section = self.iss.split("[InstallDelete]", 1)[1].split("[Files]", 1)[0]
        names = re.findall(r'Name: "\{app\}\\([^"]+)"', section)
        assert names == ["*", "_internal", "ASOPOverlay.exe"]
        assert "_internal\"; Check: OwnProgramInInstallDir" in section
        own = self.iss.split("function IsOwnProgramFile", 1)[1].split("end;", 1)[0]
        code = re.sub(r"\{[^}]*\}", "", own)  # comments out
        assert "smartcitizen" not in code.lower()
        assert "'asopoverlay.exe'" in own


class TestStartup:
    main = _read("src/main.py")

    def test_upstream_rebrand_migrators_do_not_run(self):
        for name in ("migrate_registry_appname()", "migrate_docs_folder_rename()",
                     "migrate_data_to_documents()"):
            assert f"AppSettings.{name}" not in self.main

    def test_import_runs_before_the_migrators(self):
        assert self.main.index("edition_import.import_from_smart_citizen()") < \
            self.main.index("AppSettings.migrate_legacy_settings()")


# ── Version ──────────────────────────────────────────────────────────────

class TestVersion:
    def test_file_matches_upstream_version(self):
        version = _read("ASOP_VERSION.TXT").strip()
        upstream = _read("VERSION.TXT").strip()
        assert edition.parse_edition_version(version) is not None
        assert version.startswith(f"{upstream}-asop.")
        assert edition.get_edition_version() == version

    @pytest.mark.parametrize("text, expected", [
        ("3.0.1-asop.1", (3, 0, 1, 1)),
        ("v3.0.1-asop.12", (3, 0, 1, 12)),
        ("3.0.1", None),
        ("3.0.1-asop", None),
        ("3.0.1-beta.1", None),
        ("", None),
        (None, None),
    ])
    def test_parse(self, text, expected):
        assert edition.parse_edition_version(text) == expected

    @pytest.mark.parametrize("latest, current, newer", [
        ("3.0.1-asop.2", "3.0.1-asop.1", True),
        ("3.0.2-asop.1", "3.0.1-asop.9", True),
        ("3.0.1-asop.10", "3.0.1-asop.9", True),
        ("3.0.1-asop.1", "3.0.1-asop.1", False),
        ("3.0.1-asop.1", "3.0.2-asop.1", False),
        ("garbage", "3.0.1-asop.1", False),
        ("3.0.1-asop.2", "garbage", False),
    ])
    def test_is_newer(self, latest, current, newer):
        assert edition.is_newer_edition(latest, current) is newer


# ── Wording ──────────────────────────────────────────────────────────────

class TestRebrand:
    def test_ui_strings(self, english_ui):
        from src.utils.i18n import tr
        assert tr("window.title", version="1") == "ASOP Overlay v1"
        assert tr("overlay.title") == "ASOP Overlay"
        assert "Smart Citizen" not in tr("config.data_dir_tooltip")
        assert "Smart Citizen" not in tr("config.import_settings_tooltip")
        assert tr("branding.title") == "ASOP OVERLAY"
        assert tr("branding.tagline") == "ASOP \u00b7 TOAD UPLINK"

    def test_every_other_language_is_rebranded(self):
        from src.utils import i18n
        saved = i18n._current_lang, i18n._strings
        try:
            for lang_dir in (ROOT / "languages").iterdir():
                if not (lang_dir / "ui.json").exists():
                    continue
                i18n.set_language(lang_dir.name)
                assert "Smart Citizen" not in i18n.tr("window.title", version="1"), lang_dir.name
                for node in _leaves(i18n._strings):
                    assert "smart citizen" not in node.lower(), (lang_dir.name, node)
                    assert "osiris" not in node.lower(), (lang_dir.name, node)
                    assert "\u667a\u6167\u516c\u6c11" not in node, (lang_dir.name, node)
        finally:
            i18n._current_lang, i18n._strings = saved

    def test_rebrand_text(self):
        assert edition.rebrand_text("Start the Smart Citizen Overlay") == "Start the ASOP Overlay"
        assert edition.rebrand_text("Documents\\Smart Citizen") == "Documents\\ASOP Overlay"
        assert edition.rebrand_text(None) is None

    def test_about_says_what_it_is_built_on(self):
        line = edition.built_on_markdown()
        assert "[Smart Citizen](https://github.com/Osiris-DevWorks/smart-citizen)" in line
        assert "Osiris DevWorks" in line

    def test_notice_credits_upstream(self):
        notice = edition.edition_notice_markdown()
        assert "Smart Citizen" in notice and "Apache License 2.0" in notice

    def test_docs_show_only_the_edition_name(self):
        folders = [ROOT / "docs"] + [p for p in (ROOT / "languages").iterdir() if p.is_dir()]
        for folder in folders:
            for name in ("ABOUT.md", "FAQ.md", "LEGAL.md", "HELP.md"):
                path = folder / name
                if not path.exists():
                    continue
                text = edition.rebrand_text(path.read_text(encoding="utf-8"))
                for word in ("Smart Citizen", "Osiris", "\u667a\u6167\u516c\u6c11"):
                    assert word not in text, (str(path), word)


def _leaves(node):
    """Every string in a loaded ui.json tree."""
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for value in node.values():
            yield from _leaves(value)


# ── Update feed ──────────────────────────────────────────────────────────

def _keypair():
    from cryptography.hazmat.primitives import serialization as s
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    key = Ed25519PrivateKey.generate()
    public = key.public_key().public_bytes(s.Encoding.Raw, s.PublicFormat.Raw)
    return key, {"k1": base64.b64encode(public).decode()}


URL = ("https://github.com/Harvey-Ryan/smart-citizen-ASOP/releases/download/"
       "v3.0.1-asop.2/ASOPOverlay-3.0.1-asop.2-Setup.exe")


def _manifest(**over):
    m = {
        "manifestVersion": 1, "app": "asop-overlay", "channel": "stable",
        "version": "3.0.1-asop.2", "url": URL, "size": 10, "sha256": "a" * 64,
        "notes": "Fixes", "notesUrl": "https://github.com/x",
    }
    m.update(over)
    return m


def _feed(key, manifest, key_id="k1"):
    raw = json.dumps(manifest).encode()
    return {
        "manifest": base64.b64encode(raw).decode(),
        "signature": base64.b64encode(key.sign(raw)).decode(),
        "keyId": key_id,
    }


class TestFeed:
    def test_valid(self):
        key, keys = _keypair()
        release = update_feed.verify_feed(_feed(key, _manifest()), trusted_keys=keys)
        assert release.version == "3.0.1-asop.2" and release.sha256 == "a" * 64
        assert release.size == 10 and release.notes == "Fixes"

    def test_nothing_published(self):
        assert update_feed.verify_feed({"release": None}) is None

    def test_signature_from_another_key(self):
        key, keys = _keypair()
        other, _ = _keypair()
        with pytest.raises(update_feed.FeedError, match="signature"):
            update_feed.verify_feed(_feed(other, _manifest()), trusted_keys=keys)

    def test_changed_manifest(self):
        key, keys = _keypair()
        feed = _feed(key, _manifest())
        changed = json.dumps(_manifest(sha256="b" * 64)).encode()
        feed["manifest"] = base64.b64encode(changed).decode()
        with pytest.raises(update_feed.FeedError):
            update_feed.verify_feed(feed, trusted_keys=keys)

    def test_unknown_key(self):
        key, keys = _keypair()
        with pytest.raises(update_feed.FeedError, match="key"):
            update_feed.verify_feed(_feed(key, _manifest(), key_id="k2"), trusted_keys=keys)

    @pytest.mark.parametrize("over, words", [
        ({"app": "smart-citizen"}, "another app"),
        ({"channel": "beta"}, "another channel"),
        ({"version": "3.0.2"}, "version"),
        ({"url": "https://evil.example/x.exe"}, "URL"),
        ({"url": URL.replace(".exe", ".zip")}, "URL"),
        ({"size": 0}, "size"),
        ({"size": True}, "size"),
        ({"sha256": "XYZ"}, "SHA-256"),
        ({"manifestVersion": 2}, "manifest version"),
    ])
    def test_bad_fields(self, over, words):
        key, keys = _keypair()
        with pytest.raises(update_feed.FeedError, match=words):
            update_feed.verify_feed(_feed(key, _manifest(**over)), trusted_keys=keys)

    @pytest.mark.parametrize("url", [
        "https://github.com/Harvey-Ryan/smart-citizen-ASOP/releases/download/../../../../x/y/"
        "releases/download/v1/a.exe",
        "https://github.com/Harvey-Ryan/smart-citizen-ASOP/releases/download/%2e%2e/a.exe",
        "https://github.com/Harvey-Ryan/smart-citizen-ASOP/releases/download/v1\\..\\a.exe",
        "https://github.com/Harvey-Ryan/smart-citizen-ASOP/releases/download/v1/a.exe?x=.exe",
        "https://github.com/Harvey-Ryan/smart-citizen-ASOP/releases/download/v1/a.exe#x",
        "https://github.com/Harvey-Ryan/smart-citizen-ASOP/releases/download/v1/a b.exe",
        "https://github.com:8443/Harvey-Ryan/smart-citizen-ASOP/releases/download/v1/a.exe",
        "http://github.com/Harvey-Ryan/smart-citizen-ASOP/releases/download/v1/a.exe",
        "https://github.com/Harvey-Ryan/smart-citizen-ASOP-other/releases/download/v1/a.exe",
    ])
    def test_download_urls_that_could_lead_elsewhere(self, url):
        with pytest.raises(update_feed.FeedError):
            update_feed.check_download_url(url)

    def test_the_release_url_passes_and_a_hash_with_a_newline_does_not(self):
        update_feed.check_download_url(URL)
        assert update_feed.is_sha256("a" * 64)
        assert not update_feed.is_sha256("a" * 64 + "\n")

    def test_not_base64(self):
        with pytest.raises(update_feed.FeedError):
            update_feed.verify_feed({"manifest": "%%%", "signature": "x", "keyId": "test-1"})

    def test_feed_url(self):
        assert update_feed.feed_url("beta").endswith(
            "/api/desktop/app/latest?app=asop-overlay&channel=beta")

    def test_built_in_key_is_valid(self):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        # Only the maintainer's key: the test key made while building the
        # edition never signs a release.
        assert set(update_feed.TRUSTED_KEYS) == {"ryan-1"}
        for value in update_feed.TRUSTED_KEYS.values():
            Ed25519PublicKey.from_public_bytes(base64.b64decode(value))

    def test_sign_script_round_trip(self, tmp_path, monkeypatch):
        import importlib.util
        from cryptography.hazmat.primitives import serialization as s
        key, keys = _keypair()
        monkeypatch.setattr(update_feed, "TRUSTED_KEYS", {"test-1": keys["k1"]})
        seed = key.private_bytes(s.Encoding.Raw, s.PrivateFormat.Raw, s.NoEncryption())
        spec = importlib.util.spec_from_file_location(
            "sign_update_manifest", ROOT / "scripts" / "sign_update_manifest.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        installer = tmp_path / "setup.exe"
        installer.write_bytes(b"installer bytes")
        feed = mod.build_feed(
            installer=installer, version="3.0.1-asop.2", channel="stable", url=URL,
            notes="n", notes_url="", seed_b64=base64.b64encode(seed).decode(), key_id="test-1",
        )
        release = update_feed.verify_feed(feed)
        assert release.sha256 == hashlib.sha256(b"installer bytes").hexdigest()
        assert release.size == len(b"installer bytes")


class _Resp:
    def __init__(self, data: bytes):
        self._data, self.headers = data, {"Content-Length": str(len(data))}

    def read(self, n=-1):
        chunk, self._data = (self._data, b"") if n < 0 else (self._data[:n], self._data[n:])
        return chunk

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class TestDownloadIsChecked:
    def _run(self, monkeypatch, tmp_path, data: bytes, sha: str, size: int):
        from src.utils import app_updater
        monkeypatch.setattr(app_updater.urllib.request, "urlopen", lambda *a, **k: _Resp(data))
        worker = app_updater.AppUpdateDownloadWorker(
            URL, size, dest_dir=tmp_path, expected_sha256=sha)
        done, errors = [], []
        worker.download_finished.connect(done.append)
        worker.download_error.connect(errors.append)
        worker.run()
        return done, errors

    def test_matching_download(self, qapp, monkeypatch, tmp_path):
        data = b"x" * 1000
        digest = hashlib.sha256(data).hexdigest()
        done, errors = self._run(monkeypatch, tmp_path, data, digest, 1000)
        assert errors == [] and Path(done[0]).read_bytes() == data

    def test_wrong_hash_is_refused(self, qapp, monkeypatch, tmp_path):
        done, errors = self._run(monkeypatch, tmp_path, b"x" * 1000, "0" * 64, 1000)
        assert done == [] and "SHA-256" in errors[0]
        assert not any(tmp_path.iterdir())

    def test_wrong_size_is_refused(self, qapp, monkeypatch, tmp_path):
        data = b"x" * 1000
        done, errors = self._run(monkeypatch, tmp_path, data, hashlib.sha256(data).hexdigest(), 999)
        assert done == [] and "size" in errors[0]

    def test_no_hash_no_download(self, qapp, monkeypatch, tmp_path):
        done, errors = self._run(monkeypatch, tmp_path, b"x", "", 1)
        assert done == [] and "SHA-256" in errors[0]


class TestCheckWorker:
    def _run(self, monkeypatch, payload):
        from src.utils import app_updater
        raw = json.dumps(payload).encode()
        monkeypatch.setattr(app_updater.urllib.request, "urlopen", lambda *a, **k: _Resp(raw))
        monkeypatch.setattr(edition, "get_edition_version", lambda: "3.0.1-asop.1")
        worker = app_updater.AppUpdateCheckWorker()
        seen = []
        worker.update_available.connect(lambda *a: seen.append(("available", a)))
        worker.up_to_date.connect(lambda v: seen.append(("up_to_date", v)))
        worker.check_error.connect(lambda m: seen.append(("error", m)))
        worker.run()
        return worker, seen

    def test_offers_a_signed_newer_release(self, qapp, monkeypatch):
        key, keys = _keypair()
        monkeypatch.setattr(update_feed, "TRUSTED_KEYS", keys)
        worker, seen = self._run(monkeypatch, _feed(key, _manifest()))
        assert seen[0][0] == "available"
        assert seen[0][1][0] == "3.0.1-asop.2" and seen[0][1][3] == URL
        assert worker.expected_sha256 == "a" * 64

    def test_refuses_an_unsigned_feed(self, qapp, monkeypatch):
        key, _ = _keypair()
        worker, seen = self._run(monkeypatch, _feed(key, _manifest()))
        assert seen[0][0] == "error" and worker.expected_sha256 == ""

    def test_nothing_published_is_up_to_date(self, qapp, monkeypatch):
        _, seen = self._run(monkeypatch, {"release": None})
        assert seen == [("up_to_date", "3.0.1-asop.1")]


# ── First-run copy ───────────────────────────────────────────────────────

class TestFirstRunImport:
    def _upstream(self, tmp_path, values):
        from src.utils.json_settings import JsonSettings
        upstream = JsonSettings(tmp_path / "upstream.json")
        for k, v in values.items():
            upstream.setValue(k, v)
        return upstream

    def test_copies_settings_and_overrides_once(self, tmp_profile, monkeypatch):
        from src.utils import edition_import
        from src.utils.settings import AppSettings
        tmp = tmp_profile
        up_data = tmp / "SmartCitizenData"
        (up_data / "LIVE" / "cache" / "dataforge").mkdir(parents=True)
        (up_data / "LIVE" / "user.ini").write_text("k=v\n", encoding="utf-8")
        (up_data / "LIVE" / "cache" / "base.ini").write_text("a=b\n", encoding="utf-8")
        (up_data / "LIVE" / "cache" / "dataforge" / "big.xml").write_text("<x/>", encoding="utf-8")
        (up_data / "PTU").mkdir()
        (up_data / "PTU" / "user.ini").write_text("p=q\n", encoding="utf-8")
        (up_data / "unrelated.txt").write_text("not ours", encoding="utf-8")
        ours = tmp / "data"
        (ours / "LIVE").mkdir(parents=True, exist_ok=True)
        (ours / "LIVE" / "user.ini").write_text("mine=1\n", encoding="utf-8")
        AppSettings.settings().setValue("ui_mode", "advanced")  # the installer's choice
        upstream = self._upstream(tmp, {
            "user_data_dir": str(up_data),
            "cache_dir": str(tmp / "upcache"),
            "theme": "light",
            "ui_mode": "simple",
            "owned_items": '["Arrowhead"]',
            "_channel_layout_migrated": True,
            "window_geometry": "abc",
        })

        result = edition_import.import_from_smart_citizen(upstream)

        s = AppSettings.settings()
        assert s.value("theme") == "light"
        assert s.value("owned_items") == '["Arrowhead"]'
        assert s.value("ui_mode") == "advanced"           # ours wins
        assert s.value("user_data_dir") == str(ours)      # never upstream's folder
        assert s.value("cache_dir") in (None, "")
        assert s.value("window_geometry") in (None, "")
        assert (ours / "LIVE" / "user.ini").read_text(encoding="utf-8") == "mine=1\n"
        assert (ours / "LIVE" / "cache" / "base.ini").exists()
        assert (ours / "PTU" / "user.ini").read_text(encoding="utf-8") == "p=q\n"
        assert not (ours / "LIVE" / "cache" / "dataforge").exists()
        assert not (ours / "unrelated.txt").exists()
        assert result.anything and result.source_dir == up_data
        # Smart Citizen's own files are untouched.
        assert (up_data / "LIVE" / "user.ini").read_text(encoding="utf-8") == "k=v\n"

        s.setValue("theme", "dark")
        again = edition_import.import_from_smart_citizen(upstream)
        assert not again.anything and s.value("theme") == "dark"

    def test_no_smart_citizen(self, tmp_profile):
        from src.utils import edition_import
        result = edition_import.import_from_smart_citizen(self._upstream(tmp_profile, {}))
        assert not result.anything

    def test_portable_build_skips(self, tmp_profile, monkeypatch):
        from src.utils import edition_import
        monkeypatch.setattr("src.utils.build_mode.IS_PORTABLE", True)
        upstream = self._upstream(tmp_profile, {"theme": "light"})
        assert not edition_import.import_from_smart_citizen(upstream).anything


class TestUpstreamKeyIsNeverCreated:
    def test_no_key_means_no_qsettings(self, monkeypatch):
        monkeypatch.setattr(edition_import, "_upstream_key_exists", lambda: False)
        upstream = edition_import._upstream_settings()
        assert upstream.value("anything") is None
        assert edition_import._keys(upstream) == []
