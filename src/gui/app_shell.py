"""The app shell: a left rail and a stack of pages (docs/ui-redesign/03-spec.md §2).
In Toad Uplink's look (Toad and the ship-maker themes) the rail is a bar
across the top instead, like Toad's header: its title, then the pages as
tabs; Left and Right move along it.

Pages, one job each (docs/ui-redesign/06-app-layout.md): ``login``,
``home``, ``overlay`` (the overlay's settings), ``tools`` (shown as "Game
text": the Simple page or the tabbed editor), ``account`` and ``help``
(Help, FAQ, Log, About, Legal). The rail hides on Login.

The design-system stylesheet goes on the rail and on the new pages only, never
on the pages built from the app's own widgets (``APP_STYLED``: Overlay, Game
text and Help), so they keep their look. Each new page sits in its own
``uiPage`` frame that paints the token background.

Keyboard: Ctrl+1..4 jump to Home, Overlay, Game text and Account; Up and Down
move along the rail; Enter or Space opens the item with focus.
"""
from __future__ import annotations

from typing import Callable, Optional

from PyQt6.QtCore import QEvent, QObject, Qt
from PyQt6.QtGui import QKeySequence, QPixmap, QShortcut
from PyQt6.QtWidgets import QBoxLayout, QLabel, QStackedWidget, QVBoxLayout, QWidget

from src.gui.ui import qss
from src.gui.ui import tokens as t
from src.gui.ui.components import NavItem, NavRail
from src.utils.i18n import tr
from src.utils.resource_path import get_resource_path

PAGES = ("login", "home", "overlay", "tools", "uplink", "account", "help")
# Pages built from the app's own widgets: they keep the app's stylesheet,
# and MainWindow retranslates them.
APP_STYLED = ("overlay", "tools", "uplink", "help")

# The rail, top to bottom: (key, glyph, bottom group). Glyphs are plain text
# symbols, never emoji (the rail shows only these when collapsed).
RAIL_ITEMS = (
    ("home", "⌂", False),      # ⌂
    ("overlay", "◧", False),   # ◧
    ("tools", "☰", False),     # ☰ (labelled "Game text")
    # Toad Uplink's own page (Citizen Uplink), shown while one of its modules
    # is on (MainWindow, set_item_shown).
    ("uplink", "✦", False),    # ✦
    ("account", "◎", True),    # ◎
    ("help", "?", True),
)
# Ctrl+1..4, in this order.
SHORTCUT_KEYS = ("home", "overlay", "tools", "account")

# Toad Uplink's title picture (its logos stay, Ryan 2026-12-11), at the start
# of the top bar in Toad's look.
BRAND_IMAGE = get_resource_path("src/uplink/web/img/uplink-title.png")
BRAND_H = 18
_OPEN_KEYS = (Qt.Key.Key_Return, Qt.Key.Key_Enter)


def shell_extra_stylesheet(p: t.Palette) -> str:
    """The shell's own rules, from tokens only: the Overlay item's live dot."""
    return (f"#shellLiveDot {{ color: {p.accent}; background: transparent; "
            f"font-size: {t.CAPTION.px}px; }}")


class _RailKeys(QObject):
    """Up and Down move focus along the rail; Enter opens the item."""

    def __init__(self, shell: "AppShell"):
        super().__init__(shell)
        self._shell = shell

    def eventFilter(self, obj, event):  # noqa: N802 (Qt's name)
        if event.type() == QEvent.Type.KeyPress and isinstance(obj, NavItem):
            key = event.key()
            moves = self._shell.rail.move_keys()
            if key in moves and not event.modifiers():
                self._shell.move_focus(obj.key, moves[key])
                return True
            if key in _OPEN_KEYS:
                obj.click()
                return True
        return False


class AppShell(QWidget):
    """Rail + pages. *pages* maps each of ``PAGES`` to its widget (None gives
    an empty placeholder). *router* gets every key the user picks (a rail
    item or Ctrl+1..4); without one the shell routes itself (``route``).
    *landing* names the page to show on first show when nothing has picked
    one yet."""

    def __init__(self, pages: dict, router: Optional[Callable[[str], None]] = None,
                 landing: Optional[Callable[[], str]] = None, theme: str = "dark",
                 parent=None):
        super().__init__(parent)
        self.setObjectName("appShell")
        self._router = router or self.route
        self._landing = landing
        self._current: Optional[str] = None
        self._labelled = True
        self._overlay_running = False
        self._theme = theme

        self.rail = NavRail(self)
        self.rail.setAccessibleName(tr("shell.rail_name"))
        for key, glyph, bottom in RAIL_ITEMS:
            self.rail.add_item(key, glyph, tr(f"shell.{key}"), bottom=bottom)
        self.rail.current_changed.connect(lambda key: self._router(key))
        # Toad Uplink's title at the start of the top bar (Toad's look only).
        self.brand = QLabel(self.rail)
        self.brand.setObjectName("uiBrand")
        self.brand.setAccessibleName("Spacetoads Uplink")
        pix = QPixmap(str(BRAND_IMAGE))
        if not pix.isNull():
            self.brand.setPixmap(pix.scaledToHeight(
                BRAND_H, Qt.TransformationMode.SmoothTransformation))
        self.brand.hide()
        self.rail.add_brand(self.brand)
        self._keys = _RailKeys(self)
        for key in self.rail.keys():
            self.rail.item(key).installEventFilter(self._keys)

        overlay_item = self.rail.item("overlay")
        self._live_dot = QLabel(t.GLYPH["live"], overlay_item)
        self._live_dot.setObjectName("shellLiveDot")
        self._live_dot.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._live_dot.hide()
        overlay_item.installEventFilter(self)  # re-place the dot on resize
        self._sync_overlay_name()

        self.stack = QStackedWidget(self)
        self.pages: dict[str, QWidget] = {}
        self._frames: dict[str, QWidget] = {}
        # Tools first, so the stack shows the tabbed app until a page is picked.
        for key in ("tools", "login", "home", "overlay", "uplink", "account", "help"):
            self._add_page(key, pages.get(key))

        layout = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self._layout = layout
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.rail)
        layout.addWidget(self.stack, 1)

        self._shortcuts: list[QShortcut] = []
        for i, key in enumerate(SHORTCUT_KEYS, start=1):
            sc = QShortcut(QKeySequence(f"Ctrl+{i}"), self)
            sc.activated.connect(lambda k=key: self._router(k))
            self._shortcuts.append(sc)
        self.apply_theme(theme)

    # -- pages ---------------------------------------------------------------

    def _add_page(self, key: str, widget: Optional[QWidget]) -> None:
        self.stack.addWidget(self._frame_for(key, widget))

    def replace_page(self, key: str, widget: QWidget) -> None:
        """Put *widget* in *key*'s place (MainWindow builds the Overlay and
        Help pages after the shell, inside the tabbed app's setup)."""
        old = self._frames[key]
        index = self.stack.indexOf(old)
        showing = self.stack.currentWidget() is old
        self.stack.removeWidget(old)
        old.deleteLater()
        frame = self._frame_for(key, widget)
        self.stack.insertWidget(index, frame)
        if showing:
            self.stack.setCurrentWidget(frame)
        if key not in APP_STYLED:
            self.apply_theme(self._theme)

    def _frame_for(self, key: str, widget: Optional[QWidget]) -> QWidget:
        if widget is None:
            widget = QWidget()
            widget.setAccessibleName(tr(f"shell.{key}"))
        self.pages[key] = widget
        if key in APP_STYLED:
            frame = widget
        else:
            # The new pages get the token background and stylesheet; the
            # app-styled ones keep the app's own.
            frame = QWidget()
            frame.setObjectName("uiPage")
            frame.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
            lay = QVBoxLayout(frame)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.addWidget(widget)
        self._frames[key] = frame
        return frame

    def set_page(self, key: str, rail_key: Optional[str] = None) -> None:
        """Show page *key*; mark *rail_key* (default *key*) current in the
        rail. Calling it again with the same keys changes nothing."""
        if key not in PAGES:
            raise ValueError(key)
        self._current = key
        self.stack.setCurrentWidget(self._frames[key])
        on_login = key == "login"
        self.rail.setVisible(not on_login)
        for sc in self._shortcuts:
            sc.setEnabled(not on_login)
        self.rail.set_current("" if on_login else (rail_key or key))
        self._keep_focus_named()

    def _keep_focus_named(self) -> None:
        """When the page that held focus is swapped out, Qt hands focus to
        the new page, and to its unnamed frame when nothing inside can take
        it. Give it to the current rail item instead, so a screen reader
        says where the user is and Tab goes on from there. A page that is
        its own frame (the Overlay page) hands focus to its unnamed scroll
        area the same way."""
        from PyQt6.QtWidgets import QAbstractScrollArea, QApplication
        focused = QApplication.focusWidget()
        if focused is None:
            return
        frames = self._frames.values()
        page_scroller = (isinstance(focused, QAbstractScrollArea)
                         and not focused.accessibleName()
                         and focused.parentWidget() in frames)
        if focused not in frames and not page_scroller:
            return
        current = self.rail.current()
        item = self.rail.item(current) if current else None
        if item is not None and item.isVisible():
            item.setFocus(Qt.FocusReason.OtherFocusReason)

    def route(self, key: str) -> None:
        """The default router: every rail item is a page of its own."""
        self.set_page(key)

    def current_page(self) -> Optional[str]:
        """The page showing, or None before anything picked one."""
        return self._current

    def land(self) -> None:
        """Show the landing page unless a page was already picked."""
        if self._current is None and self._landing is not None:
            self._router(self._landing())

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        self.land()
        self._fit_rail()

    # -- rail ----------------------------------------------------------------

    def set_item_shown(self, key: str, shown: bool) -> None:
        """Show or hide one rail item (a page whose modules are all off)."""
        self.rail.item(key).setVisible(shown)

    def move_focus(self, from_key: str, step: int) -> None:
        """Move keyboard focus *step* items along the rail (no wrap), past
        items that are hidden."""
        keys = [k for k in self.rail.keys() if k == from_key or not self.rail.item(k).isHidden()]
        i = keys.index(from_key) + step
        if 0 <= i < len(keys):
            self.rail.item(keys[i]).setFocus(Qt.FocusReason.TabFocusReason)

    def set_overlay_running(self, running: bool) -> None:
        """Show the live dot on the Overlay item while the overlay runs."""
        self._overlay_running = running
        self._live_dot.setVisible(running)
        self._sync_overlay_name()
        self._place_live_dot()

    def overlay_running(self) -> bool:
        return self._overlay_running

    def _sync_overlay_name(self) -> None:
        item = self.rail.item("overlay")
        name = tr("shell.overlay")
        item.setAccessibleName(f"{name}, {tr('shell.overlay_running')}"
                               if self._overlay_running else name)
        self._live_dot.setAccessibleName(tr("shell.overlay_running"))
        self._live_dot.setToolTip(tr("shell.overlay_running"))

    def _place_live_dot(self) -> None:
        item = self.rail.item("overlay")
        self._live_dot.adjustSize()
        x = item.width() - self._live_dot.width() - (t.MD if self._labelled else t.XS)
        y = (item.height() - self._live_dot.height()) // 2 if self._labelled else t.XS
        self._live_dot.move(max(x, 0), max(y, 0))

    def eventFilter(self, obj, event):  # noqa: N802
        if obj is self.rail.item("overlay") and event.type() == QEvent.Type.Resize:
            self._place_live_dot()
        return False

    def is_labelled(self) -> bool:
        return self._labelled

    def _fit_rail(self, force: bool = False) -> None:
        """Labels at a window of RAIL_LABEL_MIN_WINDOW px or more, glyphs below."""
        # Across the top there is room for the labels at any width.
        labelled = self.rail.is_horizontal() or self.window().width() >= t.RAIL_LABEL_MIN_WINDOW
        if force or labelled != self._labelled:
            self._labelled = labelled
            self.rail.set_labelled(labelled)
            self._sync_overlay_name()
            self._place_live_dot()

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self._fit_rail()

    # -- theme and language ----------------------------------------------------

    def apply_theme(self, theme: str) -> None:
        """Style the rail and the new pages from tokens for *theme* (the
        app's theme name). The app-styled pages are left alone."""
        self._theme = theme
        palette = t.palette_for_theme(theme)
        sheet = qss.stylesheet(palette) + shell_extra_stylesheet(palette)
        self.rail.setStyleSheet(sheet)
        self.rail.set_caps(palette.toad_look)
        # Toad's look: the rail becomes a bar across the top, like its header.
        top = palette.toad_look
        self.rail.set_horizontal(top)
        self.brand.setVisible(top)
        self._layout.setDirection(QBoxLayout.Direction.TopToBottom if top
                                  else QBoxLayout.Direction.LeftToRight)
        self._fit_rail(force=True)
        for key, frame in self._frames.items():
            if key not in APP_STYLED:
                frame.setStyleSheet(sheet)
                # A page that styles itself (Login) is told too.
                page_theme = getattr(self.pages[key], "apply_theme", None)
                if callable(page_theme):
                    page_theme(theme)

    def retranslate_ui(self) -> None:
        self.rail.setAccessibleName(tr("shell.rail_name"))
        for key in self.rail.keys():
            item = self.rail.item(key)
            item.label = tr(f"shell.{key}")
            item.setAccessibleName(item.label)
            item.set_labelled(self._labelled)
        self._sync_overlay_name()
        # The pages' own texts (Login, Home, Account); the app-styled pages
        # are retranslated by MainWindow.
        for key, page in self.pages.items():
            again = getattr(page, "retranslate_ui", None) if key not in APP_STYLED else None
            if callable(again):
                again()
