"""The Enhancements tab's Toad Uplink text switches (chunk 10 part 3c)."""

import json
from pathlib import Path

import pytest

from src.uplink.text_extras import ALL_PARTS
from src.utils.json_settings import JsonSettings
from src.utils.settings import AppSettings

LANGUAGES = Path(__file__).resolve().parents[2] / "languages"
KEYS = ["uplink_text_group", "uplink_text_desc"] + [
    f"uplink_text_{p}{end}" for p in ALL_PARTS for end in ("", "_tooltip")
]


@pytest.fixture
def json_backend(tmp_path, monkeypatch):
    monkeypatch.setattr(AppSettings, "_backend", JsonSettings(tmp_path / "config.json"))
    monkeypatch.setattr(AppSettings, "get_user_data_dir", staticmethod(lambda *a, **k: tmp_path))


def test_every_switch_is_on_the_tab_and_saves(qapp, json_backend):
    from src.gui.enhancements_tab import EnhancementsTab

    AppSettings.set_uplink_text_part("help_hint", False)
    tab = EnhancementsTab()
    boxes = tab._uplink_text_checkboxes
    assert list(boxes) == list(ALL_PARTS)
    assert not boxes["help_hint"].isChecked() and boxes["op_marks"].isChecked()
    told = []
    tab.uplink_text_changed.connect(lambda: told.append(1))
    boxes["op_marks"].setChecked(False)
    assert told == [1] and not AppSettings.get_uplink_text_part("op_marks")
    assert "op_marks" not in AppSettings.get_uplink_text_parts()
    tab.retranslate_ui()
    assert boxes["op_marks"].text() and boxes["op_marks"].toolTip()


@pytest.mark.parametrize("lang", sorted(p.name for p in LANGUAGES.iterdir() if p.is_dir()))
def test_every_language_has_the_words(lang):
    words = json.loads((LANGUAGES / lang / "ui.json").read_text(encoding="utf-8"))["enhancements"]
    for key in KEYS:
        leaf = words[key]
        assert leaf["ht"] or leaf["at"], (lang, key)
