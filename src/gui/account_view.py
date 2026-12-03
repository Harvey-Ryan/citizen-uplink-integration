"""Account: who is signed in, their ASOP servers and tiers, the "Show me as
in game" switch, and Sign out (docs/ui-redesign/03-spec.md §2).

Owned by the Home branch. MainWindow builds it in ``_build_home_page`` as
``self._account_view``; the Navigation branch places it on the Account page.
``sign_out_requested`` goes to ``MainWindow._on_asop_sign_out``;
``sharing_changed`` to ``home_workers.HomeFeed.set_sharing``, which saves
it (``AppSettings.set_asop_presence_sharing``) and tells the heartbeat.
Module switches are shown, not changed: a server's managers set them on
ASOP's website.
"""
from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from src.gui.ui import tokens as t
from src.gui.ui.components import Button, ListRow
from src.utils import asop_home as h
from src.utils.i18n import tr

TIER_KEY = {h.T2_MEMBER: "member", h.T3_VIEWER: "viewer", h.T4_ORGANIZER: "creator",
            h.T5_OFFICER: "manager"}


def _label(text: str, role: str, parent=None, muted: bool = False) -> QLabel:
    lab = QLabel(text, parent)
    lab.setProperty("type", role)
    lab.setProperty("muted", muted)
    lab.setWordWrap(True)
    return lab


class AccountView(QWidget):
    sign_out_requested = pyqtSignal()
    sharing_changed = pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("uiAccount")
        self._username: str | None = None
        self._access: h.Access | None = None
        self._sharing = False
        self._needs_scope = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(t.XL, t.XL, t.XL, t.XL)
        lay.setSpacing(t.LG)
        self.heading = _label("", "heading", self)
        self.name = _label("", "body", self, muted=True)
        lay.addWidget(self.heading)
        lay.addWidget(self.name)

        self.servers_title = _label("", "title", self)
        lay.addWidget(self.servers_title)
        self.servers_box = QVBoxLayout()
        self.servers_box.setSpacing(t.XS)
        lay.addLayout(self.servers_box)
        self.server_rows: list[QWidget] = []

        # The switch's words are a design-system label (the stylesheet colours
        # QLabels, not check box text); a click on them toggles it too.
        share_row = QHBoxLayout()
        share_row.setSpacing(t.SM)
        self.share = QCheckBox(self)
        self.share.setObjectName("uiSwitch")
        self.share.setMinimumSize(t.MIN_TARGET, t.MIN_TARGET)
        self.share.toggled.connect(self._on_share)
        self.share_label = _label("", "label", self)
        self.share_label.mouseReleaseEvent = lambda _e: (
            self.share.isEnabled() and self.share.toggle())
        share_row.addWidget(self.share)
        share_row.addWidget(self.share_label, 1)
        lay.addLayout(share_row)
        self.share_hint = _label("", "caption", self, muted=True)
        lay.addWidget(self.share_hint)

        self.sign_out = Button("", "secondary", False, self)
        self.sign_out.clicked.connect(self.sign_out_requested)
        lay.addWidget(self.sign_out, 0, Qt.AlignmentFlag.AlignLeft)
        lay.addStretch(1)
        self.retranslate_ui()

    def set_account(self, username: str | None, access: h.Access | None, sharing: bool,
                    needs_scope: bool = False) -> None:
        """*username* None: signed out."""
        self._username, self._access = username, access
        self._sharing, self._needs_scope = sharing, needs_scope
        self._draw()

    def retranslate_ui(self) -> None:
        self.heading.setText(tr("home.account.title"))
        self.servers_title.setText(tr("home.account.servers"))
        self.sign_out.setText(tr("home.account.sign_out"))
        self.share_label.setText(tr("home.account.share"))
        self.share.setAccessibleName(self.share_label.text())
        self._draw()

    def _on_share(self, on: bool) -> None:
        if on != self._sharing:
            self._sharing = on
            self.sharing_changed.emit(on)

    def _draw(self) -> None:
        signed_in = self._username is not None
        self.name.setText(tr("home.account.signed_in_as", name=self._username)
                          if signed_in else tr("home.account.signed_out"))
        self.share.blockSignals(True)
        self.share.setChecked(self._sharing)
        self.share.blockSignals(False)
        self.share.setEnabled(signed_in and not self._needs_scope)
        self.share_hint.setText(tr("home.account.share_needs_scope") if self._needs_scope
                                else tr("home.account.share_hint"))
        self.sign_out.setVisible(signed_in)
        for row in self.server_rows:
            self.servers_box.removeWidget(row)
            row.deleteLater()
        self.server_rows = []
        servers = self._access.servers if (signed_in and self._access) else ()
        self.servers_title.setVisible(signed_in)
        if signed_in and self._access is not None and not servers:
            # No servers because Discord would not say is not "outsider".
            text = tr("home.account.discord_busy" if self._access.servers_unavailable
                      else "home.state.outsider")
            row = _label(text, "body", self, muted=True)
            self.servers_box.addWidget(row)
            self.server_rows.append(row)
        for s in servers:
            modules = " · ".join((
                tr("home.account.events_on" if s.events else "home.account.events_off"),
                tr("home.account.loot_on" if s.loot else "home.account.loot_off")))
            row = ListRow(s.name, modules, tr(f"home.tier.{TIER_KEY[s.tier]}"),
                          badges=(s.tag,) if s.tag else (), parent=self)
            self.servers_box.addWidget(row)
            self.server_rows.append(row)
        if servers and self._access.servers_unavailable:
            row = _label(tr("home.note.servers_unavailable"), "caption", self, muted=True)
            self.servers_box.addWidget(row)
            self.server_rows.append(row)


__all__ = ["AccountView"]
