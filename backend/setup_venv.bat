@echo off
echo ============================================
echo   Backend 环境安装 (venv)
echo ============================================

:: 创建 virtualenv
python -m venv .venv

:: 激活并安装依赖
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt

echo.
echo ============================================
echo   ✅ 安装完成！
echo   启动方式: npm run dev
echo ============================================
pause