"""Entry point for the 金牛加速器 Linux desktop client."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

if __package__ in (None, ""):  # allow `python3 jinniu_app/__main__.py`
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    __package__ = "jinniu_app"
    import jinniu_app  # noqa: F401

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication

from .constants import APP_NAME, APP_NAME_EN, APP_VERSION, RESOURCES_DIR, ensure_dirs
from .controller import AppController
from .ui import theme
from .ui.main_window import MainWindow


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="jinniu-vpn", description=f"{APP_NAME} ({APP_NAME_EN}) Linux ARM64 客户端")
    parser.add_argument("--version", action="store_true", help="显示版本信息并退出")
    args = parser.parse_args(argv)

    if args.version:
        print(f"{APP_NAME} {APP_VERSION} (Linux ARM64)")
        return 0

    ensure_dirs()
    try:
        QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    except Exception:
        pass

    app = QApplication(sys.argv[:1] if argv is not None else sys.argv)
    app.setApplicationName("jinniu-vpn")
    app.setApplicationDisplayName(APP_NAME)
    app.setOrganizationName("Jinniu")
    app.setDesktopFileName("jinniu-vpn")
    app.setQuitOnLastWindowClosed(False)
    icon_file = RESOURCES_DIR / "icon.png"
    if icon_file.exists():
        app.setWindowIcon(QIcon(str(icon_file)))
    theme.apply_theme(app)

    controller = AppController()
    window = MainWindow(controller, app)
    window.start()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())