# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for 金牛加速器 Windows x64 (one-file, GUI, admin manifest).

Build from the repository root:

    pyinstaller packaging/windows/jinniu-vpn.spec --noconfirm \
        --distpath dist/windows --workpath build/windows

The OpenVPN 2.6.22 MSI must be placed at
packaging/windows/OpenVPN-2.6.22-I001-amd64.msi first (CI downloads and
checksums it; it is not committed to git).
"""

from pathlib import Path

ROOT = Path(SPECPATH).resolve().parents[2]
MSI = ROOT / "packaging" / "windows" / "OpenVPN-2.6.22-I001-amd64.msi"
ICON = ROOT / "resources" / "icon.ico"

if not MSI.is_file():
    raise SystemExit(f"OpenVPN MSI not found: {MSI}")
if not ICON.is_file():
    raise SystemExit(f"Application icon not found: {ICON}")

datas = [
    (str(ROOT / "assets"), "assets"),
    (str(ROOT / "resources"), "resources"),
    (str(ROOT / "README.md"), "."),
    (str(MSI), "."),
]

a = Analysis(
    [str(ROOT / "packaging" / "windows" / "entry.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "unittest", "pydoc_data", "test"],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="jinniu-vpn",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ICON),
    uac_admin=True,
)
