"""
GitHub Trending Widget — Windows 11 Desktop Floating Widget
- Border margin: 50% transparent (separate window behind content)
- Content area: fully opaque, pure white background
- Filter buttons: "24h" / "7d" — query hottest repos by time range
- Draggable from any non-interactive area
- Built with PySide6

Double-click run.bat or GitHubTrendingWidget.exe to launch.
"""

import json
import threading
import urllib.request
import urllib.error
import webbrowser
from datetime import datetime, timedelta

from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QFrame,
    QLabel, QPushButton, QSizePolicy,
)
from PySide6.QtCore import Qt, QTimer, Signal, QObject, QPoint
from PySide6.QtGui import (
    QFont, QPainter, QColor, QMouseEvent, QCursor,
)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
BORDER_MARGIN = 6             # transparent border width in pixels

WIDTH = 480
ITEM_HEIGHT = 100
HEADER_HEIGHT = 48
FOOTER_HEIGHT = 44
BASE_HEIGHT = HEADER_HEIGHT + FOOTER_HEIGHT
ITEM_COUNT = 5
REFRESH_INTERVAL_MS = 300_000  # 5 minutes

# GitHub API base
API_BASE = "https://api.github.com/search/repositories"

# Filter presets (time_range -> min_stars threshold)
FILTER_STAR_THRESHOLDS = {
    "default": 1000,
    "24h": 50,
    "7d": 200,
}

# Color palette
COLOR_CARD_BG = "#f2f2f2"
COLOR_TITLE_BG = "#e8e8e8"
COLOR_TEXT = "#1a1a1a"
COLOR_SUBTLE = "#5c5c5c"
COLOR_ACCENT = "#0067c0"
COLOR_ACCENT_HOVER = "#004e8c"
COLOR_LANG_BG = "#dddddd"
COLOR_STAR = "#d4a017"
COLOR_LINK = "#106ebe"
COLOR_CYAN = "#00838f"
COLOR_CYAN_HOVER = "#006064"
COLOR_CYAN_ACTIVE = "#00bcd4"


# ---------------------------------------------------------------------------
# Data fetching
# ---------------------------------------------------------------------------
def build_search_url(time_range: str) -> str:
    """Build the GitHub search URL for the given time range."""
    threshold = FILTER_STAR_THRESHOLDS.get(time_range, 1000)

    if time_range == "24h":
        since = (datetime.utcnow() - timedelta(hours=24)).strftime("%Y-%m-%d")
        q = f"stars:>{threshold}+created:>={since}"
    elif time_range == "7d":
        since = (datetime.utcnow() - timedelta(days=7)).strftime("%Y-%m-%d")
        q = f"stars:>{threshold}+created:>={since}"
    else:
        # default: all-time trending
        q = "stars:>1000+created:>2025-01-01"

    return f"{API_BASE}?q={q}&sort=stars&order=desc&per_page=5"


def fetch_trending(time_range: str = "default"):
    """Fetch top 5 trending GitHub repos for the given time range."""
    url = build_search_url(time_range)
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "github-trending-widget/1.0",
            "Accept": "application/vnd.github.v3+json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        repos = []
        for item in data.get("items", [])[:5]:
            repos.append({
                "name": item.get("full_name", "?"),
                "desc": (item.get("description") or "").strip(),
                "stars": item.get("stargazers_count", 0),
                "language": item.get("language") or "Unknown",
                "url": item.get("html_url", "#"),
            })
        return repos
    except (urllib.error.URLError, json.JSONDecodeError, OSError) as exc:
        print(f"[fetch] {exc}")
        return None


# ---------------------------------------------------------------------------
# Signal bridge for thread-safe UI updates
# ---------------------------------------------------------------------------
class DataBridge(QObject):
    data_ready = Signal(object)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _fmt_stars(count: int) -> str:
    if count >= 100_000:
        return f"{count / 1000:.0f}k"
    if count >= 1_000:
        return f"{count / 1000:.1f}k"
    return str(count)


# ---------------------------------------------------------------------------
# Filter button — styled toggle button for "24h" / "7d"
# ---------------------------------------------------------------------------
class FilterButton(QPushButton):
    """A toggle-style filter button with cyan accent."""

    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self._active = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setCheckable(False)
        self._update_style()

    def set_active(self, active: bool):
        self._active = active
        self._update_style()

    def is_active(self) -> bool:
        return self._active

    def _update_style(self):
        if self._active:
            color = COLOR_CYAN_ACTIVE
            hover_color = COLOR_CYAN_ACTIVE
        else:
            color = COLOR_CYAN
            hover_color = COLOR_CYAN_HOVER

        self.setStyleSheet(
            "QPushButton {"
            f"  font-weight: bold; font-size: 11px; color: {color};"
            "  background: transparent; border: none;"
            "}"
            "QPushButton:hover {"
            f"  color: {hover_color};"
            "}"
        )


# ---------------------------------------------------------------------------
# Content window — fully opaque, holds all UI
# ---------------------------------------------------------------------------
class ContentWindow(QWidget):
    """Main content window: frameless, opaque white background,
    hosts all text and buttons. Draggable from non-interactive areas."""

    def __init__(self, border_window):
        super().__init__()
        self._border = border_window
        self._current_filter = "default"  # current active time range

        self.setWindowTitle("GitHub Trending")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.Tool |
            Qt.WindowType.WindowStaysOnTopHint
        )
        # Content window is FULLY OPAQUE
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)

        # ---- Layout ----
        self.setStyleSheet("background: #ffffff;")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self._make_titlebar(layout)
        self._make_list_area(layout)
        self._make_footer(layout)

        # ---- Drag state ----
        self._dragging = False
        self._drag_offset = QPoint()

        # ---- Data ----
        self.repos = []
        self.cards: list[QFrame] = []

        self._build_placeholders()
        self.refresh()

        # ---- Auto-refresh ----
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setSingleShot(True)
        self._refresh_timer.timeout.connect(self.refresh)

    # ------------------------------------------------------------------
    # Drag
    # ------------------------------------------------------------------
    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton:
            child = self.childAt(event.position().toPoint())
            if self._can_drag(child):
                self._dragging = True
                self._drag_offset = (
                    event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                )
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent):
        if self._dragging:
            new_pos = event.globalPosition().toPoint() - self._drag_offset
            self.move(new_pos)
            self._border.move(
                new_pos.x() - BORDER_MARGIN,
                new_pos.y() - BORDER_MARGIN,
            )
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent):
        if self._dragging:
            self._dragging = False
            self.setCursor(Qt.CursorShape.ArrowCursor)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def _can_drag(self, child):
        if child is None:
            return True
        if isinstance(child, QPushButton):
            return False
        if isinstance(child, ClickableLabel):
            return False
        return True

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------
    def _make_titlebar(self, parent_layout):
        bar = QFrame()
        bar.setFixedHeight(HEADER_HEIGHT)
        bar.setStyleSheet(f"QFrame {{ background: {COLOR_TITLE_BG}; border: none; }}")

        hbox = QHBoxLayout(bar)
        hbox.setContentsMargins(12, 6, 4, 6)
        hbox.setSpacing(0)

        title = QLabel("  GitHub Trending")
        title.setStyleSheet(
            f"font-weight: bold; font-size: 17px; color: {COLOR_TEXT};"
            "background: transparent;"
        )
        hbox.addWidget(title)
        hbox.addStretch()

        close_btn = QPushButton("X")
        close_btn.setFixedSize(30, 30)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setStyleSheet(
            "QPushButton { font-weight: bold; font-size: 14px;"
            "  color: #5c5c5c; background: transparent; border: none; }"
            "QPushButton:hover { color: #c42b1c; background: #f0f0f0; }"
        )
        close_btn.clicked.connect(QApplication.quit)
        hbox.addWidget(close_btn)

        parent_layout.addWidget(bar)

    def _make_list_area(self, parent_layout):
        self.list_frame = QFrame()
        self.list_frame.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self.list_frame.setStyleSheet(
            "QFrame { background: #ffffff; border: none; }"
        )
        self.list_layout = QVBoxLayout(self.list_frame)
        self.list_layout.setContentsMargins(0, 0, 0, 0)
        self.list_layout.setSpacing(4)
        parent_layout.addWidget(self.list_frame, 1)

    def _make_footer(self, parent_layout):
        footer = QFrame()
        footer.setFixedHeight(FOOTER_HEIGHT)
        footer.setStyleSheet(f"QFrame {{ background: {COLOR_TITLE_BG}; border: none; }}")

        hbox = QHBoxLayout(footer)
        hbox.setContentsMargins(12, 0, 8, 0)
        hbox.setSpacing(6)

        self.status_label = QLabel("")
        self.status_label.setStyleSheet(
            f"font-size: 10px; color: {COLOR_SUBTLE}; background: transparent;"
        )
        hbox.addWidget(self.status_label)
        hbox.addStretch()

        # ---- Filter buttons (cyan, 16px left of Refresh) ----
        self.btn_24h = FilterButton("24 hours")
        self.btn_24h.clicked.connect(lambda: self._on_filter("24h"))
        hbox.addWidget(self.btn_24h)

        self.btn_7d = FilterButton("1 week")
        self.btn_7d.clicked.connect(lambda: self._on_filter("7d"))
        hbox.addWidget(self.btn_7d)

        # 16px gap between filter buttons and Refresh
        gap = QLabel("")
        gap.setFixedWidth(16)
        gap.setStyleSheet("background: transparent;")
        hbox.addWidget(gap)

        # ---- Refresh button ----
        self.refresh_btn = QPushButton("Refresh")
        self.refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_btn.setStyleSheet(
            "QPushButton {"
            f"  font-weight: bold; font-size: 11px; color: {COLOR_ACCENT};"
            "  background: transparent; border: none;"
            "}"
            "QPushButton:hover {"
            f"  color: {COLOR_ACCENT_HOVER};"
            "}"
            "QPushButton:disabled {"
            f"  color: {COLOR_SUBTLE};"
            "}"
        )
        self.refresh_btn.clicked.connect(self.refresh)
        hbox.addWidget(self.refresh_btn)

        parent_layout.addWidget(footer)

    # ------------------------------------------------------------------
    # Filter switching
    # ------------------------------------------------------------------
    def _on_filter(self, time_range: str):
        """Handle filter button click — switch to the selected time range."""
        if self._current_filter == time_range:
            # Already active — deselect, go back to default
            self._current_filter = "default"
        else:
            self._current_filter = time_range
        self._update_filter_button_states()
        self.refresh()

    def _update_filter_button_states(self):
        """Highlight the active filter button."""
        self.btn_24h.set_active(self._current_filter == "24h")
        self.btn_7d.set_active(self._current_filter == "7d")

    # ------------------------------------------------------------------
    # Placeholders
    # ------------------------------------------------------------------
    def _build_placeholders(self):
        for i in range(ITEM_COUNT):
            card = QFrame()
            card.setFixedHeight(ITEM_HEIGHT)
            card.setSizePolicy(
                QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
            )
            card.setStyleSheet(f"QFrame {{ background: {COLOR_CARD_BG}; border: none; }}")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(12, 10, 12, 4)
            lbl = QLabel(f"  #{i + 1}  --  Loading ...")
            lbl.setStyleSheet(
                f"font-size: 12px; color: {COLOR_SUBTLE}; background: transparent;"
            )
            cl.addWidget(lbl)
            self.list_layout.addWidget(card)
            self.cards.append(card)

    # ------------------------------------------------------------------
    # Refresh
    # ------------------------------------------------------------------
    def refresh(self):
        self.refresh_btn.setEnabled(False)
        self.refresh_btn.setText("Refreshing...")
        self.status_label.setText("Loading ...")

        # Disable filter buttons during refresh
        self.btn_24h.setEnabled(False)
        self.btn_7d.setEnabled(False)

        # Store the filter to use for this fetch
        current = self._current_filter

        self._bridge = DataBridge()
        self._bridge.data_ready.connect(self._on_data)
        threading.Thread(
            target=lambda: self._fetch_in_background(current), daemon=True
        ).start()

    def _fetch_in_background(self, time_range: str):
        repos = fetch_trending(time_range)
        self._bridge.data_ready.emit(repos)

    def _on_data(self, repos):
        self.refresh_btn.setEnabled(True)
        self.refresh_btn.setText("Refresh")
        self.btn_24h.setEnabled(True)
        self.btn_7d.setEnabled(True)

        if repos is None:
            self.status_label.setText("Network error -- click Refresh to retry")
            self._schedule_refresh()
            return

        self.repos = repos
        now = datetime.now().strftime("%Y-%m-%d %H:%M")

        # Build status text with filter info
        filter_label = {
            "default": "Trending",
            "24h": "24h Hot",
            "7d": "7d Hot",
        }.get(self._current_filter, "Trending")

        self.status_label.setText(f"[{filter_label}]  Updated: {now}")

        # Remove old cards
        for w in self.cards:
            self.list_layout.removeWidget(w)
            w.deleteLater()
        self.cards.clear()

        # Add new cards
        for i, repo in enumerate(repos):
            card = self._make_card(i + 1, repo)
            self.list_layout.addWidget(card)
            self.cards.append(card)

        self._schedule_refresh()

    def _make_card(self, rank: int, repo: dict) -> QFrame:
        card = QFrame()
        card.setFixedHeight(ITEM_HEIGHT)
        # Ensure card fills the full available width
        card.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        card.setStyleSheet(f"QFrame {{ background: {COLOR_CARD_BG}; border: none; }}")

        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 8, 12, 6)
        layout.setSpacing(2)

        # Row 1: rank + name + language + stars
        row1 = QHBoxLayout()
        row1.setSpacing(6)

        rank_lbl = QLabel(f"#{rank}")
        rank_lbl.setFixedWidth(28)
        rank_lbl.setStyleSheet(
            f"font-weight: bold; font-size: 14px; color: {COLOR_ACCENT};"
            "background: transparent;"
        )
        row1.addWidget(rank_lbl)

        # Truncate repo name if too long (>35 chars)
        name_text = repo["name"]
        if len(name_text) > 38:
            name_text = name_text[:35] + "..."
        name_lbl = ClickableLabel(name_text)
        name_lbl.setStyleSheet(
            f"font-weight: bold; font-size: 15px; color: {COLOR_TEXT};"
            "background: transparent;"
        )
        name_lbl.clicked.connect(lambda u=repo["url"]: webbrowser.open(u))
        row1.addWidget(name_lbl)

        row1.addStretch()

        lang_lbl = QLabel(f" {repo['language']} ")
        lang_lbl.setStyleSheet(
            f"font-size: 10px; color: {COLOR_SUBTLE};"
            f"background: {COLOR_LANG_BG}; padding: 2px 5px;"
        )
        row1.addWidget(lang_lbl)

        stars_lbl = QLabel(f"  {_fmt_stars(repo['stars'])}")
        stars_lbl.setStyleSheet(
            f"font-size: 12px; color: {COLOR_STAR}; background: transparent;"
        )
        row1.addWidget(stars_lbl)

        layout.addLayout(row1)

        # Row 2: description (fixed 2-line height for uniform card appearance)
        desc_text = repo["desc"] if repo["desc"] else ""
        if len(desc_text) > 120:
            desc_text = desc_text[:117] + "..."
        if not desc_text:
            desc_text = "(no description)"
        desc_lbl = QLabel(desc_text)
        desc_lbl.setWordWrap(True)
        desc_lbl.setMaximumHeight(36)  # 2 lines at 11px font
        desc_lbl.setStyleSheet(
            f"font-size: 11px; color: {COLOR_SUBTLE}; background: transparent;"
        )
        layout.addWidget(desc_lbl)

        # Row 3: clickable URL (clamped to 1 line)
        url_display = repo["url"]
        if len(url_display) > 58:
            url_display = url_display[:55] + "..."
        url_lbl = ClickableLabel(url_display)
        url_lbl.setMaximumHeight(18)
        url_lbl.setStyleSheet(
            f"font-size: 10px; color: {COLOR_LINK};"
            "background: transparent; text-decoration: underline;"
        )
        url_lbl.clicked.connect(lambda u=repo["url"]: webbrowser.open(u))
        layout.addWidget(url_lbl)

        return card

    def _schedule_refresh(self):
        self._refresh_timer.start(REFRESH_INTERVAL_MS)


# ---------------------------------------------------------------------------
# ClickableLabel — blocks drag propagation for interactive labels
# ---------------------------------------------------------------------------
class ClickableLabel(QLabel):
    """Label that emits a `clicked` signal and prevents drag on click."""
    clicked = Signal()

    def __init__(self, text="", link=False, parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()
            return
        super().mousePressEvent(event)


# ---------------------------------------------------------------------------
# Border window — 50% transparent, behind content, draggable from margin area
# ---------------------------------------------------------------------------
class BorderWindow(QWidget):
    """Semi-transparent border window positioned behind the content window.
    Draggable — moves both itself and the content window in sync."""

    def __init__(self, content_window):
        super().__init__()
        self._content = content_window

        self.setWindowTitle("")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.Tool |
            Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        self._dragging = False
        self._drag_offset = QPoint()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 128))  # 50% transparent black
        painter.drawRect(self.rect())

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._drag_offset = (
                event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            )
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent):
        if self._dragging:
            new_pos = event.globalPosition().toPoint() - self._drag_offset
            self.move(new_pos)
            self._content.move(
                new_pos.x() + BORDER_MARGIN,
                new_pos.y() + BORDER_MARGIN,
            )
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent):
        if self._dragging:
            self._dragging = False
            self.setCursor(Qt.CursorShape.ArrowCursor)
            event.accept()
            return
        super().mouseReleaseEvent(event)


# ---------------------------------------------------------------------------
# Application entry point
# ---------------------------------------------------------------------------
def main():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])

    font = QFont("Segoe UI Variable", 11)
    app.setFont(font)

    screen = app.primaryScreen().availableGeometry()

    body_h = BASE_HEIGHT + ITEM_COUNT * ITEM_HEIGHT
    content_w = WIDTH
    content_h = body_h
    border_w = content_w + BORDER_MARGIN * 2
    border_h = content_h + BORDER_MARGIN * 2

    # Position at bottom-right corner
    bx = screen.right() - border_w - 40
    by = screen.bottom() - border_h - 80

    # ---- Content window (fully opaque, on top) ----
    content = ContentWindow(None)
    content.setGeometry(
        bx + BORDER_MARGIN,
        by + BORDER_MARGIN,
        content_w,
        content_h,
    )

    # ---- Border window (50% transparent, behind content) ----
    border = BorderWindow(content)
    border.setGeometry(bx, by, border_w, border_h)

    # Link border to content (for drag sync)
    content._border = border

    # Show border first, then content (content on top)
    border.show()
    content.show()

    content.raise_()
    content.activateWindow()

    app.exec()


if __name__ == "__main__":
    main()
