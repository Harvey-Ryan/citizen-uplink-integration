"""The eight components (docs/ui-redesign/03-spec.md §4).

BASE-BRANCH CONTRACT. The public names, constructor arguments, signals and
methods below are the API the Login, Home and Navigation branches build
against. The Design-system branch owns the look and may change internals
freely, but a change to this API is a deviation (spec §7).

Every component takes ``in_overlay``: True gives NoFocus (the overlay never
takes the keyboard, src/gui/CLAUDE.md, #523) and compact sizes.
Styling comes only from ``src.gui.ui.qss``, keyed on object names and the
``variant``/``kind``/``density`` dynamic properties set here.
"""
from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from src.gui.ui import tokens as t


def _focus(widget: QWidget, in_overlay: bool) -> None:
    widget.setFocusPolicy(Qt.FocusPolicy.NoFocus if in_overlay else Qt.FocusPolicy.StrongFocus)


def _label(text: str, role: str, parent=None) -> QLabel:
    lab = QLabel(text, parent)
    lab.setProperty("type", role)  # caption | body | label | title | heading | display
    lab.setWordWrap(True)
    lab.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
    return lab


# 1 ─────────────────────────────────────────────────────────────────────────
class Button(QPushButton):
    """variant: "primary" | "secondary" | "quiet". One primary per view."""

    def __init__(self, text: str = "", variant: str = "secondary", in_overlay: bool = False, parent=None):
        super().__init__(text, parent)
        self.setObjectName("uiButton")
        self.setProperty("variant", variant)
        self.setMinimumHeight(t.MIN_TARGET)
        self.setAccessibleName(text)
        self.setAutoDefault(False)
        _focus(self, in_overlay)

    def setText(self, text: str) -> None:  # noqa: N802 (Qt's name)
        super().setText(text)
        self.setAccessibleName(text)


# 2 ─────────────────────────────────────────────────────────────────────────
class NavItem(QPushButton):
    def __init__(self, key: str, glyph: str, label: str, parent=None):
        super().__init__(parent)
        self.key, self.glyph, self.label = key, glyph, label
        self.setObjectName("uiNavItem")
        self.setCheckable(True)
        self.setAccessibleName(label)
        self.setMinimumHeight(t.ROW_H["comfortable"])
        self.set_labelled(True)

    def set_labelled(self, labelled: bool) -> None:
        self.setText(f"{self.glyph}  {self.label}" if labelled else self.glyph)
        self.setToolTip("" if labelled else self.label)


class NavRail(QFrame):
    """Vertical navigation. ``current_changed(key)`` when the user picks an item."""

    current_changed = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("uiNavRail")
        self._items: dict[str, NavItem] = {}
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(t.SM, t.LG, t.SM, t.LG)
        self._layout.setSpacing(t.XS)
        self._top = QVBoxLayout()
        self._bottom = QVBoxLayout()
        self._layout.addLayout(self._top)
        self._layout.addStretch(1)
        self._layout.addLayout(self._bottom)
        self.setFixedWidth(t.RAIL_W_LABELLED)

    def add_item(self, key: str, glyph: str, label: str, bottom: bool = False) -> NavItem:
        item = NavItem(key, glyph, label, self)
        item.clicked.connect(lambda _=False, k=key: self._pick(k))
        (self._bottom if bottom else self._top).addWidget(item)
        self._items[key] = item
        return item

    def item(self, key: str) -> NavItem:
        return self._items[key]

    def keys(self) -> list[str]:
        return list(self._items)

    def set_current(self, key: str) -> None:
        for k, it in self._items.items():
            it.setChecked(k == key)
            it.setAccessibleDescription("current" if k == key else "")

    def current(self) -> Optional[str]:
        return next((k for k, it in self._items.items() if it.isChecked()), None)

    def set_labelled(self, labelled: bool) -> None:
        for it in self._items.values():
            it.set_labelled(labelled)
        self.setFixedWidth(t.RAIL_W_LABELLED if labelled else t.RAIL_W_COLLAPSED)

    def _pick(self, key: str) -> None:
        self.set_current(key)
        self.current_changed.emit(key)


# 7 ─────────────────────────────────────────────────────────────────────────
class FreshnessLine(QLabel):
    """"Updated 2 min ago" / stale form. ``set_age(seconds, stale, offline_at)``."""

    def __init__(self, in_overlay: bool = False, parent=None):
        super().__init__(parent)
        self.setObjectName("uiFreshness")
        self.setProperty("type", "caption")
        self.setProperty("stale", False)

    def set_text(self, text: str, stale: bool = False) -> None:
        self.setText(f"{t.GLYPH['stale']} {text}" if stale else text)
        self.setProperty("stale", stale)
        self.style().unpolish(self)
        self.style().polish(self)


# 6 ─────────────────────────────────────────────────────────────────────────
STATE_KINDS = ("loading", "empty", "error", "stale", "expired", "locked", "needs_scope", "signed_out")


class StateMessage(QFrame):
    """Glyph + title + body + optional action. ``action_triggered`` on click."""

    action_triggered = pyqtSignal()

    def __init__(self, in_overlay: bool = False, parent=None):
        super().__init__(parent)
        self.setObjectName("uiState")
        self._in_overlay = in_overlay
        lay = QVBoxLayout(self)
        lay.setContentsMargins(t.LG, t.LG, t.LG, t.LG)
        lay.setSpacing(t.SM)
        self.glyph = _label("", "title", self)
        self.title = _label("", "label", self)
        self.body = _label("", "body", self)
        self.body.setProperty("muted", True)
        self.action = Button("", "secondary", in_overlay, self)
        self.action.clicked.connect(self.action_triggered)
        for w in (self.glyph, self.title, self.body):
            lay.addWidget(w)
        lay.addWidget(self.action, 0, Qt.AlignmentFlag.AlignLeft)
        self.kind = ""

    def show_state(self, kind: str, title: str, body: str = "", action: str = "") -> None:
        assert kind in STATE_KINDS, kind
        self.kind = kind
        self.setProperty("kind", kind)
        self.glyph.setText(t.GLYPH.get(kind, ""))
        self.glyph.setVisible(bool(t.GLYPH.get(kind)))
        self.title.setText(title)
        self.body.setText(body)
        self.body.setVisible(bool(body))
        self.action.setText(action)
        self.action.setVisible(bool(action))
        self.setAccessibleName(f"{title}. {body}".strip())


# 5 ─────────────────────────────────────────────────────────────────────────
class Badge(QLabel):
    """Small status word. ``tone``: "neutral" | "accent" (accent only for Live)."""

    def __init__(self, text: str = "", tone: str = "neutral", parent=None):
        super().__init__(text, parent)
        self.setObjectName("uiBadge")
        self.setProperty("tone", tone)
        self.setProperty("type", "caption")
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)


# 4 ─────────────────────────────────────────────────────────────────────────
class ListRow(QFrame):
    """primary / secondary / trailing meta / leading glyph / badges.
    ``activated`` when clicked (or Enter while focused) if ``actionable``."""

    activated = pyqtSignal()

    def __init__(self, primary: str, secondary: str = "", meta: str = "", glyph: str = "",
                 badges: tuple[str, ...] = (), actionable: bool = False,
                 density: str = "comfortable", in_overlay: bool = False, parent=None):
        super().__init__(parent)
        self.setObjectName("uiRow")
        self.setProperty("density", density)
        self.setMinimumHeight(t.ROW_H[density])
        self.actionable = actionable
        if actionable:
            _focus(self, in_overlay)
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(t.MD, t.XS, t.MD, t.XS)
        lay.setSpacing(t.MD)
        self.glyph = _label(glyph, "label", self)
        self.glyph.setVisible(bool(glyph))
        lay.addWidget(self.glyph)
        col = QVBoxLayout()
        col.setSpacing(0)
        self.primary = _label(primary, "label", self)
        self.secondary = _label(secondary, "caption", self)
        self.secondary.setProperty("muted", True)
        self.secondary.setVisible(bool(secondary))
        col.addWidget(self.primary)
        col.addWidget(self.secondary)
        lay.addLayout(col, 1)
        self.badges = [Badge(b, "accent" if b == "Live" else "neutral", self) for b in badges]
        for b in self.badges:
            lay.addWidget(b)
        self.meta = _label(meta, "caption", self)
        self.meta.setProperty("muted", True)
        self.meta.setVisible(bool(meta))
        lay.addWidget(self.meta)
        self.setAccessibleName(", ".join(x for x in (primary, secondary, *badges, meta) if x))

    def mouseReleaseEvent(self, event):  # noqa: N802
        if self.actionable and event.button() == Qt.MouseButton.LeftButton:
            self.activated.emit()
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):  # noqa: N802
        if self.actionable and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.activated.emit()
            return
        super().keyPressEvent(event)


# 8 ─────────────────────────────────────────────────────────────────────────
class Skeleton(QWidget):
    """``rows`` placeholder rows while the first fetch runs. No animation."""

    def __init__(self, rows: int = 3, density: str = "comfortable", parent=None):
        super().__init__(parent)
        self.setObjectName("uiSkeleton")
        self.setAccessibleName("Loading")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(t.SM)
        for _ in range(rows):
            bar = QFrame(self)
            bar.setObjectName("uiSkeletonRow")
            bar.setFixedHeight(t.ROW_H[density] - t.SM)
            lay.addWidget(bar)


# 3 ─────────────────────────────────────────────────────────────────────────
class Panel(QFrame):
    """Titled section: title + FreshnessLine, a body that shows rows, a
    Skeleton or a StateMessage, and one footer action.

    ``state_action`` re-emits the StateMessage action; ``footer_action`` the
    footer button.
    """

    state_action = pyqtSignal(str)  # the state kind whose action was clicked
    footer_action = pyqtSignal()

    def __init__(self, title: str, density: str = "comfortable", in_overlay: bool = False, parent=None):
        super().__init__(parent)
        self.setObjectName("uiPanel")
        self.setProperty("density", density)
        self.density, self.in_overlay = density, in_overlay
        lay = QVBoxLayout(self)
        pad = t.LG if density == "compact" else t.XL
        lay.setContentsMargins(pad, pad, pad, pad)
        lay.setSpacing(t.SM)
        self.title = _label(title, "title", self)
        self.title.setAccessibleName(title)
        self.freshness = FreshnessLine(in_overlay, self)
        lay.addWidget(self.title)
        lay.addWidget(self.freshness)
        self.body = QVBoxLayout()
        self.body.setSpacing(t.XS)
        lay.addLayout(self.body, 1)
        self.note = _label("", "caption", self)
        self.note.setProperty("muted", True)
        self.note.hide()
        lay.addWidget(self.note)
        self.footer = Button("", "quiet", in_overlay, self)
        self.footer.clicked.connect(self.footer_action)
        self.footer.hide()
        lay.addWidget(self.footer, 0, Qt.AlignmentFlag.AlignLeft)
        self.state = StateMessage(in_overlay, self)
        self.state.action_triggered.connect(lambda: self.state_action.emit(self.state.kind))
        self.skeleton = Skeleton(3, density, self)
        self.rows: list[ListRow] = []

    def _clear(self) -> None:
        for r in self.rows:
            r.deleteLater()
        self.rows = []
        for w in (self.state, self.skeleton):
            self.body.removeWidget(w)
            w.hide()

    def show_rows(self, rows: list[ListRow], note: str = "") -> None:
        self._clear()
        for r in rows:
            r.setParent(self)
            self.body.addWidget(r)
            r.show()
        self.rows = rows
        self.body.addStretch(0)
        self.note.setText(note)
        self.note.setVisible(bool(note))

    def show_loading(self) -> None:
        self._clear()
        self.body.addWidget(self.skeleton)
        self.skeleton.show()
        self.note.hide()

    def show_state(self, kind: str, title: str, body: str = "", action: str = "") -> None:
        self._clear()
        self.state.show_state(kind, title, body, action)
        self.body.addWidget(self.state)
        self.state.show()
        self.note.hide()

    def set_footer(self, text: str) -> None:
        self.footer.setText(text)
        self.footer.setVisible(bool(text))


__all__ = [
    "Badge", "Button", "FreshnessLine", "ListRow", "NavItem", "NavRail", "Panel",
    "Skeleton", "StateMessage", "STATE_KINDS",
]


