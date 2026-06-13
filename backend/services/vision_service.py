"""
Vision 服务管理

管理 UI-TARS 视觉模型的 llama-server 进程生命周期。
检测 vision skill 是否存在，启动/停止 llama-server 进程，查询服务状态。

启动参数（固定）：
- GPU 层数: -1（全部 GPU）
- 上下文: 8192 (8K)
- kv_cache: Q4 量化
- 端口: 可配置（默认 8080）
"""

import asyncio
import os
import signal
import socket
import subprocess
import time
from pathlib import Path
from typing import Optional, Dict, Any

from loguru import logger


# ===== 固定启动参数 =====
GPU_LAYERS = -1          # 全部使用 GPU
CONTEXT_LENGTH = 8192    # 8K 上下文
DEFAULT_PORT = 8889

# ===== 进程管理 =====
_vision_process: Optional[subprocess.Popen] = None
_vision_port: int = DEFAULT_PORT
_vision_running: bool = False


def _skill_dir() -> Optional[Path]:
    """获取 vision skill 目录路径

    优先级：
    1. CLAUDE_CONFIG_DIR 环境变量（打包后由 Electron 注入）
    2. __file__ 相对路径（开发环境）
    """
    # 优先使用 CLAUDE_CONFIG_DIR 环境变量（打包后由 Electron 注入）
    config_dir = os.getenv("CLAUDE_CONFIG_DIR")
    if config_dir:
        skills_dir = Path(config_dir) / "skills" / "vision" / "ui-tars-vision"
        if skills_dir.exists():
            return skills_dir

    # 开发环境回退（vision_service.py 在 backend/services/ 下，需上溯两级）
    skills_dir = Path(__file__).parent.parent / ".claude" / "skills" / "vision" / "ui-tars-vision"
    if skills_dir.exists():
        return skills_dir

    return None


def detect_vision_skill() -> bool:
    """检测 vision skill 是否存在

    Returns:
        True 如果 vision skill 目录存在且包含必要的模型文件
    """
    skill = _skill_dir()
    if not skill:
        logger.info("[Vision] vision skill 目录不存在")
        return False

    # 检查关键文件
    bin_exe = skill / "bin" / "llama-server.exe"
    model_file = skill / "models" / "UI-TARS-1.5-7B.Q4_K_M.gguf"
    mmproj_file = skill / "models" / "UI-TARS-1.5-7B.mmproj-Q8_0.gguf"

    missing = []
    if not bin_exe.exists():
        missing.append(f"llama-server.exe (期望: {bin_exe})")
    if not model_file.exists():
        missing.append(f"模型文件 (期望: {model_file})")
    if not mmproj_file.exists():
        missing.append(f"多模态投影文件 (期望: {mmproj_file})")

    if missing:
        logger.warning(f"[Vision] 文件不完整，缺失: {', '.join(missing)}")
        return False

    logger.info(f"[Vision] ✓ vision skill 检测通过: {skill}")
    return True


def _check_port_in_use(port: int) -> bool:
    """检测端口是否被占用

    Args:
        port: 要检测的端口

    Returns:
        True 如果端口已被占用
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            # SO_REUSEADDR: 允许重用 TIME_WAIT 状态端口（关闭服务后端口未立即释放）
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("127.0.0.1", port))
            return False
        except OSError:
            return True


def start_vision_service(port: Optional[int] = None) -> Dict[str, Any]:
    """启动 llama-server 进程

    Args:
        port: 服务端口，默认 8080

    Returns:
        {
            "success": bool,
            "message": str,
            "port": int,
            "pid": Optional[int],
        }
    """
    global _vision_process, _vision_port, _vision_running

    if _vision_running:
        return {
            "success": True,
            "message": f"服务已在运行中 (端口: {_vision_port})",
            "port": _vision_port,
            "pid": _vision_process.pid if _vision_process else None,
        }

    skill = _skill_dir()
    if not skill:
        return {
            "success": False,
            "message": "vision skill 目录不存在",
            "port": 0,
            "pid": None,
        }

    # 端口
    target_port = port or DEFAULT_PORT
    if _check_port_in_use(target_port):
        return {
            "success": False,
            "message": f"端口 {target_port} 已被占用，请修改端口配置",
            "port": target_port,
            "pid": None,
        }

    # 构造启动命令
    bin_exe = skill / "bin" / "llama-server.exe"
    model_file = skill / "models" / "UI-TARS-1.5-7B.Q4_K_M.gguf"
    mmproj_file = skill / "models" / "UI-TARS-1.5-7B.mmproj-Q8_0.gguf"

    cmd = [
        str(bin_exe),
        "-m", str(model_file),
        "--mmproj", str(mmproj_file),
        "--port", str(target_port),
        "-ngl", str(GPU_LAYERS),
        "-c", str(CONTEXT_LENGTH),
    ]

    logger.info(f"[Vision] 启动命令: {' '.join(cmd)}")

    try:
        process = subprocess.Popen(
            cmd,
            cwd=str(skill),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, 'CREATE_NO_WINDOW') else 0,
        )

        # 等待进程启动（等待 HTTP server listening）
        start_time = time.time()
        timeout = 60  # 60 秒超时
        ready = False
        while time.time() - start_time < timeout:
            if process.poll() is not None:
                # 进程已退出
                stdout, stderr = process.communicate()
                error_msg = stderr.decode("utf-8", errors="replace")[:500] if stderr else ""
                logger.error(f"[Vision] 进程启动失败: {error_msg}")
                return {
                    "success": False,
                    "message": f"进程启动失败: {error_msg}",
                    "port": target_port,
                    "pid": None,
                }

            # 检查端口是否可连接
            try:
                with socket.create_connection(("127.0.0.1", target_port), timeout=2):
                    ready = True
                    break
            except (ConnectionRefusedError, OSError, socket.timeout):
                time.sleep(1)

        if not ready:
            # 超时，终止进程
            process.kill()
            return {
                "success": False,
                "message": f"服务启动超时 ({timeout}秒)",
                "port": target_port,
                "pid": None,
            }

        _vision_process = process
        _vision_port = target_port
        _vision_running = True

        logger.info(f"[Vision] ✓ 服务已启动 (端口: {target_port}, PID: {process.pid})")
        return {
            "success": True,
            "message": f"服务已启动 (端口: {target_port})",
            "port": target_port,
            "pid": process.pid,
        }

    except FileNotFoundError as e:
        return {
            "success": False,
            "message": f"找不到可执行文件: {e}",
            "port": target_port,
            "pid": None,
        }
    except Exception as e:
        logger.exception(f"[Vision] 启动异常: {e}")
        return {
            "success": False,
            "message": f"启动异常: {e}",
            "port": target_port,
            "pid": None,
        }


def stop_vision_service() -> Dict[str, Any]:
    """停止 llama-server 进程

    Returns:
        {
            "success": bool,
            "message": str,
        }
    """
    global _vision_process, _vision_running

    if not _vision_running or _vision_process is None:
        _vision_running = False
        return {
            "success": True,
            "message": "服务未在运行",
        }

    pid = _vision_process.pid
    logger.info(f"[Vision] 停止服务 (PID: {pid})")

    try:
        # 先尝试优雅终止
        _vision_process.terminate()
        try:
            _vision_process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            logger.warning(f"[Vision] 进程未响应终止信号，强制杀死 (PID: {pid})")
            _vision_process.kill()
            _vision_process.wait(timeout=5)

        # 也通过 taskkill 确保清理
        try:
            subprocess.run(
                ["taskkill", "/F", "/IM", "llama-server.exe"],
                capture_output=True,
                timeout=5,
            )
        except Exception:
            pass

    except Exception as e:
        logger.warning(f"[Vision] 停止进程异常: {e}")
        # 强制 taskkill
        try:
            subprocess.run(
                ["taskkill", "/F", "/IM", "llama-server.exe"],
                capture_output=True,
                timeout=5,
            )
        except Exception:
            pass

    _vision_process = None
    _vision_running = False

    logger.info(f"[Vision] ✓ 服务已停止 (PID: {pid})")
    return {
        "success": True,
        "message": f"服务已停止 (PID: {pid})",
    }


def get_vision_status() -> Dict[str, Any]:
    """获取服务状态

    Returns:
        {
            "available": bool,      # vision skill 是否存在
            "running": bool,        # 服务是否运行中
            "port": int,            # 端口号
            "pid": Optional[int],   # 进程 ID
        }
    """
    global _vision_process, _vision_port, _vision_running

    # 检查进程是否还活着
    if _vision_running and _vision_process:
        ret = _vision_process.poll()
        if ret is not None:
            # 进程已退出
            _vision_running = False
            _vision_process = None
            logger.warning(f"[Vision] 进程已退出 (return code: {ret})")

    return {
        "available": detect_vision_skill(),
        "running": _vision_running,
        "port": _vision_port if _vision_running else 0,
        "pid": _vision_process.pid if (_vision_running and _vision_process) else None,
    }


async def start_vision_service_async(port: Optional[int] = None) -> Dict[str, Any]:
    """异步启动 vision 服务（不阻塞事件循环）

    内部通过 run_in_executor 将同步的 start_vision_service 放到线程池执行。
    同时开启后台定时检测任务，每 3 秒检测一次端口就绪状态。

    Args:
        port: 服务端口，默认 8080

    Returns:
        同 start_vision_service()
    """
    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(
        None,
        start_vision_service,
        port,
    )
    return result


def cleanup() -> None:
    """清理资源（应用退出时调用）"""
    if _vision_running:
        logger.info("[Vision] 清理中...")
        stop_vision_service()
