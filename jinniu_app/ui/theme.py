"""Global stylesheet and color helpers for the dark VPN client theme."""

from __future__ import annotations

from PyQt6.QtGui import QColor, QFont
from PyQt6.QtWidgets import QApplication, QWidget

from ..constants import (
    ACCENT,
    ACCENT_DARK,
    ACCENT_LIGHT,
    ACCENT_SOFT,
    BG,
    BG_DEEP,
    BORDER,
    BORDER_SOFT,
    CARD,
    CARD_HOVER,
    CARD_SOFT,
    DANGER,
    FONT_FAMILY,
    FONT_FAMILIES,
    GOLD,
    GOLD_DARK,
    GOLD_LIGHT,
    SIDEBAR,
    SUCCESS,
    TEXT,
    TEXT_DIM,
    TEXT_MUTED,
    TEXT_SOFT,
    WARNING,
)


def qcolor(value: str, alpha: int | None = None) -> QColor:
    c = QColor(value)
    if alpha is not None:
        c.setAlpha(alpha)
    return c


def font(size: int = 14, weight: int = 400, family: str | None = None) -> QFont:
    f = QFont()
    f.setFamilies([family] if family else FONT_FAMILIES)
    f.setPixelSize(size)
    f.setWeight(QFont.Weight(weight) if weight in (100, 200, 300, 400, 500, 600, 700, 800, 900) else QFont.Weight.Normal)
    return f


def repolish(widget: QWidget) -> None:
    """Re-evaluate stylesheet rules after changing a dynamic property."""
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


STYLESHEET = f"""
* {{
    font-family: {FONT_FAMILY};
    outline: none;
}}
QWidget {{
    color: {TEXT};
    font-size: 14px;
    background: transparent;
}}
QMainWindow, QDialog {{
    background: {BG};
}}
QWidget#rootBackground {{
    background: {BG};
}}
QWidget#sidebar {{
    background: {SIDEBAR};
    border-right: 1px solid {BORDER_SOFT};
}}
QWidget#topBar {{
    background: {BG};
    border-bottom: 1px solid {BORDER_SOFT};
}}
QFrame#card {{
    background: {CARD};
    border: 1px solid {BORDER};
    border-radius: 18px;
}}
QFrame#cardSoft {{
    background: {CARD_SOFT};
    border: 1px solid {BORDER_SOFT};
    border-radius: 16px;
}}
QFrame#inset {{
    background: #14171D;
    border: 1px solid {BORDER_SOFT};
    border-radius: 12px;
}}
QFrame#divider {{
    background: {BORDER_SOFT};
    border: none;
    max-height: 1px;
    min-height: 1px;
}}
QFrame#vipCard {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #2A2213, stop:0.45 #1D1A16, stop:1 #12151B);
    border: 1px solid #5A4A26;
    border-radius: 18px;
}}
QFrame#heroCard {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #18222B, stop:0.55 #151A21, stop:1 #12151B);
    border: 1px solid {BORDER};
    border-radius: 22px;
}}
QFrame#segWrap {{
    background: #14171D;
    border: 1px solid {BORDER_SOFT};
    border-radius: 12px;
}}
QFrame#noticeBar {{
    background: #221D12;
    border: 1px solid #4A3D1E;
    border-radius: 12px;
}}
QFrame#inset2 {{
    background: #14171D;
    border: 1px solid {BORDER_SOFT};
    border-radius: 14px;
}}
QFrame#dialogCard {{
    background: #171B22;
    border: 1px solid #313846;
    border-radius: 18px;
}}
QFrame#toast {{
    background: #222834;
    border: 1px solid #3C4556;
    border-radius: 12px;
}}
QFrame#serverCard {{
    background: #191D25;
    border: 1px solid {BORDER};
    border-radius: 14px;
}}
QFrame#serverCard[hover="true"] {{
    background: #202532;
    border-color: #3B4352;
}}
QFrame#serverCard[cardState="selected"] {{
    background: #102A35;
    border-color: {ACCENT};
}}
QFrame#serverCard[cardState="connected"] {{
    background: #0F2822;
    border-color: {SUCCESS};
}}
QFrame#serverCard[cardState="busy"] {{
    background: #102A35;
    border-color: {ACCENT};
}}
QFrame#menuRow {{
    background: {CARD};
    border: 1px solid {BORDER};
    border-radius: 14px;
}}
QFrame#menuRow[hover="true"] {{
    background: {CARD_HOVER};
    border-color: #3B4352;
}}
QFrame#orderRow {{
    background: #171B22;
    border: 1px solid {BORDER_SOFT};
    border-radius: 14px;
}}
QFrame#iconBadge {{
    background: #232A36;
    border-radius: 11px;
}}
QFrame#iconBadgeAccent {{
    background: {ACCENT_SOFT};
    border: 1px solid rgba(0, 183, 238, 0.35);
    border-radius: 11px;
}}
QFrame#iconBadgeGold {{
    background: rgba(245, 196, 81, 0.14);
    border: 1px solid rgba(245, 196, 81, 0.32);
    border-radius: 11px;
}}
QFrame#iconBadgeSuccess {{
    background: rgba(35, 209, 139, 0.13);
    border: 1px solid rgba(35, 209, 139, 0.32);
    border-radius: 11px;
}}
QFrame#iconBadgeDanger {{
    background: rgba(255, 92, 108, 0.12);
    border: 1px solid rgba(255, 92, 108, 0.3);
    border-radius: 11px;
}}
QLabel {{
    background: transparent;
    border: none;
}}
QLabel#pageTitle {{
    font-size: 26px;
    font-weight: 800;
    color: {TEXT};
}}
QLabel#pageSubtitle {{
    font-size: 13px;
    color: {TEXT_MUTED};
}}
QLabel#sectionTitle {{
    font-size: 17px;
    font-weight: 700;
    color: {TEXT};
}}
QLabel#cardTitle {{
    font-size: 15px;
    font-weight: 700;
    color: {TEXT};
}}
QLabel#muted {{
    color: {TEXT_MUTED};
}}
QLabel#dim {{
    color: {TEXT_DIM};
}}
QLabel#accent {{
    color: {ACCENT_LIGHT};
}}
QLabel#gold {{
    color: {GOLD_LIGHT};
}}
QLabel#danger {{
    color: {DANGER};
}}
QLabel#success {{
    color: {SUCCESS};
}}
QLabel#pill {{
    background: {ACCENT_SOFT};
    color: {ACCENT_LIGHT};
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 600;
}}
QLabel#pillGold {{
    background: rgba(245, 196, 81, 0.16);
    color: {GOLD_LIGHT};
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 700;
}}
QLabel#pillMuted {{
    background: #222733;
    color: {TEXT_SOFT};
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 500;
}}
QLabel#pillSuccess {{
    background: rgba(35, 209, 139, 0.14);
    color: {SUCCESS};
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 600;
}}
QLabel#errorLabel {{
    color: {DANGER};
    font-size: 12px;
    padding: 2px 2px;
}}
QLabel#hintLabel {{
    color: {TEXT_MUTED};
    font-size: 12px;
}}

QLineEdit {{
    background: #12161D;
    border: 1px solid {BORDER};
    border-radius: 11px;
    padding: 11px 14px;
    color: {TEXT};
    font-size: 14px;
    selection-background-color: {ACCENT};
    selection-color: #06181F;
}}
QLineEdit:hover {{
    border-color: #39404D;
}}
QLineEdit:focus {{
    border: 1px solid {ACCENT};
    background: #121A21;
}}
QLineEdit:disabled {{
    color: {TEXT_DIM};
    background: #101318;
}}
QLineEdit::placeholder {{
    color: {TEXT_DIM};
}}
QLineEdit#searchInput {{
    padding-left: 38px;
    border-radius: 12px;
}}

QPushButton {{
    border: none;
    font-size: 14px;
    font-weight: 600;
    padding: 10px 18px;
    border-radius: 11px;
}}
QPushButton[role="primary"] {{
    background: {ACCENT};
    color: #04171E;
    font-weight: 700;
}}
QPushButton[role="primary"]:hover {{
    background: {ACCENT_LIGHT};
}}
QPushButton[role="primary"]:pressed {{
    background: {ACCENT_DARK};
}}
QPushButton[role="primary"]:disabled {{
    background: #173A46;
    color: #6F96A3;
}}
QPushButton[role="gold"] {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #F2C155, stop:1 #FFE29A);
    color: #2A1E05;
    font-weight: 800;
}}
QPushButton[role="gold"]:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #FFD673, stop:1 #FFF0BE);
}}
QPushButton[role="gold"]:pressed {{
    background: #D9A93F;
}}
QPushButton[role="ghost"] {{
    background: transparent;
    border: 1px solid {BORDER};
    color: {TEXT_SOFT};
    font-weight: 500;
}}
QPushButton[role="ghost"]:hover {{
    background: {CARD_HOVER};
    border-color: #3A4250;
    color: {TEXT};
}}
QPushButton[role="ghost"]:pressed {{
    background: {CARD};
}}
QPushButton[role="ghost"]:disabled {{
    color: {TEXT_DIM};
    border-color: {BORDER_SOFT};
}}
QPushButton[role="soft"] {{
    background: #202632;
    color: {TEXT_SOFT};
    font-weight: 500;
}}
QPushButton[role="soft"]:hover {{
    background: #2A3140;
    color: {TEXT};
}}
QPushButton[role="danger"] {{
    background: transparent;
    border: 1px solid rgba(255, 92, 108, 0.38);
    color: {DANGER};
    font-weight: 500;
}}
QPushButton[role="danger"]:hover {{
    background: rgba(255, 92, 108, 0.12);
    border-color: {DANGER};
}}
QPushButton[role="link"] {{
    background: transparent;
    color: {ACCENT_LIGHT};
    padding: 2px 2px;
    font-weight: 500;
}}
QPushButton[role="link"]:hover {{
    color: #7FE4FF;
}}
QPushButton[role="linkGold"] {{
    background: transparent;
    color: {GOLD_LIGHT};
    padding: 2px 2px;
    font-weight: 600;
}}
QPushButton[role="icon"] {{
    background: transparent;
    border-radius: 9px;
    padding: 6px;
}}
QPushButton[role="icon"]:hover {{
    background: #262C38;
}}
QPushButton[role="icon"]:pressed {{
    background: #1F242E;
}}
QPushButton[role="chip"] {{
    background: #151920;
    border: 1px solid {BORDER};
    color: {TEXT_SOFT};
    border-radius: 16px;
    padding: 7px 14px;
    font-size: 13px;
    font-weight: 500;
}}
QPushButton[role="chip"]:hover {{
    border-color: #3C4452;
    color: {TEXT};
}}
QPushButton[role="chip"]:checked {{
    background: {ACCENT_SOFT};
    border: 1px solid {ACCENT};
    color: {ACCENT_LIGHT};
    font-weight: 600;
}}
QPushButton[role="seg"] {{
    background: transparent;
    color: {TEXT_MUTED};
    border-radius: 9px;
    padding: 8px 20px;
    font-size: 13px;
    font-weight: 600;
}}
QPushButton[role="seg"]:hover {{
    color: {TEXT};
}}
QPushButton[role="seg"]:checked {{
    background: {ACCENT};
    color: #04171E;
}}
QPushButton[role="plan"] {{
    background: #151920;
    border: 1px solid {BORDER};
    border-radius: 14px;
    padding: 14px 10px;
    text-align: left;
    color: {TEXT_SOFT};
}}
QPushButton[role="plan"]:hover {{
    border-color: #3C4452;
    background: #1A1F28;
}}
QPushButton[role="plan"]:checked {{
    background: {ACCENT_SOFT};
    border: 1px solid {ACCENT};
    color: {TEXT};
}}
QPushButton[role="pay"] {{
    background: #151920;
    border: 1px solid {BORDER};
    border-radius: 12px;
    padding: 10px 12px;
    color: {TEXT_SOFT};
    font-weight: 500;
}}
QPushButton[role="pay"]:hover {{
    border-color: #3C4452;
}}
QPushButton[role="pay"]:checked {{
    background: {ACCENT_SOFT};
    border: 1px solid {ACCENT};
    color: {TEXT};
}}
QPushButton[role="pay"]:disabled {{
    color: {TEXT_DIM};
    background: #111419;
    border-color: {BORDER_SOFT};
}}
QPushButton[role="menu"] {{
    background: transparent;
    border-radius: 12px;
    padding: 12px 14px;
    text-align: left;
    color: {TEXT_SOFT};
    font-weight: 500;
}}
QPushButton[role="menu"]:hover {{
    background: #1F2530;
    color: {TEXT};
}}

QScrollArea {{
    background: transparent;
    border: none;
}}
QScrollArea > QWidget > QWidget {{
    background: transparent;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: #2E3542;
    border-radius: 4px;
    min-height: 32px;
}}
QScrollBar::handle:vertical:hover {{
    background: #414A5B;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
    background: transparent;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 8px;
    margin: 2px;
}}
QScrollBar::handle:horizontal {{
    background: #2E3542;
    border-radius: 4px;
    min-width: 32px;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0px;
    background: transparent;
}}

QToolTip {{
    background: #202632;
    color: {TEXT};
    border: 1px solid {BORDER};
    padding: 6px 9px;
    border-radius: 6px;
}}
QMenu {{
    background: #1A1E26;
    border: 1px solid {BORDER};
    border-radius: 10px;
    padding: 6px;
}}
QMenu::item {{
    padding: 8px 18px;
    border-radius: 6px;
}}
QMenu::item:selected {{
    background: #263040;
}}
QMenu::item:disabled {{
    color: {TEXT_MUTED};
    background: transparent;
}}
QMenu::separator {{
    height: 1px;
    background: {BORDER_SOFT};
    margin: 5px 10px;
}}
"""


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    app.setStyleSheet(STYLESHEET)
