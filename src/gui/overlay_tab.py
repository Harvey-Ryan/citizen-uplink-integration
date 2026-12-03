"""Overlay page: start/stop and options for the Smart Citizen Overlay (SCO).

The rail's Overlay item shows it as a page of its own in both Simple and
Advanced (docs/ui-redesign/06-app-layout.md). The drawer box holds one table
of the drawer's sections: each one's name, whether it shows, and for an
overlay tab its hotkey. The ASOP switches (blueprint upload, alerts) live on
the Account page.

The switches persist through ``AppSettings.get_/set_sco_option``, and the
drawer position, the scan text size and the drawer hotkey through their own
getters and setters; this tab only edits them and says so. ``MainWindow``
owns the overlay itself and keeps this page's start button and the rail's
live dot in step.
"""
from __future__ import annotations

import logging

from PyQt6.QtCore import QEvent, QKeyCombination, Qt, pyqtSignal
from PyQt6.QtGui import QKeySequence
from PyQt6.QtWidgets import (
    QCheckBox, QFileDialog, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QSizePolicy, QVBoxLayout, QWidget,
)

from src.gui.combo_box import NoScrollComboBox
from src.gui.global_hotkey import HOTKEY_UNSUPPORTED, hotkey_text, windows_hotkey
from src.gui.theme import get_button_color, get_button_text_color, host_in_scroll_area
from src.gui.ui.tokens import MIN_TARGET
from src.utils import asop_tabs
from src.utils.i18n import tr
from src.utils.settings import AppSettings

logger = logging.getLogger(__name__)


DRAWER_SECTION_PREFIX = AppSettings.SCO_DRAWER_SECTION_PREFIX
ALERT_PREFIX = AppSettings.SCO_ALERT_PREFIX
SOUND_ALERT = ALERT_PREFIX + "sound"
# How far what hangs under a switch sits in, in its box: the scan decoder's
# text size and alerts, the drawer's sections, position and hotkey.
DRAWER_SECTION_INDENT = 22
# The hotkey box's width: room for a long combination such as Ctrl+Alt+Shift+F12.
HOTKEY_EDIT_WIDTH = 170
# The drawer table's first two columns: a section's name, then its switch.
SECTION_NAME_WIDTH = 150
SECTION_SHOWN_WIDTH = 70
# A tab hotkey refused in the setting: this, then the drawer or the tab it
# clashes with (asop_tabs.hotkey_clash).
CLASH_PREFIX = "clash:"
# A checkbox's indicator plus its gap: a switch's hint lines up with the
# checkbox text above it, not its box.
CHECK_TEXT_INDENT = 22


def hotkey_problem_text(problem: str) -> str:
    """The text for a ``global_hotkey`` problem (``HOTKEY_TAKEN``, ``HOTKEY_UNSUPPORTED``)."""
    return tr(f"overlay.hotkey_{problem}")


def _shown(sequence: str) -> str:
    """Portable text ("Ctrl+Alt+O") as the user's system names it."""
    return QKeySequence.fromString(sequence, QKeySequence.SequenceFormat.PortableText).toString(
        QKeySequence.SequenceFormat.NativeText)


_HELD = (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier
         | Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.MetaModifier)
# Each modifier key and the modifier it holds (AltGr is Ctrl+Alt on Windows).
_MODIFIER_KEYS = {
    Qt.Key.Key_Control: Qt.KeyboardModifier.ControlModifier,
    Qt.Key.Key_Alt: Qt.KeyboardModifier.AltModifier,
    Qt.Key.Key_Shift: Qt.KeyboardModifier.ShiftModifier,
    Qt.Key.Key_Meta: Qt.KeyboardModifier.MetaModifier,
    Qt.Key.Key_AltGr: Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier,
}


class HotkeyEdit(QLineEdit):
    """Records one key combination: click it, then press the keys together.

    The key is the Windows virtual key the press reports, not the character
    the keyboard layout makes of it (``global_hotkey.hotkey_text``), so
    Ctrl+Alt+O works where Ctrl+Alt is AltGr and makes "ó", and Ctrl+Shift+1
    where Shift+1 makes "!" (#523). While only modifiers are held it shows
    them ("Ctrl+Alt+"). Every key comes here, Tab and app shortcuts too,
    and nothing can be typed or pasted, so the Overlay tab's Clear button
    beside it empties it (``clear_hotkey``).
    ``recorded`` carries the new combination as portable text ("" when
    cleared), ``refused`` one ``windows_hotkey`` does not take: a key
    Windows has no hotkey code for (Esc, Enter), a dead key, a symbol
    another key also types, or a key other than an F key or Pause without
    Ctrl, Alt or Win (``global_hotkey.MODIFIERS_NEEDED``).
    """

    recorded = pyqtSignal(str)
    refused = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._sequence = ""
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.setAcceptDrops(False)
        self.setAttribute(Qt.WidgetAttribute.WA_InputMethodEnabled, False)

    def sequence(self) -> str:
        return self._sequence

    def set_sequence(self, sequence: str) -> None:
        """Show *sequence* (portable text) without announcing it."""
        self._sequence = sequence or ""
        self._show(_shown(self._sequence))

    def _show(self, text: str) -> None:
        self.blockSignals(True)
        self.setText(text)
        self.blockSignals(False)

    def event(self, event):
        if event.type() == QEvent.Type.ShortcutOverride:
            # The box takes every key, so no app shortcut fires instead.
            event.accept()
            return True
        if event.type() == QEvent.Type.KeyPress and event.key() in (Qt.Key.Key_Tab,
                                                                    Qt.Key.Key_Backtab):
            self.keyPressEvent(event)                 # a key, not a focus move
            return True
        return super().event(event)

    def keyPressEvent(self, event):  # noqa: N802 (Qt's name)
        own = _MODIFIER_KEYS.get(event.key())
        if own is not None:
            # Qt leaves a modifier key's own modifier out of its press, so
            # it is added back: what is held now, the key included.
            self._show_held((event.modifiers() | own) & _HELD)
            return
        virtual_key = event.nativeVirtualKey() or self._virtual_key_of(event)
        text = hotkey_text(event.modifiers(), virtual_key) if virtual_key else None
        if text is None:
            self.set_sequence(self._sequence)
            self.refused.emit()
            return
        self.set_sequence(text)
        self.recorded.emit(text)

    def keyReleaseEvent(self, event):  # noqa: N802 (Qt's name)
        own = _MODIFIER_KEYS.get(event.key())
        if own is not None:
            self._show_held(event.modifiers() & ~own & _HELD)   # that key is up now

    def _show_held(self, held: Qt.KeyboardModifier) -> None:
        """Modifiers held with no key yet ("Ctrl+Alt+"), or, when none is
        held any more, the saved combination again."""
        if not held:
            self.set_sequence(self._sequence)
            return
        self._show(QKeySequence(QKeyCombination(held, Qt.Key.Key_A)).toString(
            QKeySequence.SequenceFormat.NativeText)[:-1])

    @staticmethod
    def _virtual_key_of(event) -> int:
        """The virtual key for a press that carries none (another platform,
        or a press sent by code), worked out from Qt's key."""
        try:
            key = Qt.Key(event.key())
        except ValueError:
            return 0
        text = QKeySequence(QKeyCombination(event.modifiers(), key)).toString(
            QKeySequence.SequenceFormat.PortableText)
        keys = windows_hotkey(text)
        return keys[1] if keys else 0

    def clear_hotkey(self) -> None:
        """No hotkey: empty the box and say so with ``recorded("")``."""
        if not self._sequence:
            return
        self.set_sequence("")
        self.recorded.emit("")


def _switch_text(name: str, suffix: str = "") -> str:
    """A switch's text (or, with "_hint", its hint). The overlay tabs'
    drawer switches added with docs/overlay-tabs keep theirs in ``tabs``."""
    section = name[len(DRAWER_SECTION_PREFIX):] if name.startswith(DRAWER_SECTION_PREFIX) else ""
    if section in asop_tabs.TABS and section != "events":
        return tr(f"tabs.drawer.{section}{suffix}")
    return tr(f"overlay.{name}{suffix}")


class OverlayTab(QWidget):
    """Start/stop button plus one checkbox per SCO option, in a titled box
    per part: scan decoder, drawer, blueprints from Game.log."""

    overlay_toggled = pyqtSignal(bool)
    options_changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._checks: dict[str, QCheckBox] = {}
        self._hints: dict[str, QLabel] = {}
        self._section_names: dict[str, QLabel] = {}
        self.setup_ui()

    def setup_ui(self):
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        self._title_label = QLabel()
        self._title_label.setStyleSheet("font-weight: bold; font-size: 14px;")
        layout.addWidget(self._title_label)

        self._desc_label = QLabel()
        self._desc_label.setProperty("role", "secondary")
        self._desc_label.setStyleSheet("font-size: 11px;")
        self._desc_label.setWordWrap(True)
        layout.addWidget(self._desc_label)

        self._start_btn = QPushButton()
        self._start_btn.setCheckable(True)
        self.refresh_styles()
        self._start_btn.toggled.connect(self._on_start_toggled)
        start_row = QHBoxLayout()
        start_row.addWidget(self._start_btn)
        start_row.addStretch()
        layout.addLayout(start_row)

        # One titled box per part, as on the Config and Enhancements tabs
        # (#523): each part's switch first, what hangs under it indented.
        self._groups: dict[str, QGroupBox] = {}
        scan = self._group(layout, "scan_group")
        self._add_switch(scan, AppSettings.SCO_SCAN_DECODER)
        under = self._indented(scan)
        self._size_label, self._size_combo, row = self._picker_row(
            AppSettings.SCO_LABEL_SIZES, AppSettings.get_sco_label_size(),
            AppSettings.set_sco_label_size)
        under.addLayout(row)
        self._alerts_title = QLabel()
        under.addWidget(self._alerts_title)
        under.addLayout(self._switch_row(ALERT_PREFIX))
        self._sound_label, self._sound_combo, row = self._picker_row(
            AppSettings.SCO_ALERT_SOUNDS, AppSettings.get_sco_alert_sound(),
            AppSettings.set_sco_alert_sound)
        self._sound_preview = QPushButton()
        self._sound_preview.clicked.connect(self._preview_sound)
        row.insertWidget(2, self._sound_preview)
        under.addLayout(row)
        self._add_switch(under, AppSettings.SCO_ASOP_SIGNATURES)

        drawer = self._group(layout, "drawer_group")
        self._add_switch(drawer, AppSettings.SCO_DRAWER)
        under = self._indented(drawer)
        self._section_table(under)
        self._position_label, self._position_combo, row = self._picker_row(
            AppSettings.SCO_DRAWER_POSITIONS, AppSettings.get_sco_drawer_position(),
            AppSettings.set_sco_drawer_position)
        under.addLayout(row)
        under.addLayout(self._hotkey_row())
        under.addWidget(self._hotkey_hint)
        under.addWidget(self._hotkey_problem)
        self._usage_rows(under)

        self._add_switch(self._group(layout, "blueprint_watch_group"),
                         AppSettings.SCO_LIVE_BLUEPRINT_WATCH)

        layout.addStretch()

        for name in (AppSettings.SCO_SCAN_DECODER, AppSettings.SCO_DRAWER, SOUND_ALERT):
            self._checks[name].toggled.connect(self._sync_enabled)
        self._sync_enabled()

        host_in_scroll_area(self, content)

        self.retranslate_ui()

    def retranslate_ui(self) -> None:
        """Re-apply tr() to every text-bearing widget after a language switch."""
        self._title_label.setText(tr("overlay.title"))
        self._desc_label.setText(tr("overlay.desc"))
        self._sync_start_text()
        for name, box in self._groups.items():
            box.setTitle(tr(f"overlay.{name}"))
        for name, check in self._checks.items():
            hint = _switch_text(name, "_hint")
            if name in self._section_names:
                # A drawer table row: the name is its own label, the box is
                # named for a screen reader.
                section = _switch_text(name)
                self._section_names[name].setText(section)
                check.setAccessibleName(tr("overlay.section_shown_name", section=section))
                check.setToolTip(hint)
                continue
            check.setText(_switch_text(name))
            if name in self._hints:
                self._hints[name].setText(hint)
            else:
                check.setToolTip(hint)                # a switch in a row: no room under it
        for label, combo, title, item_prefix in (
                (self._position_label, self._position_combo, "overlay.drawer_position",
                 "overlay.position_"),
                (self._size_label, self._size_combo, "overlay.label_size", "overlay.size_"),
                (self._sound_label, self._sound_combo, "overlay.alert_sound_choice",
                 "overlay.sound_")):
            label.setText(tr(title))
            for i in range(combo.count()):
                combo.setItemText(i, tr(f"{item_prefix}{combo.itemData(i)}"))
        self._alerts_title.setText(tr("overlay.alerts_title"))
        self._sound_preview.setText(tr("overlay.sound_preview"))
        self._sound_preview.setToolTip(tr("overlay.sound_preview_hint"))
        self._hotkey_label.setText(tr("overlay.drawer_hotkey"))
        self._hotkey_clear.setText(tr("overlay.drawer_hotkey_clear"))
        self._hotkey_hint.setText(tr("overlay.drawer_hotkey_hint"))
        self._show_hotkey_problem()
        self._retranslate_overlay_tabs()

    def refresh_styles(self) -> None:
        """Re-apply the theme's button colours (MainWindow calls this after a
        live theme swap, with its toolbar buttons)."""
        self._start_btn.setStyleSheet(
            f"background-color: {get_button_color('open')}; "
            f"color: {get_button_text_color()}; font-weight: bold; padding: 6px;")

    def set_running(self, running: bool) -> None:
        """Mirror the overlay's state without asking for a change."""
        self._start_btn.blockSignals(True)
        self._start_btn.setChecked(running)
        self._start_btn.blockSignals(False)
        self._sync_start_text()

    def set_option(self, name: str, on: bool) -> None:
        """Mirror a switch changed elsewhere (the SCO drawer) without
        re-saving it or emitting ``options_changed``."""
        check = self._checks[name]
        check.blockSignals(True)
        check.setChecked(on)
        check.blockSignals(False)

    def _sync_start_text(self) -> None:
        key = "overlay.stop_btn" if self._start_btn.isChecked() else "overlay.start_btn"
        self._start_btn.setText(tr(key))

    def _on_start_toggled(self, on: bool) -> None:
        self._sync_start_text()
        self.overlay_toggled.emit(on)

    def _on_option_toggled(self, name: str, on: bool) -> None:
        AppSettings.set_sco_option(name, on)
        self.options_changed.emit()

    def _group(self, layout: QVBoxLayout, name: str) -> QVBoxLayout:
        """A titled box (``overlay.<name>``) added to *layout*; returns its layout."""
        box = QGroupBox()
        self._groups[name] = box
        layout.addWidget(box)
        return QVBoxLayout(box)

    @staticmethod
    def _indented(box: QVBoxLayout) -> QVBoxLayout:
        """A layout in *box* for what hangs under its switch, set in."""
        under = QVBoxLayout()
        under.setContentsMargins(DRAWER_SECTION_INDENT, 0, 0, 0)
        box.addLayout(under)
        return under

    def _new_switch(self, name: str) -> QCheckBox:
        check = QCheckBox()
        check.setChecked(AppSettings.get_sco_option(name))
        check.toggled.connect(lambda on, n=name: self._on_option_toggled(n, on))
        self._checks[name] = check
        return check

    def _add_switch(self, box: QVBoxLayout, name: str) -> None:
        """A switch with its hint under it."""
        box.addWidget(self._new_switch(name))
        hint = QLabel()
        hint.setProperty("role", "secondary")
        hint.setStyleSheet(f"font-size: 11px; margin-left: {CHECK_TEXT_INDENT}px;")
        hint.setWordWrap(True)
        box.addWidget(hint)
        self._hints[name] = hint

    def _switch_row(self, prefix: str) -> QHBoxLayout:
        """The switches named *prefix*..., side by side, in the settings' order
        (their hints become tooltips)."""
        row = QHBoxLayout()
        for name in AppSettings.SCO_OPTION_SETTING:
            if name.startswith(prefix):
                row.addWidget(self._new_switch(name))
                row.addSpacing(8)
        row.addStretch()
        return row

    def _picker_row(self, choices: tuple, current: str,
                    save) -> tuple[QLabel, NoScrollComboBox, QHBoxLayout]:
        """A label and a drop-down of *choices* (setting values; their texts
        come from ``retranslate_ui``). A pick is saved with *save* and
        announced with ``options_changed``."""
        label, combo = QLabel(), NoScrollComboBox()
        for choice in choices:
            combo.addItem("", choice)
        combo.setCurrentIndex(choices.index(current))
        combo.currentIndexChanged.connect(lambda index: self._on_pick(save, combo.itemData(index)))
        row = QHBoxLayout()
        row.addWidget(label)
        row.addWidget(combo)
        row.addStretch()
        return label, combo, row

    def _on_pick(self, save, value: str) -> None:
        save(value)
        self.options_changed.emit()

    def _preview_sound(self) -> None:
        """Play the sound picked for the "sound" alert, as a scan would."""
        from src.gui.sco_overlay import play_alert_sound
        play_alert_sound(self._sound_combo.currentData())

    def _hotkey_row(self) -> QHBoxLayout:
        """Drawer hotkey box (one key combination: a key with Ctrl, Alt or
        Win, and Shift if wanted, or an F key or Pause alone), with its hint
        and, when it cannot be used, why."""
        self._hotkey_label = QLabel()
        self._hotkey_edit = HotkeyEdit()
        self._hotkey_edit.setFixedWidth(HOTKEY_EDIT_WIDTH)
        self._hotkey_edit.set_sequence(AppSettings.get_sco_drawer_hotkey())
        self._hotkey_edit.recorded.connect(self._on_hotkey_recorded)
        self._hotkey_edit.refused.connect(lambda: self.set_hotkey_problem(HOTKEY_UNSUPPORTED))
        self._hotkey_hint = QLabel()
        self._hotkey_hint.setProperty("role", "secondary")
        self._hotkey_hint.setStyleSheet("font-size: 11px;")
        self._hotkey_hint.setWordWrap(True)
        self._hotkey_problem = QLabel()
        self._hotkey_problem.setStyleSheet("color: #ff9800; font-size: 11px;")
        self._hotkey_problem.setWordWrap(True)
        self._hotkey_problem.hide()
        self._problem = ""
        # The box takes every key as the hotkey, so this is how it is emptied.
        self._hotkey_clear = QPushButton()
        self._hotkey_clear.clicked.connect(self._hotkey_edit.clear_hotkey)
        row = QHBoxLayout()
        row.addWidget(self._hotkey_label)
        row.addWidget(self._hotkey_edit)
        row.addWidget(self._hotkey_clear)
        row.addStretch()
        return row

    def _on_hotkey_recorded(self, sequence: str) -> None:
        AppSettings.set_sco_drawer_hotkey(sequence)
        self.set_hotkey_problem("")
        self._sync_enabled()
        self.options_changed.emit()

    def set_hotkey_problem(self, problem: str) -> None:
        """Why the drawer hotkey is not in use (``global_hotkey.HOTKEY_TAKEN`` or
        ``HOTKEY_UNSUPPORTED``, each naming an ``overlay.hotkey_*`` text), or ""."""
        self._problem = problem
        self._show_hotkey_problem()

    def _show_hotkey_problem(self) -> None:
        if self._problem:
            self._hotkey_problem.setText(hotkey_problem_text(self._problem))
        self._hotkey_problem.setVisible(bool(self._problem))

    def _sync_enabled(self) -> None:
        """Grey out what hangs under a switch that is off (kept, not changed)."""
        decoder_on = self._checks[AppSettings.SCO_SCAN_DECODER].isChecked()
        drawer_on = self._checks[AppSettings.SCO_DRAWER].isChecked()
        for name, check in self._checks.items():
            for prefix, on in ((DRAWER_SECTION_PREFIX, drawer_on), (ALERT_PREFIX, decoder_on)):
                if name.startswith(prefix):
                    check.setEnabled(on)
        self._checks[AppSettings.SCO_ASOP_SIGNATURES].setEnabled(decoder_on)
        self._hints[AppSettings.SCO_ASOP_SIGNATURES].setEnabled(decoder_on)
        for widget in (self._size_label, self._size_combo, self._alerts_title):
            widget.setEnabled(decoder_on)
        # The sound picker hangs under the "Play a sound" switch.
        sound_on = decoder_on and self._checks[SOUND_ALERT].isChecked()
        for widget in (self._sound_label, self._sound_combo, self._sound_preview):
            widget.setEnabled(sound_on)
        for widget in (self._position_label, self._position_combo, self._hotkey_label,
                       self._hotkey_edit, self._hotkey_hint):
            widget.setEnabled(drawer_on)
        self._hotkey_clear.setEnabled(drawer_on and bool(self._hotkey_edit.sequence()))
        for tab, (label, edit, set_btn, clear_btn) in self._tab_rows.items():
            for widget in (label, edit, set_btn):
                widget.setEnabled(drawer_on)
            clear_btn.setEnabled(drawer_on and bool(edit.sequence()))
        for name in self._section_names:
            self._section_names[name].setEnabled(drawer_on)

    # ── Overlay tabs: hotkeys and usage counts (docs/overlay-tabs/spec.md) ──

    def _section_table(self, layout: QVBoxLayout) -> None:
        """The drawer's sections as one table (spec §4, app layout): a row per
        section with its name, whether it shows, and for an overlay tab its
        hotkey box, Set and Clear. An overlay tab's row shows once its page
        is built. It replaced a row of switches and a separate "Overlay tabs"
        box that listed the same tabs again."""
        self._tabs_box = QWidget()
        layout.addWidget(self._tabs_box)
        box = QVBoxLayout(self._tabs_box)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(2)
        header = QHBoxLayout()
        self._tab_hotkeys_title = QLabel()   # the "Hotkey" column's head
        self._section_head, self._shown_head = QLabel(), QLabel()
        for head, width in ((self._section_head, SECTION_NAME_WIDTH),
                            (self._shown_head, SECTION_SHOWN_WIDTH)):
            head.setFixedWidth(width)
        for head in (self._section_head, self._shown_head, self._tab_hotkeys_title):
            head.setProperty("role", "secondary")
            header.addWidget(head)
        header.addStretch()
        box.addLayout(header)
        self._tab_rows: dict[str, tuple[QLabel, HotkeyEdit, QPushButton, QPushButton]] = {}
        self._tab_row_widgets: dict[str, QWidget] = {}
        for name in AppSettings.SCO_OPTION_SETTING:
            if not name.startswith(DRAWER_SECTION_PREFIX):
                continue
            section = name[len(DRAWER_SECTION_PREFIX):]
            row_widget = QWidget()
            row = QHBoxLayout(row_widget)
            row.setContentsMargins(0, 0, 0, 0)
            label = QLabel()
            label.setFixedWidth(SECTION_NAME_WIDTH)
            self._section_names[name] = label
            check = self._new_switch(name)
            check.setFixedWidth(SECTION_SHOWN_WIDTH)
            check.setMinimumHeight(MIN_TARGET)
            row.addWidget(label)
            row.addWidget(check)
            if section in asop_tabs.TAB_ORDER:
                row.addWidget(self._tab_hotkey_cells(section, label, row))
                self._tab_row_widgets[section] = row_widget
            else:
                label.setBuddy(check)
            row.addStretch()
            row_widget.setVisible(asop_tabs.is_built(section)
                                  if section in asop_tabs.TABS else True)
            box.addWidget(row_widget)
        self._tab_hotkey_hint = QLabel()
        self._tab_hotkey_hint.setProperty("role", "secondary")
        self._tab_hotkey_hint.setWordWrap(True)
        box.addWidget(self._tab_hotkey_hint)
        self._tab_hotkey_problem = QLabel()
        self._tab_hotkey_problem.setStyleSheet(self._hotkey_problem.styleSheet()
                                               if hasattr(self, "_hotkey_problem")
                                               else "color: #ff9800; font-size: 11px;")
        self._tab_hotkey_problem.setWordWrap(True)
        self._tab_hotkey_problem.hide()
        box.addWidget(self._tab_hotkey_problem)
        self._tab_problems: dict[str, str] = {}

    def _tab_hotkey_cells(self, tab: str, label: QLabel, row: QHBoxLayout) -> QWidget:
        """An overlay tab's hotkey box with its Set and Clear buttons, full
        target size (the small targets were an open spec §10 finding)."""
        edit = HotkeyEdit()
        edit.setFixedWidth(HOTKEY_EDIT_WIDTH)
        edit.setMinimumHeight(MIN_TARGET)
        edit.set_sequence(AppSettings.get_sco_tab_hotkey(tab))
        label.setBuddy(edit)
        edit.recorded.connect(lambda seq, t=tab: self._on_tab_hotkey_recorded(t, seq))
        edit.refused.connect(lambda t=tab: self.set_tab_hotkey_problem(t, HOTKEY_UNSUPPORTED))
        set_btn, clear_btn = QPushButton(), QPushButton()
        # "Set" puts the keyboard in the box: the next combination is the hotkey.
        set_btn.clicked.connect(
            lambda _=False, e=edit: e.setFocus(Qt.FocusReason.TabFocusReason))
        clear_btn.clicked.connect(edit.clear_hotkey)
        cells = QWidget()
        inner = QHBoxLayout(cells)
        inner.setContentsMargins(0, 0, 0, 0)
        for widget in (edit, set_btn, clear_btn):
            if widget is not edit:
                widget.setMinimumHeight(MIN_TARGET)
                # Sized to their text, so the row does not stretch them.
                widget.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            inner.addWidget(widget)
        self._tab_rows[tab] = (label, edit, set_btn, clear_btn)
        return cells

    def _usage_rows(self, layout: QVBoxLayout) -> None:
        """The opt-in tab usage switch with its Export button (spec §4, §5)."""
        self._usage_check = QCheckBox()
        self._usage_check.setChecked(AppSettings.get_tab_usage_enabled())
        self._usage_check.toggled.connect(self._on_usage_toggled)
        layout.addWidget(self._usage_check)
        self._usage_hint = QLabel()
        self._usage_hint.setProperty("role", "secondary")
        self._usage_hint.setWordWrap(True)
        layout.addWidget(self._usage_hint)
        self._usage_export = QPushButton()
        self._usage_export.clicked.connect(self._export_usage)
        self._usage_status = QLabel()
        self._usage_status.setWordWrap(True)
        self._usage_status.hide()
        row = QHBoxLayout()
        row.addWidget(self._usage_export)
        row.addWidget(self._usage_status, 1)
        layout.addLayout(row)

    def _retranslate_overlay_tabs(self) -> None:
        self._section_head.setText(tr("overlay.sections_section"))
        self._shown_head.setText(tr("overlay.sections_shown"))
        self._tab_hotkeys_title.setText(tr("overlay.sections_hotkey"))
        for tab, (label, edit, set_btn, clear_btn) in self._tab_rows.items():
            name = tr(f"tabs.section.{tab}")
            edit.setAccessibleName(tr("tabs.hotkeys.box_name", tab=name))
            set_btn.setText(tr("tabs.hotkeys.set"))
            set_btn.setAccessibleName(tr("tabs.hotkeys.set_name", tab=name))
            clear_btn.setText(tr("tabs.hotkeys.clear"))
            clear_btn.setAccessibleName(tr("tabs.hotkeys.clear_name", tab=name))
        self._tab_hotkey_hint.setText(tr("tabs.hotkeys.hint"))
        self._show_tab_hotkey_problem()
        self._usage_check.setText(tr("tabs.usage.switch"))
        self._usage_hint.setText(tr("tabs.usage.hint"))
        self._usage_export.setText(tr("tabs.usage.export"))

    def _on_tab_hotkey_recorded(self, tab: str, sequence: str) -> None:
        """Save a tab's hotkey, unless it clashes with the drawer hotkey or
        another tab's (spec §4): then the box goes back and says why."""
        saved = AppSettings.get_sco_tab_hotkeys()
        clash = asop_tabs.hotkey_clash(tab, sequence, AppSettings.get_sco_drawer_hotkey(), saved)
        if clash:
            self._tab_rows[tab][1].set_sequence(saved.get(tab, ""))
            self.set_tab_hotkey_problem(tab, CLASH_PREFIX + clash)
            return
        AppSettings.set_sco_tab_hotkey(tab, sequence)
        self.set_tab_hotkey_problem(tab, "")
        self._sync_enabled()
        self.options_changed.emit()

    def set_tab_hotkey_problem(self, tab: str, problem: str) -> None:
        """Why *tab*'s hotkey is not in use: a ``global_hotkey`` problem,
        ``asop_tabs.HOTKEY_CLASH``, ``CLASH_PREFIX`` + what it clashes
        with, or "" for none."""
        self._tab_problems[tab] = problem
        self._show_tab_hotkey_problem()

    def _tab_problem_text(self, problem: str) -> str:
        if problem.startswith(CLASH_PREFIX):
            other = problem[len(CLASH_PREFIX):]
            if other == asop_tabs.CLASH_DRAWER:
                return tr("tabs.hotkeys.clash_drawer")
            return tr("tabs.hotkeys.clash_tab", tab=tr(f"tabs.section.{other}"))
        if problem == asop_tabs.HOTKEY_CLASH:
            return tr("tabs.hotkeys.clash")
        return hotkey_problem_text(problem)

    def _show_tab_hotkey_problem(self) -> None:
        lines = [f"{tr(f'tabs.section.{tab}')}: {self._tab_problem_text(problem)}"
                 for tab, problem in self._tab_problems.items() if problem]
        self._tab_hotkey_problem.setText("\n".join(lines))
        self._tab_hotkey_problem.setVisible(bool(lines))

    def _on_usage_toggled(self, on: bool) -> None:
        AppSettings.set_tab_usage_enabled(on)
        self.options_changed.emit()

    def _ask_save_path(self, suggested: str) -> str:
        path, _ = QFileDialog.getSaveFileName(self, tr("tabs.usage.export"), suggested,
                                              "CSV (*.csv)")
        return path

    def _export_usage(self) -> None:
        """"Export usage summary": the per-day CSV of tab_usage.jsonl."""
        from pathlib import Path

        from src.utils import tab_usage
        logs = AppSettings.get_logs_dir()
        target = self._ask_save_path(str(logs / tab_usage.CSV_NAME))
        if not target:
            return
        try:
            rows = tab_usage.export_csv(logs / tab_usage.FILE_NAME, Path(target))
        except OSError as exc:
            logger.warning("Tab usage: could not export to %s: %s", target, exc)
            self._usage_status.setText(tr("tabs.usage.export_failed"))
        else:
            self._usage_status.setText(tr("tabs.usage.exported", n=rows, path=target))
        self._usage_status.show()
