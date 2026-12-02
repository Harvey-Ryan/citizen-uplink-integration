"""The dialog that shows the ASOP sign-in code (D2).

Not modal, so Smart Citizen stays usable while the player approves the
code on ASOP's website. Shows the code large, a button that opens ASOP's
approve page again, and Cancel, which ``MainWindow`` turns into a stop of
the sign-in worker. The page address comes from ``asop_link.link_page_url``,
never from the server.
"""

from __future__ import annotations

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QPushButton, QVBoxLayout

from src.utils.i18n import tr


class AsopSignInDialog(QDialog):
    def __init__(self, user_code: str, url: str, parent=None):
        super().__init__(parent)
        self.setModal(False)
        self.setWindowTitle(tr("asop.sign_in_title"))
        self.url = url
        lay = QVBoxLayout(self)
        intro = QLabel(tr("asop.sign_in_body"))
        intro.setWordWrap(True)
        lay.addWidget(intro)
        self.code_label = QLabel(user_code)
        self.code_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.code_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.code_label.setStyleSheet("font-size: 28px; font-weight: bold; letter-spacing: 4px;")
        lay.addWidget(self.code_label)
        hint = QLabel(tr("asop.sign_in_hint"))
        hint.setWordWrap(True)
        hint.setProperty("role", "secondary")
        lay.addWidget(hint)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.open_btn = QPushButton(tr("asop.sign_in_open"))
        buttons.addButton(self.open_btn, QDialogButtonBox.ButtonRole.ActionRole)
        self.open_btn.clicked.connect(self.open_page)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        self.setMinimumWidth(380)

    def open_page(self) -> None:
        QDesktopServices.openUrl(QUrl(self.url))
