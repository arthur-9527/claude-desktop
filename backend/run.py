"""
PyInstaller 打包入口文件

解决相对导入问题：将 backend 包作为绝对导入使用

打包命令:
    cd backend
    pyinstaller run.spec

环境变量:
    BACKEND_PORT=8765
    BACKEND_HOST=127.0.0.1
"""

import sys
import os

# 添加 backend 的父目录到 path（即项目根目录）
_project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

# 现在可以使用绝对导入了
from backend.main import main
import asyncio

if __name__ == "__main__":
    asyncio.run(main())