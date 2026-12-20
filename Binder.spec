# -*- mode: python ; coding: utf-8 -*-
# Budowanie:  pyinstaller Binder.spec
# Dane użytkownika (folder "dane") NIE są pakowane do exe - program tworzy je obok exe.

a = Analysis(
    ['binder_radial.py'],
    pathex=[],
    binaries=[],
    datas=[('binder_icon.ico', '.'), ('ui', 'ui')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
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
    name='Binder',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['binder_icon.ico'],
)
