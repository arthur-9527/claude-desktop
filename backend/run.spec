# -*- mode: python ; coding: utf-8 -*-

block_cipher = None

a = Analysis(
    ['run.py'],
    pathex=[],
    binaries=[],
    datas=[
        # 单独列出 .claude 中的文件，使用 settings_default.json 作为模板
        ('.claude/persona.md', 'backend/.claude'),
        ('.claude/preferences.md', 'backend/.claude'),
        ('.claude/settings_default.json', 'backend/.claude'),
    ],
    hiddenimports=[
        'backend',
        'backend.server',
        'backend.ws_manager',
        'backend.agent',
        'backend.config',
        'backend.db',
        'backend.session_store',
        'backend.message_types',
        'backend.models',
        'backend.hooks',
        'backend.websocket_hook',
        'backend.image_cache',
        'backend.image_store',
        'backend.desktop_client',
        'backend.desktop_tools',
        'backend.skill_loader',
        'backend.skill_tools',
        'backend.context_memory',
        'backend.user_prefs',
        'backend.session_manager',
        'loguru',
        'websockets',
        'yaml',
        'asyncio',
        'json',
        'urllib',
        'signal',
        'logging',
        'aiohttp',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'tkinter',
        'matplotlib',
        'numpy',
        'pandas',
        'PIL',
    ],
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
    name='ai-backend',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

# 使用 onedir 模式：exe + 依赖文件夹，无需临时解压
# 输出: dist/ai-backend/
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='ai-backend',
)
