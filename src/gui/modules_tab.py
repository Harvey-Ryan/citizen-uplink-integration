"""Modules tab: switch each part of the app on or off.

One row per ``src.uplink.modules.MODULES`` entry: its switch, what it covers
and what switching it does today (``module_gates.status``). A module that is
off starts nothing (docs/uplink/chunks/01-module-registry.md). The low-power
button switches off everything ``Module.low_power_off`` marks.

This tab only edits the switches (``ModuleSwitches``) and says so through
``switches_changed``; ``MainWindow`` runs the modules and applies the gates.
"""
from __future__ import annotations

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from src.gui.theme import host_in_scroll_area
from src.uplink import module_gates
from src.uplink.modules import MODULES, ModuleSwitches
from src.utils.i18n import tr

# A row's summary and note line up with the checkbox text, not its box.
CHECK_TEXT_INDENT = 22


class ModulesTab(QWidget):
    switches_changed = pyqtSignal()

    def __init__(self, switches: ModuleSwitches, parent=None):
        super().__init__(parent)
        self._switches = switches
        self._failed: dict = {}
        self.checks: dict = {}
        self._summaries: dict = {}
        self._notes: dict = {}

        body = QWidget()
        layout = QVBoxLayout(body)
        self._intro = QLabel()
        self._intro.setWordWrap(True)
        layout.addWidget(self._intro)

        buttons = QHBoxLayout()
        self.low_power_btn = QPushButton()
        self.low_power_btn.clicked.connect(self._on_low_power)
        buttons.addWidget(self.low_power_btn)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        self._low_power_note = QLabel()
        self._low_power_note.setWordWrap(True)
        layout.addWidget(self._low_power_note)

        for module in MODULES:
            check = QCheckBox()
            check.setObjectName(f"module_{module.key}")
            check.toggled.connect(lambda on, key=module.key: self._on_toggled(key, on))
            summary = QLabel()
            summary.setWordWrap(True)
            note = QLabel()
            note.setWordWrap(True)
            for label in (summary, note):
                label.setContentsMargins(CHECK_TEXT_INDENT, 0, 0, 0)
            layout.addWidget(check)
            layout.addWidget(summary)
            layout.addWidget(note)
            self.checks[module.key] = check
            self._summaries[module.key] = summary
            self._notes[module.key] = note
        layout.addStretch(1)

        host_in_scroll_area(self, body)
        self.refresh()
        self.retranslate_ui()

    def refresh(self) -> None:
        """Show the saved switches (without asking for a change)."""
        for module in MODULES:
            check = self.checks[module.key]
            check.blockSignals(True)
            switchable = module_gates.switchable(module.key)
            check.setChecked(self._switches.is_on(module.key) or not switchable)
            check.setEnabled(switchable)
            check.blockSignals(False)

    def set_failed(self, failed: dict) -> None:
        """Modules that would not start (key -> why), from ``ModuleHost.apply``."""
        self._failed = dict(failed)
        self._show_notes()

    def _on_toggled(self, key: str, on: bool) -> None:
        self._switches.set(key, on)
        self._low_power_note.setText("")
        self._show_notes()
        self.switches_changed.emit()

    def _on_low_power(self) -> None:
        changed = self._switches.low_power()
        self.refresh()
        self._low_power_note.setText(
            tr("modules.low_power_done", count=len(changed)) if changed
            else tr("modules.low_power_nothing"))
        self._show_notes()
        if changed:
            self.switches_changed.emit()

    def _show_notes(self) -> None:
        for module in MODULES:
            why = self._failed.get(module.key)
            if why:
                text = tr("modules.status_failed", why=why)
            else:
                status = module_gates.status(module.key, module.entry is not None)
                text = {
                    "always": tr("modules.status_always"),
                    "ready": tr("modules.status_ready"),
                }.get(status) or tr("modules.status_later")
            self._notes[module.key].setText(text)

    def retranslate_ui(self) -> None:
        self._intro.setText(tr("modules.intro"))
        self.low_power_btn.setText(tr("modules.low_power_btn"))
        self.low_power_btn.setToolTip(tr("modules.low_power_tip"))
        self._low_power_note.setText("")
        for module in MODULES:
            self.checks[module.key].setText(tr(f"modules.names.{module.key}"))
            self._summaries[module.key].setText(tr(f"modules.summaries.{module.key}"))
        self._show_notes()
