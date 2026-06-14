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
        # ===== backend 包（确保完整打包）=====
        'backend',
        # ===== server 层 =====
        'backend.server.server',
        'backend.server.ws_manager',
        # ===== core 层 =====
        'backend.core.agent',
        'backend.core.config',
        'backend.core.models',
        'backend.core.hooks',
        'backend.core.message_types',
        'backend.core.websocket_hook',
        # ===== database 层 =====
        'backend.database.db',
        'backend.database.session_store',
        'backend.database.session_summarizer',
        'backend.database.image_cache',
        'backend.database.image_store',
        # ===== tools 层（含 MCP 动态导入模块）=====
        'backend.tools.context_memory',
        'backend.tools.user_prefs',
        'backend.tools.desktop_client',
        'backend.tools.desktop_tools',
        'backend.tools.image_tools',
        'backend.tools.session_tools',
        'backend.tools.skill_tools',
        'backend.tools.skill_creator_tools',
        # ===== services 层 =====
        'backend.services.skill_loader',
        'backend.services.skill_manager',
        # ===== 第三方依赖 =====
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
