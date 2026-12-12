"""The build bundles the page, third_party and every module entry point, and
writes the radio address only from the build machine."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location(
    "uplink_bundle", ROOT / "scripts" / "build" / "uplink_bundle.py"
)
bundle = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bundle)


def test_data_dirs_exist_and_hold_the_page_and_three():
    for src, _ in bundle.DATA_DIRS:
        assert (ROOT / src).is_dir()
    assert (ROOT / "third_party" / "three").is_dir()
    assert (ROOT / "src" / "uplink" / "web" / "radio.js").is_file()
    assert (ROOT / "src" / "uplink" / "words" / "game_words.json").is_file()


def test_hidden_imports_name_every_service_and_exist():
    names = bundle.hidden_imports()
    assert "src.uplink.services.game_watch" in names
    for name in names:
        assert (ROOT / (name.replace(".", "/") + ".py")).is_file(), name


def test_radio_env_written_only_for_an_https_address(tmp_path):
    assert not bundle.write_radio_env(tmp_path, {})
    assert not bundle.write_radio_env(tmp_path, {"UPLINK_RADIO_URL": "http://radio.example"})
    assert not (tmp_path / ".env").exists()
    assert bundle.write_radio_env(tmp_path, {"UPLINK_RADIO_URL": "https://radio.example/a"})
    assert (tmp_path / ".env").read_text() == "UPLINK_RADIO_URL=https://radio.example/a/\n"


def test_ignored_by_git():
    lines = (ROOT / ".gitignore").read_text().splitlines()
    assert ".env" in lines


def test_every_build_workflow_bundles_the_webview2_loader():
    """The Toad Uplink page is blank without WebView2Loader.dll in assets/webview2."""
    for name in ("installer-preview", "portable-preview", "release"):
        text = (ROOT / ".github" / "workflows" / f"{name}.yml").read_text()
        fetch = text.find("fetch_webview2.py --out assets/webview2")
        build = text.find("scripts/build/build_exe.py")
        assert 0 <= fetch < build, name
