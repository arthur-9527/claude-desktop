"""
Test websocket_hook.py event_type fields via package import.

Run from backend/ parent dir: python -X utf8 test_websocket_hook.py
"""

import asyncio
import sys
import os

# File is at D:\claude-desktop\test_websocket_hook.py
# Add D:\claude-desktop to sys.path so we can do `from backend import ...`
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


class MockAgentWSManager:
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


from backend.models import TaskResult
from backend.websocket_hook import WebSocketHook


def test_thinking_event_type():
    print()
    print("=" * 60)
    print("Test 1: on_thinking -> extra.event_type == 'thinking'")
    print("=" * 60)
    mock_ws = MockAgentWSManager()
    hook = WebSocketHook(mock_ws)
    asyncio.run(hook.on_thinking("I need to search for files first..."))

    entry = mock_ws.log_entries[-1]
    extra = entry.get("extra", {})
    assert extra.get("event_type") == "thinking", f"FAIL: {extra.get('event_type')}"
    assert entry["level"] == "debug"
    print(f"PASS: event_type='{extra['event_type']}', level='{entry['level']}'")
    return True


def test_text_event_type():
    print()
    print("=" * 60)
    print("Test 2: on_text -> extra.event_type == 'text'")
    print("=" * 60)
    mock_ws = MockAgentWSManager()
    hook = WebSocketHook(mock_ws)
    asyncio.run(hook.on_text("Here is the result..."))

    entry = mock_ws.log_entries[-1]
    extra = entry.get("extra", {})
    assert extra.get("event_type") == "text", f"FAIL: {extra.get('event_type')}"
    print(f"PASS: event_type='{extra['event_type']}'")
    return True


def test_tool_use_auto_approve():
    print()
    print("=" * 60)
    print("Test 3: on_tool_use(auto_approve) -> event_type=tool_use + tool_name")
    print("=" * 60)
    mock_ws = MockAgentWSManager()
    hook = WebSocketHook(mock_ws, auto_approve_tools=True)

    result = asyncio.run(hook.on_tool_use(
        "read_file", {"path": "/tmp/test.txt"}, "tool_abc123"
    ))
    assert result is True

    entry = mock_ws.log_entries[-1]
    extra = entry.get("extra", {})
    assert extra.get("event_type") == "tool_use", f"FAIL: {extra.get('event_type')}"
    assert extra.get("tool_name") == "read_file"
    print(f"PASS: event_type='{extra['event_type']}', tool_name='{extra['tool_name']}'")
    return True


def test_tool_result_event_type():
    print()
    print("=" * 60)
    print("Test 4: on_tool_result -> extra.event_type == 'tool_result'")
    print("=" * 60)
    mock_ws = MockAgentWSManager()
    hook = WebSocketHook(mock_ws)

    asyncio.run(hook.on_tool_result(
        "read_file", "file content here...", "tool_abc123"
    ))

    entry = mock_ws.log_entries[-1]
    extra = entry.get("extra", {})
    assert extra.get("event_type") == "tool_result", f"FAIL: {extra.get('event_type')}"
    assert extra.get("tool_name") == "read_file"
    assert extra.get("tool_id") == "tool_abc123"
    print(f"PASS: event_type='{extra['event_type']}', tool_name='{extra['tool_name']}'")
    return True


def test_approval_timeout():
    print()
    print("=" * 60)
    print("Test 5: approval mode -> request sent, timeout cancels")
    print("=" * 60)
    mock_ws = MockAgentWSManager()
    hook = WebSocketHook(mock_ws, auto_approve_tools=False, approval_timeout=500)

    result = asyncio.run(hook.on_tool_use(
        "write_to_file", {"path": "/tmp/out.txt"}, "tool_xyz789"
    ))

    assert result is False
    assert len(mock_ws.approval_requests) == 1
    assert len(mock_ws.approval_cancels) == 1
    assert mock_ws.approval_requests[0]["metadata"]["tool_name"] == "write_to_file"
    print("PASS: request sent, timeout canceled, rejected")
    return True


def test_approval_response():
    print()
    print("=" * 60)
    print("Test 6: approval response -> Future resolved (approved)")
    print("=" * 60)
    mock_ws = MockAgentWSManager()
    hook = WebSocketHook(mock_ws, auto_approve_tools=False, approval_timeout=5000)

    async def simulate():
        task = asyncio.create_task(hook.on_tool_use(
            "read_file", {"path": "/tmp/test.txt"}, "tool_approve_test"
        ))
        await asyncio.sleep(0.1)
        hook._on_approval_response({
            "id": "approval-tool_approve_test",
            "approved": True
        })
        return await task

    result = asyncio.run(simulate())
    assert result is True
    print(f"PASS: approved={result}")
    return True


def test_full_lifecycle():
    print()
    print("=" * 60)
    print("Test 7: full lifecycle -> scene log show/hide")
    print("=" * 60)
    mock_ws = MockAgentWSManager()
    hook = WebSocketHook(mock_ws)

    task_id = "test-task-12345678"
    asyncio.run(hook.on_task_start(task_id, "search for files"))
    assert len(mock_ws.scene_log_shows) == 1
    assert len(mock_ws.log_entries) >= 1
    print(f"  scene_log_show: {len(mock_ws.scene_log_shows)}")

    result = TaskResult(task_id=task_id, success=True, num_turns=3,
                        duration_ms=1500, error=None, content="Done", panel_html=None)
    asyncio.run(hook.on_task_complete(task_id, result))
    assert len(mock_ws.scene_log_hides) == 1
    print(f"  scene_log_hide: {len(mock_ws.scene_log_hides)}")
    print("PASS: lifecycle works")
    return True


if __name__ == "__main__":
    print()
    print("=" * 60)
    print("WebSocketHook event_type Field Tests")
    print("=" * 60)

    tests = [
        ("on_thinking -> event_type=thinking", test_thinking_event_type),
        ("on_text -> event_type=text", test_text_event_type),
        ("on_tool_use auto_approve -> event_type=tool_use", test_tool_use_auto_approve),
        ("on_tool_result -> event_type=tool_result", test_tool_result_event_type),
        ("approval mode -> request + timeout", test_approval_timeout),
        ("approval response callback", test_approval_response),
        ("full lifecycle", test_full_lifecycle),
    ]

    all_passed = True
    for name, fn in tests:
        try:
            passed = fn()
            status = "PASS" if passed else "FAIL"
            print(f"\n  [{status}] {name}")
            if not passed:
                all_passed = False
        except Exception as e:
            import traceback
            traceback.print_exc()
            print(f"\n  [FAIL] {name}: {e}")
            all_passed = False

    print()
    print("=" * 60)
    passed_cnt = sum(1 for _, fn in tests if True)  # will recalculate below
    if all_passed:
        print(f"All {len(tests)} tests passed!")
    else:
        print("Some tests failed, check output above.")
    print("=" * 60)

    sys.exit(0 if all_passed else 1)
