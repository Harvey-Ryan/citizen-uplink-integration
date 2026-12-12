"""The eight components (docs/ui-redesign/03-spec.md §4).

BASE-BRANCH CONTRACT. The public names, constructor arguments, signals and
methods below are the API the Login, Home and Navigation branches build
against. The Design-system branch owns the look and may change internals
freely, but a change to this API is a deviation (spec §7).

Every component takes ``in_overlay``: True gives NoFocus (the overlay never
takes the keyboard, src/gui/CLAUDE.md, #523) and compact sizes.
Styling comes only from ``src.gui.ui.qss``, keyed on object names and the
``variant``/``kind``/``density`` dynamic properties set here.

The focus ring (2 px accent with a 2 px gap) is painted here, because a
stylesheet has no outline. It shows only for keyboard focus (Tab, Backtab
or a shortcut), never for a click or focus set by code. Its colours come from the stylesheet through
the ``ringColor`` and ``ringGap`` properties, so no colour is set in code.
"""
from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import QRectF, QSize, Qt, pyqtProperty, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (
    QBoxLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QStyle,
    QStyleOptionButton,
    QStylePainter,
    QVBoxLayout,
    QWidget,
)

from src.gui.ui import tokens as t
from src.utils.i18n import tr


def _focus(widget: QWidget, in_overlay: bool) -> None:
    widget.setFocusPolicy(Qt.FocusPolicy.NoFocus if in_overlay else Qt.FocusPolicy.StrongFocus)


def _label(text: str, role: str, parent=None) -> QLabel:
    lab = QLabel(text, parent)
    lab.setProperty("type", role)  # caption | body | label | title | heading | display
    lab.setWordWrap(True)
    lab.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
    return lab


def _repolish(widget: QWidget) -> None:
    """Re-read the stylesheet after a property change, children included."""
    style = widget.style()
    for w in (widget, *widget.findChildren(QWidget)):
        style.unpolish(w)
        style.polish(w)
    widget.update()


class _CutText:
    """For a widget whose ``_shown()`` cuts its ``text()`` to fit: the whole
    text is its tooltip while it is shown cut. Only while visible: a hidden
    widget has no laid-out width yet, so it never keeps a tip (one left from
    before a language switch would show the old language)."""

    def _update_tip(self) -> None:
        cut = self.isVisible() and self._shown() != self.text()
        self.setToolTip(self.text() if cut else "")

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self._update_tip()

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        self._update_tip()


class _ElidedLabel(_CutText, QLabel):
    """One line of text that ends in "…" when it does not fit (``elide``:
    Qt.TextElideMode, ElideRight by default).

    ``text()`` keeps the whole text; the tooltip shows it when cut. It never
    asks for more than a few characters' width, so it never sets how wide
    its row, panel or the overlay drawer must be: a wider font (Segoe UI on
    Windows) or a longer translation cuts the text instead.
    """

    def __init__(self, text: str, role: str, parent=None,
                 elide: Qt.TextElideMode = Qt.TextElideMode.ElideRight):
        super().__init__(text, parent)
        self.elide = elide
        self.setProperty("type", role)
        self.setWordWrap(False)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        hint = super().minimumSizeHint()
        least = self.fontMetrics().horizontalAdvance("M…")
        return QSize(min(hint.width(), least), hint.height())

    def _shown(self) -> str:
        width = self.contentsRect().width()
        return self.fontMetrics().elidedText(self.text(), self.elide, width)

    def setText(self, text: str) -> None:  # noqa: N802 (Qt's name)
        super().setText(text)
        self._update_tip()

    def paintEvent(self, event):  # noqa: N802
        rect = self.contentsRect()
        shown = self._shown()
        painter = QPainter(self)
        painter.setFont(self.font())
        painter.setPen(self.palette().color(self.foregroundRole()))
        horizontal = self.alignment() & Qt.AlignmentFlag.AlignHorizontal_Mask
        painter.drawText(rect, int(Qt.AlignmentFlag.AlignVCenter | horizontal), shown)


# ── Focus ring ──────────────────────────────────────────────────────────────
def _colour_property(attr: str):
    def get(self) -> QColor:
        return getattr(self, attr, QColor(Qt.GlobalColor.transparent))

    def put(self, value) -> None:
        setattr(self, attr, QColor(value))
        self.update()

    return pyqtProperty(QColor, get, put)


# Focus reasons that show the ring: the keyboard moved it there.
_RING_REASONS = (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason,
                 Qt.FocusReason.ShortcutFocusReason)
# Focus coming back (the window or a popup closing) keeps how it first came.
_RETURN_REASONS = (Qt.FocusReason.ActiveWindowFocusReason, Qt.FocusReason.PopupFocusReason)


def _focus_visible(widget: QWidget) -> bool:
    """Focus the keyboard moved here (Tab, Backtab, a shortcut), not a click
    or code."""
    return widget.hasFocus() and getattr(widget, "_keyboard_focus", False)


def _note_focus_in(widget: QWidget, event) -> None:
    reason = event.reason()
    if reason in _RETURN_REASONS:
        return
    widget._keyboard_focus = reason in _RING_REASONS


def _paint_ring(widget: QWidget, ring: QColor, gap: Optional[QColor] = None) -> None:
    """2 px ring at the widget's edge; with ``gap``, a 2 px band of the
    background inside it, so the ring stands off a filled button."""
    if not _focus_visible(widget):
        return
    painter = QPainter(widget)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    half = t.FOCUS_RING / 2
    rect = QRectF(widget.rect()).adjusted(half, half, -half, -half)
    if gap is not None and gap.alpha():
        painter.setPen(QPen(gap, t.FOCUS_RING))
        inner = rect.adjusted(t.FOCUS_RING, t.FOCUS_RING, -t.FOCUS_RING, -t.FOCUS_RING)
        painter.drawRoundedRect(inner, max(t.RADIUS_SM - t.FOCUS_RING, 1), max(t.RADIUS_SM - t.FOCUS_RING, 1))
    painter.setPen(QPen(ring, t.FOCUS_RING))
    painter.drawRoundedRect(rect, t.RADIUS_SM, t.RADIUS_SM)


# 1 ─────────────────────────────────────────────────────────────────────────
class Button(_CutText, QPushButton):
    """variant: "primary" | "secondary" | "quiet". One primary per view."""

    ringColor = _colour_property("_ring")
    ringGap = _colour_property("_gap")

    def __init__(self, text: str = "", variant: str = "secondary", in_overlay: bool = False, parent=None):
        super().__init__(text, parent)
        self.setObjectName("uiButton")
        self.setProperty("variant", variant)
        self.setProperty("compact", in_overlay)
        self.setMinimumHeight(t.MIN_TARGET if in_overlay else t.BUTTON_H)
        self.setAccessibleName(text)
        self.setAutoDefault(False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        # Its full width when there is room; less (the text cut with "…",
        # whole in the tooltip and the accessible name) when there is not,
        # so a long label never sets how wide the overlay drawer must be.
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        _focus(self, in_overlay)

    def setText(self, text: str) -> None:  # noqa: N802 (Qt's name)
        super().setText(text)
        self.setAccessibleName(text)
        self._update_tip()

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        hint = self.sizeHint()
        chrome = hint.width() - self.fontMetrics().horizontalAdvance(self.text())
        least = chrome + self.fontMetrics().horizontalAdvance("M…")
        return QSize(min(hint.width(), max(least, 0)), super().minimumSizeHint().height())

    def _shown(self) -> str:
        """The text as it fits the button's width now: whole whenever the
        button has its natural width, cut only when the layout gave it less."""
        hint = self.sizeHint().width()
        if self.width() >= hint:
            return self.text()
        chrome = hint - self.fontMetrics().horizontalAdvance(self.text())
        return self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight,
                                             max(self.width() - chrome, 0))

    def focusInEvent(self, event):  # noqa: N802
        _note_focus_in(self, event)
        super().focusInEvent(event)

    def paintEvent(self, event):  # noqa: N802
        shown = self._shown()
        if shown == self.text():
            super().paintEvent(event)
        else:
            # QPushButton's own painting, with the cut text.
            option = QStyleOptionButton()
            self.initStyleOption(option)
            option.text = shown
            QStylePainter(self).drawControl(QStyle.ControlElement.CE_PushButton, option)
        _paint_ring(self, self.ringColor, self.ringGap)


# 2 ─────────────────────────────────────────────────────────────────────────
class NavItem(QPushButton):
    ringColor = _colour_property("_ring")
    # Toad Uplink's look writes rail labels in capitals, without the glyph
    # (NavRail.set_caps).
    caps = False

    def __init__(self, key: str, glyph: str, label: str, parent=None):
        super().__init__(parent)
        self.key, self.glyph, self.label = key, glyph, label
        self.setObjectName("uiNavItem")
        self.setCheckable(True)
        self.setAutoDefault(False)
        self.setAccessibleName(label)
        self.setMinimumHeight(t.ROW_H["comfortable"])
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.set_labelled(True)

    def set_labelled(self, labelled: bool) -> None:
        if self.caps:
            # Toad's tabs: the label in capitals, no glyph.
            self.setText(self.label.upper() if labelled else self.glyph)
        else:
            self.setText(f"{self.glyph}  {self.label}" if labelled else self.glyph)
        self.setToolTip("" if labelled else self.label)
        if self.property("labelled") != labelled:
            self.setProperty("labelled", labelled)
            _repolish(self)

    def focusInEvent(self, event):  # noqa: N802
        _note_focus_in(self, event)
        super().focusInEvent(event)

    def keyPressEvent(self, event):  # noqa: N802
        rail = self.parent()
        key = event.key()
        if isinstance(rail, NavRail) and key in rail.move_keys():
            rail._move_focus(self, rail.move_keys()[key])
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.click()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event):  # noqa: N802
        super().paintEvent(event)
        _paint_ring(self, self.ringColor)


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
        self._top.setSpacing(t.XS)
        self._bottom = QVBoxLayout()
        self._bottom.setSpacing(t.XS)
        self._layout.addLayout(self._top)
        self._layout.addStretch(1)
        self._layout.addLayout(self._bottom)
        self._horizontal = False
        self.setFixedWidth(t.RAIL_W_LABELLED)

    # Toad Uplink's look puts the rail across the top as a tab bar (its
    # header); otherwise it runs down the left.
    def set_horizontal(self, horizontal: bool) -> None:
        if horizontal == self._horizontal:
            return
        self._horizontal = horizontal
        Dir = QBoxLayout.Direction
        self._layout.setDirection(Dir.LeftToRight if horizontal else Dir.TopToBottom)
        for lay in (self._top, self._bottom):
            lay.setDirection(Dir.LeftToRight if horizontal else Dir.TopToBottom)
            lay.setSpacing(0 if horizontal else t.XS)
        if horizontal:
            self._layout.setContentsMargins(0, 0, 0, 0)
            self._layout.setSpacing(0)
            self.setMinimumWidth(0)
            self.setMaximumWidth(16777215)
            self.setFixedHeight(t.TOP_BAR_H)
        else:
            self._layout.setContentsMargins(t.SM, t.LG, t.SM, t.LG)
            self._layout.setSpacing(t.XS)
            self.setMinimumHeight(0)
            self.setMaximumHeight(16777215)
            self.setFixedWidth(t.RAIL_W_LABELLED)
        policy = QSizePolicy.Policy
        for it in self._items.values():
            it.setSizePolicy(policy.Expanding if horizontal else policy.Minimum, policy.Fixed)
        if self.property("horizontal") != horizontal:
            self.setProperty("horizontal", horizontal)
            _repolish(self)
            for it in self._items.values():
                _repolish(it)

    def is_horizontal(self) -> bool:
        return self._horizontal

    def move_keys(self) -> dict:
        """Arrow keys that move along the rail: Up/Down down the side,
        Left/Right (and Up/Down) across the top."""
        keys = {Qt.Key.Key_Up: -1, Qt.Key.Key_Down: 1}
        if self._horizontal:
            keys.update({Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1})
        return keys

    def add_brand(self, widget: QWidget) -> None:
        """A widget at the start of the bar, shown only across the top."""
        self._layout.insertWidget(0, widget)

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
        if not self._horizontal:
            self.setFixedWidth(t.RAIL_W_LABELLED if labelled else t.RAIL_W_COLLAPSED)

    def set_caps(self, caps: bool) -> None:
        """Rail labels in capitals (Toad Uplink's look) or as written."""
        for it in self._items.values():
            it.caps = caps
            it.set_labelled(bool(it.property("labelled")))

    def _pick(self, key: str) -> None:
        self.set_current(key)
        self.current_changed.emit(key)

    def _in_screen_order(self) -> list[NavItem]:
        order = []
        for lay in (self._top, self._bottom):
            order += [lay.itemAt(i).widget() for i in range(lay.count())]
        return [w for w in order if isinstance(w, NavItem) and w.isVisible()]

    def _move_focus(self, item: NavItem, step: int) -> None:
        """Arrow keys move focus along the rail and stop at its ends."""
        order = self._in_screen_order()
        if item in order:
            to = order.index(item) + step
            if 0 <= to < len(order):
                order[to].setFocus(Qt.FocusReason.TabFocusReason)


# 7 ─────────────────────────────────────────────────────────────────────────
class FreshnessLine(QLabel):
    """"Updated 2 min ago" / stale form. ``set_text(text, stale)``, or
    ``set_age(seconds, stale, offline_at)`` to have it worded here."""

    stale_changed = pyqtSignal(bool)

    def __init__(self, in_overlay: bool = False, parent=None):
        super().__init__(parent)
        self.setObjectName("uiFreshness")
        self.setProperty("type", "caption")
        self.setProperty("stale", False)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        # Wraps rather than widening its panel ("Offline: showing 19:59" in
        # a long translation, Segoe UI on Windows).
        self.setWordWrap(True)

    def set_text(self, text: str, stale: bool = False) -> None:
        self.setText(f"{t.GLYPH['stale']} {text}" if stale else text)
        changed = bool(self.property("stale")) != stale
        self.setProperty("stale", stale)
        self.style().unpolish(self)
        self.style().polish(self)
        if changed:
            self.stale_changed.emit(stale)

    def set_age(self, seconds: float, stale: bool = False, offline_at: str = "") -> None:
        """Word the line from the data's age. ``offline_at`` (a time the
        caller formats) gives the offline form, which counts as stale."""
        if offline_at:
            self.set_text(tr("ui_kit.offline_showing", time=offline_at), True)
            return
        minutes = int(max(seconds, 0) // 60)
        if minutes < 1:
            text = tr("ui_kit.stale_now") if stale else tr("ui_kit.updated_now")
        elif minutes < 60:
            key = "ui_kit.stale_min" if stale else "ui_kit.updated_min"
            text = tr(key, n=minutes)
        else:
            key = "ui_kit.stale_hour" if stale else "ui_kit.updated_hour"
            text = tr(key, n=minutes // 60)
        self.set_text(text, stale)


# 6 ─────────────────────────────────────────────────────────────────────────
STATE_KINDS = ("loading", "empty", "error", "stale", "expired", "locked", "needs_scope", "signed_out")


class _StateGlyph(QLabel):
    """The state's glyph. The lock is drawn (spec §5: never an emoji); its
    text stays "▣" for anything that reads the text."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("uiStateGlyph")
        self.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        self.drawn_lock = False

    def paintEvent(self, event):  # noqa: N802
        if not self.drawn_lock:
            super().paintEvent(event)
            return
        h = self.fontMetrics().height()
        size = h * 0.8
        x = (self.width() - size) / 2
        y = (h - size) / 2 + self.contentsRect().top()
        colour = self.palette().color(self.foregroundRole())
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        stroke = max(size / 9, 1.5)
        painter.setPen(QPen(colour, stroke))
        shackle = QPainterPath()
        sw = size * 0.56
        sx = x + (size - sw) / 2
        top = y + stroke / 2
        mid = y + size * 0.46
        shackle.moveTo(sx, mid)
        shackle.lineTo(sx, top + sw / 2)
        shackle.arcTo(QRectF(sx, top, sw, sw), 180, -180)
        shackle.lineTo(sx + sw, mid)
        painter.drawPath(shackle)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(colour)
        painter.drawRoundedRect(QRectF(x + size * 0.08, mid, size * 0.84, size * 0.54), stroke, stroke)


class StateMessage(QFrame):
    """Glyph + title + body + optional action. ``action_triggered`` on click."""

    action_triggered = pyqtSignal()

    def __init__(self, in_overlay: bool = False, parent=None):
        super().__init__(parent)
        self.setObjectName("uiState")
        self._in_overlay = in_overlay
        pad = t.SM if in_overlay else t.MD
        row = QHBoxLayout(self)
        row.setContentsMargins(t.MD, pad, t.MD, pad)
        row.setSpacing(t.MD)
        self.glyph = _StateGlyph(self)
        self.glyph.setProperty("type", "title" if in_overlay else "heading")
        self.glyph.setFixedWidth(t.LG + t.SM if in_overlay else t.XL + t.SM)
        row.addWidget(self.glyph, 0, Qt.AlignmentFlag.AlignTop)
        lay = QVBoxLayout()
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(t.XS)
        row.addLayout(lay, 1)
        self.title = _label("", "label", self)
        self.body = _label("", "body", self)
        self.body.setProperty("muted", True)
        self.action = Button("", "secondary", in_overlay, self)
        self.action.clicked.connect(self.action_triggered)
        lay.addWidget(self.title)
        lay.addWidget(self.body)
        lay.addSpacing(t.XS)
        lay.addWidget(self.action, 0, Qt.AlignmentFlag.AlignLeft)
        lay.addStretch(1)
        self.kind = ""

    def show_state(self, kind: str, title: str, body: str = "", action: str = "") -> None:
        assert kind in STATE_KINDS, kind
        self.kind = kind
        self.setProperty("kind", kind)
        self.glyph.setText(t.GLYPH.get(kind, ""))
        self.glyph.drawn_lock = kind == "locked"
        self.glyph.setVisible(bool(t.GLYPH.get(kind)))
        self.glyph.update()
        self.title.setText(title)
        self.body.setText(body)
        self.body.setVisible(bool(body))
        self.action.setText(action)
        self.action.setVisible(bool(action))
        self.setAccessibleName(f"{title}. {body}".strip() if body else title)


# 5 ─────────────────────────────────────────────────────────────────────────
class Badge(_CutText, QLabel):
    """Small status word. ``tone``: "neutral" | "accent" (accent only for Live;
    ListRow takes it as a ``(text, "accent")`` badge)."""

    def __init__(self, text: str = "", tone: str = "neutral", parent=None):
        super().__init__(text, parent)
        self.setObjectName("uiBadge")
        self.setProperty("tone", tone)
        self.setProperty("type", "caption")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setAccessibleName(text)
        # Its whole word when there is room. In a row too narrow for every
        # badge (a wider font, a longer translation) it is cut with "…",
        # whole in the tooltip and the accessible name, rather than making
        # the row, and so the overlay drawer, wider.
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    def setText(self, text: str) -> None:  # noqa: N802 (Qt's name)
        super().setText(text)
        self._update_tip()

    def sizeHint(self) -> QSize:  # noqa: N802
        hint = super().sizeHint()
        return QSize(hint.width(), max(hint.height(), t.CAPTION.px + t.SM + 2))

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        hint = self.sizeHint()
        chrome = hint.width() - self.fontMetrics().horizontalAdvance(self.text())
        least = chrome + self.fontMetrics().horizontalAdvance("M…")
        return QSize(min(hint.width(), least), hint.height())

    def _shown(self) -> str:
        if self.width() >= self.sizeHint().width():
            return self.text()
        return self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight,
                                             self.contentsRect().width())

    def paintEvent(self, event):  # noqa: N802
        shown = self._shown()
        if shown == self.text():
            super().paintEvent(event)
            return
        QFrame.paintEvent(self, event)  # the stylesheet's box and border
        painter = QPainter(self)
        painter.setFont(self.font())
        painter.setPen(self.palette().color(self.foregroundRole()))
        painter.drawText(self.contentsRect(), int(Qt.AlignmentFlag.AlignCenter), shown)


# 4 ─────────────────────────────────────────────────────────────────────────
class ListRow(QFrame):
    """primary / secondary / trailing meta / leading glyph / badges.
    Each badge is a str (neutral) or a ``(text, tone)`` tuple. ``glyph``
    None (the default) has no glyph column; "" keeps an empty one.
    ``activated`` when clicked (or Enter while focused) if ``actionable``.

    Comfortable rows put the secondary text under the primary; compact rows
    (36 px, the overlay) put it beside it, so a row is always one height."""

    activated = pyqtSignal()
    ringColor = _colour_property("_ring")

    def __init__(self, primary: str, secondary: str = "", meta: str = "",
                 glyph: Optional[str] = None, badges: tuple = (), actionable: bool = False,
                 density: str = "comfortable", in_overlay: bool = False, parent=None):
        super().__init__(parent)
        self.setObjectName("uiRow")
        self.setProperty("density", density)
        self.setProperty("actionable", actionable)
        self.setMinimumHeight(t.ROW_H[density])
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.actionable = actionable
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        if actionable:
            _focus(self, in_overlay)
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        compact = density == "compact"
        lay = QHBoxLayout(self)
        lay.setContentsMargins(t.MD, t.XS if compact else t.XS + 1, t.MD, t.XS if compact else t.XS + 1)
        lay.setSpacing(t.SM if compact else t.MD)
        # glyph None: no glyph column. glyph "" keeps the (empty) column, so
        # rows with and without a glyph in one list line up.
        self.glyph = _label(glyph or "", "label", self)
        self.glyph.setWordWrap(False)
        self.glyph.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.glyph.setFixedWidth(t.LG + t.XS)
        self.glyph.setVisible(glyph is not None)
        lay.addWidget(self.glyph)
        col = QHBoxLayout() if compact else QVBoxLayout()
        col.setSpacing(t.SM if compact else 0)
        self.primary = _ElidedLabel(primary, "label", self)
        self.secondary = _ElidedLabel(secondary, "caption", self)
        self.secondary.setProperty("muted", True)
        self.secondary.setVisible(bool(secondary))
        if compact:
            # Side by side, the primary text keeps its room and the
            # secondary takes what is left.
            self.secondary.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        col.addWidget(self.primary, 0 if compact else 1)
        col.addWidget(self.secondary, 1)
        lay.addLayout(col, 1)
        # A badge is its text (neutral) or (text, tone); the caller says
        # which one is Live, so the accent never hangs on an English word.
        pairs = [(b, "neutral") if isinstance(b, str) else (b[0], b[1]) for b in badges]
        self.badges = [Badge(text, tone, self) for text, tone in pairs]
        for b in self.badges:
            lay.addWidget(b, 0, Qt.AlignmentFlag.AlignVCenter)
        # Cut like the texts beside it, so it never widens the row.
        self.meta = _ElidedLabel(meta, "caption", self)
        self.meta.setProperty("muted", True)
        self.meta.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.meta.setVisible(bool(meta))
        lay.addWidget(self.meta)
        self.setAccessibleName(", ".join(
            x for x in (primary, secondary, *(text for text, _ in pairs), meta) if x))

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        # Never what sets the width of the list it is in: when even the cut
        # texts and badges do not fit (a very wide font), the row's layout
        # shares out less than their minimum and they are cut further,
        # rather than the panel, and the overlay drawer, scrolling sideways.
        return QSize(0, super().minimumSizeHint().height())

    def focusInEvent(self, event):  # noqa: N802
        _note_focus_in(self, event)
        super().focusInEvent(event)

    def mouseReleaseEvent(self, event):  # noqa: N802
        if self.actionable and event.button() == Qt.MouseButton.LeftButton:
            self.activated.emit()
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):  # noqa: N802
        if self.actionable and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.activated.emit()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event):  # noqa: N802
        super().paintEvent(event)
        _paint_ring(self, self.ringColor)


# 8 ─────────────────────────────────────────────────────────────────────────
class Skeleton(QWidget):
    """``rows`` placeholder rows while the first fetch runs. No animation."""

    # Bar widths, in tenths of the row, so the rows read as text, not boxes.
    _WIDTHS = (10, 8, 6)

    def __init__(self, rows: int = 3, density: str = "comfortable", parent=None):
        super().__init__(parent)
        self.setObjectName("uiSkeleton")
        self.setAccessibleName(tr("ui_kit.loading"))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(t.MD, 0, t.MD, 0)
        lay.setSpacing(t.SM)
        bar_h = t.ROW_H[density] - t.SM
        for i in range(rows):
            line = QHBoxLayout()
            line.setContentsMargins(0, 0, 0, 0)
            bar = QFrame(self)
            bar.setObjectName("uiSkeletonRow")
            bar.setFixedHeight(bar_h)
            width = self._WIDTHS[i % len(self._WIDTHS)]
            line.addWidget(bar, width)
            if width < 10:
                line.addStretch(10 - width)
            lay.addLayout(line)


# 3 ─────────────────────────────────────────────────────────────────────────
class Panel(QFrame):
    """Titled section: title + FreshnessLine, a body that shows rows, a
    Skeleton or a StateMessage, and one footer action.

    ``state_action`` re-emits the StateMessage action; ``footer_action`` the
    footer button. A stale FreshnessLine dims the rows to muted text.
    """

    state_action = pyqtSignal(str)  # the state kind whose action was clicked
    footer_action = pyqtSignal()

    def __init__(self, title: str, density: str = "comfortable", in_overlay: bool = False, parent=None):
        super().__init__(parent)
        self.setObjectName("uiPanel")
        self.setProperty("density", density)
        self.setProperty("stale", False)
        self.density, self.in_overlay = density, in_overlay
        compact = density == "compact"
        pad = t.LG if compact else t.XL
        # Rows, the state and the footer carry MD of their own inner padding
        # (for the hover fill), so the panel's side margin is that much less
        # and their text lines up with the title.
        side = pad - t.MD
        lay = QVBoxLayout(self)
        lay.setContentsMargins(side, pad, side, pad)
        lay.setSpacing(t.SM if compact else t.MD)
        header = QVBoxLayout()
        header.setContentsMargins(t.MD, 0, t.MD, 0)
        header.setSpacing(t.XS // 2 if compact else t.XS)
        self.title = _label(title, "title", self)
        self.title.setAccessibleName(title)
        self.freshness = FreshnessLine(in_overlay, self)
        self.freshness.stale_changed.connect(self._set_stale)
        header.addWidget(self.title)
        header.addWidget(self.freshness)
        lay.addLayout(header)
        self.body = QVBoxLayout()
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(t.XS // 2 if compact else t.XS)
        lay.addLayout(self.body, 1)
        self.note = _label("", "caption", self)
        self.note.setProperty("muted", True)
        self.note.setContentsMargins(t.MD, 0, t.MD, 0)
        self.note.hide()
        lay.addWidget(self.note)
        self.footer = Button("", "quiet", in_overlay, self)
        self.footer.clicked.connect(self.footer_action)
        self.footer.hide()
        lay.addWidget(self.footer, 0, Qt.AlignmentFlag.AlignLeft)
        self.state = StateMessage(in_overlay, self)
        self.state.action_triggered.connect(lambda: self.state_action.emit(self.state.kind))
        self.state.hide()
        self.skeleton = Skeleton(3, density, self)
        self.skeleton.hide()
        self.rows: list[ListRow] = []

    def _set_stale(self, stale: bool) -> None:
        self.setProperty("stale", stale)
        _repolish(self)

    def _clear(self, keep: tuple = ()) -> None:
        """Empty the body: hide the state and skeleton, delete the old rows
        (but any in ``keep``) and drop spacers, so switching never piles up."""
        while self.body.count():
            item = self.body.takeAt(0)
            w = item.widget()
            if w is None:
                continue
            w.hide()
        for r in self.rows:
            if r not in keep:
                r.hide()
                r.deleteLater()
        self.rows = []

    def show_rows(self, rows: list[ListRow], note: str = "") -> None:
        self._clear(keep=tuple(rows))
        for r in rows:
            r.setParent(self)
            self.body.addWidget(r)
            r.show()
        self.rows = list(rows)
        self.body.addStretch(1)
        self.note.setText(note)
        self.note.setVisible(bool(note))
        if self.property("stale"):
            _repolish(self)

    def show_loading(self) -> None:
        self._clear()
        self.body.addWidget(self.skeleton)
        self.body.addStretch(1)
        self.skeleton.show()
        self.note.hide()

    def show_state(self, kind: str, title: str, body: str = "", action: str = "") -> None:
        self._clear()
        self.state.show_state(kind, title, body, action)
        # Three panels can show the same action ("Try again"): a screen
        # reader hears which panel's it is.
        self.state.action.setAccessibleName(self._in_panel(action))
        self.body.addWidget(self.state)
        self.state.show()
        self.note.hide()

    def set_footer(self, text: str) -> None:
        self.footer.setText(text)
        self.footer.setAccessibleName(self._in_panel(text))
        self.footer.setVisible(bool(text))

    def _in_panel(self, action: str) -> str:
        """An action's accessible name: its text, then the panel's title."""
        title = self.title.text()
        return f"{action}, {title}" if action and title else action


__all__ = [
    "Badge", "Button", "FreshnessLine", "ListRow", "NavItem", "NavRail", "Panel",
    "Skeleton", "StateMessage", "STATE_KINDS",
]
