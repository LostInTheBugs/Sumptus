# -*- mode: python ; coding: utf-8 -*-
# Sumptus Desktop — PyInstaller spec (onedir, no console).
# Build: pyinstaller --clean --noconfirm desktop/sumptus.spec   (from the repo root)
# macOS: same command on a Mac → dist/Sumptus.app (BUNDLE; .icns committed —
#        regenerate with desktop/make_icns.py).
#
# onedir and not onefile: onefile self-extracts to %TEMP% and re-launches,
# which trips Windows Defender heuristics (a sibling project hit a
# "Behavior:Win32/DefenseEvasion.A!ml" false positive that way).

import os
import sys

ROOT = os.path.abspath(os.path.join(SPECPATH, '..'))  # repository root, absolute
BACKEND = os.path.join(ROOT, 'backend')

# --- Windows version info (regenerated from VERSION at every build) ---
_ver = open(os.path.join(ROOT, 'VERSION'), encoding='utf-8').read().strip()
_nums = tuple(([int(x) for x in _ver.split('.')] + [0, 0, 0, 0])[:4])
_vi = os.path.join(SPECPATH, 'version_info.txt')
with open(_vi, 'w', encoding='utf-8') as f:
    f.write(f'''VSVersionInfo(
  ffi=FixedFileInfo(filevers={_nums}, prodvers={_nums}, mask=0x3f, flags=0x0,
    OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'LostInTheBugs'),
      StringStruct('FileDescription', 'Sumptus - household expense tracking'),
      StringStruct('FileVersion', '{_ver}'),
      StringStruct('InternalName', 'Sumptus'),
      StringStruct('LegalCopyright', 'MIT License - github.com/LostInTheBugs/Sumptus'),
      StringStruct('OriginalFilename', 'Sumptus.exe'),
      StringStruct('ProductName', 'Sumptus'),
      StringStruct('ProductVersion', '{_ver}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])])
''')

a = Analysis(
    ['launcher.py'],
    pathex=[BACKEND],
    binaries=[],
    datas=[
        (os.path.join(BACKEND, 'app', 'static'), 'app/static'),  # UI served by the backend
        (os.path.join(ROOT, 'VERSION'), '.'),
    ],
    hiddenimports=[
        # uvicorn imports its implementations dynamically
        'uvicorn.logging',
        'uvicorn.loops', 'uvicorn.loops.auto', 'uvicorn.loops.asyncio',
        'uvicorn.protocols', 'uvicorn.protocols.http',
        'uvicorn.protocols.http.auto', 'uvicorn.protocols.http.h11_impl',
        'uvicorn.protocols.websockets', 'uvicorn.protocols.websockets.auto',
        'uvicorn.lifespan', 'uvicorn.lifespan.on',
        # native window (pywebview: platform picked at runtime)
        'webview',
        'webview.platforms.winforms', 'webview.platforms.edgechromium',
        'webview.platforms.gtk', 'webview.platforms.cocoa',
        # application package (seed is imported dynamically)
        'app', 'app.routes', 'app.routes.api', 'app.db', 'app.seed', 'app.updates', 'app.auth', 'app.recurring',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Sumptus',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon='sumptus.ico',
    version=_vi,
    disable_windowed_traceback=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name='Sumptus',
)

# --- macOS: .app bundle (icns icon, version in the Info.plist) -------------
# Only executed on macOS; on Windows/Linux the spec produces dist/Sumptus/.
if sys.platform == 'darwin':
    appl = BUNDLE(
        coll,
        name='Sumptus.app',
        icon='sumptus.icns',
        bundle_identifier='com.lostinthebugs.sumptus',
        version=_ver,
        info_plist={
            'NSHighResolutionCapable': True,
            'LSApplicationCategoryType': 'public.app-category.finance',
            'LSMinimumSystemVersion': '12.0',
            'NSHumanReadableCopyright': 'MIT License - github.com/LostInTheBugs/Sumptus',
        },
    )
