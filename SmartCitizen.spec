# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for ASOP Overlay (ASOP's edition of Smart Citizen,
# src/utils/edition.py). The program is ASOPOverlay.exe.

import os
import sys

sys.path.insert(0, os.path.join(SPECPATH, 'scripts', 'build'))
import uplink_bundle  # Citizen Uplink's page, third_party and module imports

# The release builds go through scripts/build/build_exe.py, which also writes
# the radio's .env beside the program (uplink_bundle.write_radio_env).

a = Analysis(
    ['src/main.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('VERSION.TXT', '.'),
        ('ASOP_VERSION.TXT', '.'),
        ('docs/ABOUT.md', 'docs'),
        ('docs/HELP.md', 'docs'),
        ('docs/LEGAL.md', 'docs'),
        ('docs/FAQ.md', 'docs'),
        ('assets', 'assets'),
        ('patches', 'patches'),
        ('languages', 'languages'),
        ('scripts/generate_enhancements_ini.py', 'scripts'),
        *uplink_bundle.DATA_DIRS,
    ],
    # `scripts/generate_enhancements_ini.py` is bundled as a data file (not
    # analyzed as a Python module), so PyInstaller doesn't follow its
    # imports. Without this hint its `from src.utils.progress_sink import
    # ProgressSink` silently hits the `except ImportError: _sink = None`
    # branch in the frozen build and the Generate Enhancements run shows an
    # indeterminate bar the whole time even though the determinate-progress
    # plumbing is otherwise intact. dataforge_patcher survives by accident
    # because main_window.py also imports it for apply_patches; listed here
    # as belt + suspenders so a future main_window refactor can't break it.
    hiddenimports=[
        'PyQt6.QtCore', 'PyQt6.QtGui', 'PyQt6.QtWidgets',
        'src.utils.progress_sink',
        'src.utils.dataforge_patcher',
        'cryptography.hazmat.primitives.asymmetric.ed25519',
        *uplink_bundle.hidden_imports(),
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludedimports=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=None,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=None)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='ASOPOverlay',
    icon='assets/logo.ico',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='ASOPOverlay',
)
