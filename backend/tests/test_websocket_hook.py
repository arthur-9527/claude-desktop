"""
测试 websocket_hook.py 的日志推送字段

验证 broadcast_log_entry 调用使用正确的 status/tool_name 参数。

运行: python -X utf8 test_websocket_hook.py
"""

import asyncio
import sys
import os
import importlib.util
from unittest.mock import AsyncMock, MagicMock, patch


# ===== Mock AgentWSManager =====

class MockAgentWSManager:
    """模拟 AgentWSManager，记录所有推送的消息"""

    def __init__(self):
        self.log_entries = []
        self.approval_requests = []
        self.approval_cancels = []
        self.html_shows = []
        self.scene_log_shows = []
        self.scene_log_hides = []
        self._on_approval_response = None

    def set_on_approval_response(self, callback):
        self._on_approval_response = callback

    async def broadcast_log_entry(self, **kwargs):
        self.log_entries.append(kwargs)

    async def broadcast_approval_request(self, **kwargs):
        self.approval_requests.append(kwargs)

    async def broadcast_approval_cancel(self, **kwargs):
        self.approval_cancels.append(kwargs)

    async def broadcast_html_show(self, **kwargs):
        self.html_shows.append(kwargs)

    async def broadcast_scene_log_show(self, **kwargs):
        self.scene_log_shows.append(kwargs)

    async def broadcast_scene_log_hide(self, **kwargs):
        self.scene_log_hides.append(kwargs)


# ===== 从 models.py 加载 TaskResult =====
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from models import TaskResult


# ===== 使用 importlib 加载 websocket_hook 模块 =====
import types

hooks_mod = types.ModuleType("hooks")
hook_file = os.path.join(os.path.dirname(__file__), "hooks.py")
hooks_spec = importlib.util.spec_from_file_location("hooks", hook_file)
hooks_real = importlib.util.module_from_spec(hooks_spec)
sys.modules["hooks"] = hooks_real
hooks_spec.loader.exec_module(hooks_real)

models_mod = types.ModuleType("models")
models_mod.TaskResult = TaskResult
sys.modules["models"] = models_mod

# 加载 websocket_hook 模块
hook_file = os.path.join(os.path.dirname(__file__), "websocket_hook.py")
hook_spec = importlib.util.spec_from_file_location("websocket_hook", hook_file)
hook_mod = importlib.util.module_from_spec(hook_spec)
hook_spec.loader.exec_module(hook_mod)

WebSocketHook = hook_mod.WebSocketHook


def test_thinking_status():
    """测试: on_thinking 推送 status='thinking'"""
    print()
    print("=" * 60)
    print("测试 1: on_thinking -> status == 'thinking'")
    print("=" * 60)

    mock_ws = MockAgentWSManager()
    hook = WebSocketHook(mock_ws)

    asyncio.run(hook.on_thinking("I need to search for files first..."))

    if mock_ws.log_entries:
        entry = mock_ws.log_entries[-1]
        actual = entry.get("status")
        assert actual == "thinking", f"FAIL: status={actual}, expected='thinking'"
        assert entry["level"] == "debug"
        assert entry["source"] == "agent"
        print(f"PASS: status='{entry['status']}', level='{entry['level']}'")
    else:
        print("FAIL: no log entries pushed")
        return False
    return True


def test_text_status():
    """测试: on_text 推送 status='text'"""
    print()
    print("=" * 60)
    print("测试 2: on_text -> status == 'text'")
    print("=" * 60)

    mock_ws = MockAgentWSManager()
    hook = WebSocketHook(mock_ws)

    asyncio.run(hook.on_text("Here is the result of your search..."))

    if mock_ws.log_entries:
        entry = mock_ws.log_entries[-1]
        actual = entry.get("status")
        assert actual == "text", f"FAIL: status={actual}, expected='text'"
        assert entry["level"] == "info"
        print(f"PASS: status='{entry['status']}', level='{entry['level']}'")
    else:
        print("FAIL: no log entries pushed")
        return False
    return True


def test_tool_use_auto_approve():
    """测试: on_tool_use (auto_approve) 推送 status='tool_use' 和 tool_name"""
    print()
    print("=" * 60)
    print("测试 3: on_tool_use (auto_approve) -> status='tool_use' + tool_name")
    print("=" * 60)

    mock_ws = MockAgentWSManager()
    hook = WebSocketHook(mock_ws, auto_approve_tools=True)

    result = asyncio.run(hook.on_tool_use(
        tool_name="read_file",
        tool_input={"path": "/tmp/test.txt"},
        tool_id="tool_abc123"
    ))

    assert result is True, "auto_approve should return True"

    if mock_ws.log_entries:
        entry = mock_ws.log_entries[-1]
        actual_status = entry.get("status")
        actual_tool = entry.get("tool_name")
        assert actual_status == "tool_use", f"FAIL: status={actual_status}, expected='tool_use'"
        assert actual_tool == "read_file", f"FAIL: tool_name={actual_tool}, expected='read_file'"
        print(f"PASS: status='{actual_status}', tool_name='{actual_tool}', result=True")
    else:
        print("FAIL: no log entries pushed")
        return False
    return True


def test_tool_result_status():
    """测试: on_tool_result 推送 status='tool_result'"""
    print()
    print("=" * 60)
    print("测试 4: on_tool_result -> status='tool_result'")
    print("=" * 60)

    mock_ws = MockAgentWSManager()
    hook = WebSocketHook(mock_ws)

    asyncio.run(hook.on_tool_result(
        tool_name="read_file",
        tool_result="file content here...",
        tool_id="tool_abc123"
    ))

    if mock_ws.log_entries:
        entry = mock_ws.log_entries[-1]
        actual = entry.get("status")
        assert actual == "tool_result", f"FAIL: status={actual}, expected='tool_result'"
        assert entry.get("tool_name") == "read_file"
        print(f"PASS: status='{actual}', tool_name='{entry['tool_name']}'")
    else:
        print("FAIL: no log entries pushed")
        return False
    return True


def test_tool_use_approval_mode():
    """测试: on_tool_use (no auto_approve) → create_permission_handler 超时触发"""
    print()
    print("=" * 60)
    print("测试 5: can_use_tool (approval mode) -> approval:request + timeout cancel")
    print("=" * 60)

    mock_ws = MockAgentWSManager()
    hook = WebSocketHook(mock_ws, auto_approve_tools=False, approval_timeout=500)

    async def simulate():
        handler = await hook.create_permission_handler()
        try:
            from claude_agent_sdk.types import ToolPermissionContext
            ctx = ToolPermissionContext()
        except ImportError:
            ctx = object()
        return await handler("write_to_file", {"path": "/tmp/out.txt", "content": "hello"}, ctx)

    result = asyncio.run(simulate())

    # 超时应返回 PermissionResultDeny
    assert hasattr(result, 'message'), f"should be PermissionResultDeny, got: {type(result)}"
    assert len(mock_ws.approval_requests) == 1, \
        f"should have 1 approval request, got: {len(mock_ws.approval_requests)}"
    assert len(mock_ws.approval_cancels) == 1, \
        f"should have 1 cancel notification, got: {len(mock_ws.approval_cancels)}"

    req = mock_ws.approval_requests[0]
    metadata = req.get("metadata", {})
    assert metadata.get("tool_name") == "write_to_file"

    print(f"PASS: approval request sent, timeout canceled")


def test_approval_response_callback():
    """测试: 前端审批响应 → Future.set_result(True)"""
    print()
    print("=" * 60)
    print("测试 6: 审批响应回调 -> Future resolved")
    print("=" * 60)

    mock_ws = MockAgentWSManager()
    hook = WebSocketHook(mock_ws, auto_approve_tools=False, approval_timeout=5000)

    async def simulate():
        handler = await hook.create_permission_handler()
        try:
            from claude_agent_sdk.types import ToolPermissionContext
            ctx = ToolPermissionContext()
        except ImportError:
            ctx = object()

        task = asyncio.create_task(handler("read_file", {"path": "/tmp/test.txt"}, ctx))
        await asyncio.sleep(0.1)

        # 模拟前端响应批准（通过 ws_manager 回调调用 _on_approval_response）
        req = mock_ws.approval_requests[0]
        approval_id = req.get("id")
        hook._on_approval_response({"id": approval_id, "approved": True})

        result = await task
        return result

    result = asyncio.run(simulate())
    # PermissionResultAllow 应存在
    assert result is not None
    assert not hasattr(result, 'message'), "should be Allow, not Deny"
    print(f"PASS: approval response handled, result={type(result).__name__}")


def test_full_lifecycle():
    """测试: 完整生命周期 on_task_start -> on_task_complete"""
    print()
    print("=" * 60)
    print("测试 7: 完整生命周期 -> scene log show/hide")
    print("=" * 60)

    mock_ws = MockAgentWSManager()
    hook = WebSocketHook(mock_ws)

    task_id = "test-task-12345678"
    prompt = "search for files"

    asyncio.run(hook.on_task_start(task_id, prompt))

    assert len(mock_ws.scene_log_shows) == 1
    assert len(mock_ws.log_entries) >= 1

    print(f"  scene_log_show: {len(mock_ws.scene_log_shows)} entries")
    print(f"  log_entry: {len(mock_ws.log_entries)} entries")
    print("  on_task_start OK")

    result = TaskResult(
        task_id=task_id,
        success=True,
        num_turns=3,
        duration_ms=1500,
        error=None,
        result_text="Done",
        panel_html=None,
    )
    asyncio.run(hook.on_task_complete(task_id, result))

    assert len(mock_ws.scene_log_hides) == 1

    print(f"  scene_log_hide: {len(mock_ws.scene_log_hides)} entries")
    print("  on_task_complete OK")

    print("PASS: full lifecycle works correctly")


if __name__ == "__main__":
    print()
    print("=" * 60)
    print("WebSocketHook Status Field Tests")
    print("=" * 60)

    all_passed = True
    results = []

    tests = [
        ("on_thinking -> status=thinking", test_thinking_status),
        ("on_text -> status=text", test_text_status),
        ("on_tool_use -> status=tool_use + tool_name", test_tool_use_auto_approve),
        ("on_tool_result -> status=tool_result", test_tool_result_status),
        ("can_use_tool approval mode -> request + timeout", test_tool_use_approval_mode),
        ("approval response callback -> Future resolved", test_approval_response_callback),
        ("full lifecycle -> scene log show/hide", test_full_lifecycle),
    ]

    for name, test_fn in tests:
        try:
            passed = test_fn()
            results.append((name, passed, None))
            if not passed:
                all_passed = False
        except Exception as e:
            import traceback
            traceback.print_exc()
            results.append((name, False, str(e)))
            all_passed = False

    print()
    print("=" * 60)
    print("Test Summary")
    print("=" * 60)
    for name, passed, error in results:
        status = "PASS" if passed else "FAIL"
        emoji = "[OK]" if passed else "[XX]"
        print(f"  {emoji} {status}: {name}")
        if error:
            print(f"       {error}")

    passed_count = sum(1 for _, p, _ in results if p)
    total = len(results)
    print(f"\n  {passed_count}/{total} tests passed")

    if all_passed:
        print("  All tests passed!")
    else:
        print(f"  {total - passed_count} tests failed")

    sys.exit(0 if all_passed else 1)
