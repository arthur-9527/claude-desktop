"""
会话状态管理器

管理 Agent 会话的创建、状态转换、超时清理。
支持异步操作和并发安全。
"""

import asyncio
import time
from typing import Optional, Dict, List, Callable, Any
from dataclasses import dataclass
from loguru import logger

from .models import SessionState, SessionStatus, generate_session_id
from .config import get_config


class SessionManager:
    """会话状态管理器
    
    功能：
    - 会话创建与获取
    - 状态查询与更新
    - 并发安全（asyncio.Lock）
    - 空闲超时清理
    
    使用方式：
        manager = SessionManager()
        
        # 获取或创建会话
        session = await manager.get_or_create("user_123")
        
        # 检查状态
        status = await manager.get_status("user_123")
        
        # 设置状态
        await manager.set_running("user_123", "task_456")
        await manager.set_idle("user_123")
        
        # 等待会话空闲
        await manager.wait_for_idle("user_123", timeout=60.0)
    """
    
    def __init__(
        self,
        idle_timeout: Optional[float] = None,
        max_sessions: Optional[int] = None,
    ):
        """初始化会话管理器
        
        Args:
            idle_timeout: 空闲超时（秒），默认从配置读取
            max_sessions: 最大会话数，默认从配置读取
        """
        config = get_config()
        self._idle_timeout = idle_timeout or config.session_idle_timeout
        self._max_sessions = max_sessions or config.max_sessions
        
        # 会话存储
        self._sessions: Dict[str, SessionState] = {}
        
        # 并发锁
        self._lock = asyncio.Lock()
        
        # 状态变化事件（用于等待）
        self._status_events: Dict[str, asyncio.Event] = {}
        
        # 清理任务
        self._cleanup_task: Optional[asyncio.Task] = None
        self._running = False
    
    async def start(self) -> None:
        """启动会话管理器（启动清理任务）"""
        if self._running:
            return
        
        self._running = True
        self._cleanup_task = asyncio.create_task(self._cleanup_loop())
        logger.info(f"[SessionManager] 已启动, idle_timeout={self._idle_timeout}s")
    
    async def stop(self) -> None:
        """停止会话管理器"""
        self._running = False
        
        if self._cleanup_task:
            self._cleanup_task.cancel()
            try:
                await self._cleanup_task
            except asyncio.CancelledError:
                pass
            self._cleanup_task = None
        
        self._sessions.clear()
        self._status_events.clear()
        logger.info("[SessionManager] 已停止")
    
    # ===== 会话操作 =====
    
    async def get_or_create(
        self,
        session_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SessionState:
        """获取或创建会话
        
        Args:
            session_id: 会话 ID，为空则自动生成
            metadata: 会话元数据
        
        Returns:
            SessionState: 会话状态对象
        """
        if not session_id:
            session_id = generate_session_id()
        
        async with self._lock:
            if session_id not in self._sessions:
                # 检查会话数量限制
                if len(self._sessions) >= self._max_sessions:
                    # 触发清理
                    await self._cleanup_idle_sessions()
                    
                    # 如果仍然超限，移除最老的空闲会话
                    if len(self._sessions) >= self._max_sessions:
                        await self._evict_oldest_idle_session()
                
                # 创建新会话
                session = SessionState(
                    session_id=session_id,
                    metadata=metadata or {},
                )
                self._sessions[session_id] = session
                self._status_events[session_id] = asyncio.Event()
                
                logger.debug(f"[SessionManager] 创建会话: {session_id}")
            
            session = self._sessions[session_id]
            session.touch()
            return session
    
    async def get(self, session_id: str) -> Optional[SessionState]:
        """获取会话（不创建）
        
        Args:
            session_id: 会话 ID
        
        Returns:
            SessionState 或 None
        """
        async with self._lock:
            return self._sessions.get(session_id)
    
    async def delete(self, session_id: str) -> bool:
        """删除会话
        
        Args:
            session_id: 会话 ID
        
        Returns:
            是否删除成功
        """
        async with self._lock:
            if session_id in self._sessions:
                session = self._sessions[session_id]
                history_count = len(session.message_history)
                logger.info(
                    f"[SessionManager] 🗑️ delete | "
                    f"session_id={session_id} | "
                    f"status={session.status.value} | "
                    f"历史消息数={history_count} | "
                    f"last_active={session.last_active}"
                )
                del self._sessions[session_id]
                self._status_events.pop(session_id, None)
                logger.info(
                    f"[SessionManager] ✅ delete 成功 | "
                    f"session_id={session_id} | "
                    f"当前内存会话总数={len(self._sessions)}"
                )
                return True
            logger.info(
                f"[SessionManager] 🗑️ delete | "
                f"session_id={session_id} | "
                f"会话不存在于内存中"
            )
            return False
    
    # ===== 状态查询 =====
    
    async def get_status(self, session_id: str) -> SessionStatus:
        """获取会话状态
        
        Args:
            session_id: 会话 ID
        
        Returns:
            SessionStatus
        """
        session = await self.get(session_id)
        if not session:
            return SessionStatus.NOT_EXISTS
        return session.status
    
    async def is_idle(self, session_id: str) -> bool:
        """检查会话是否空闲
        
        Args:
            session_id: 会话 ID
        
        Returns:
            是否空闲
        """
        status = await self.get_status(session_id)
        return status == SessionStatus.IDLE
    
    async def is_running(self, session_id: str) -> bool:
        """检查会话是否运行中
        
        Args:
            session_id: 会话 ID
        
        Returns:
            是否运行中
        """
        status = await self.get_status(session_id)
        return status == SessionStatus.RUNNING
    
    # ===== 状态更新 =====
    
    async def set_status(
        self,
        session_id: str,
        status: SessionStatus,
        task_id: Optional[str] = None,
    ) -> bool:
        """设置会话状态
        
        Args:
            session_id: 会话 ID
            status: 新状态
            task_id: 当前任务 ID（可选）
        
        Returns:
            是否设置成功
        """
        async with self._lock:
            session = self._sessions.get(session_id)
            if not session:
                return False
            
            old_status = session.status
            session.status = status
            session.touch()
            
            if task_id is not None:
                session.current_task_id = task_id
            
            # 触发状态变化事件
            event = self._status_events.get(session_id)
            if event:
                event.set()
                # 重新创建事件，供下一次等待使用
                self._status_events[session_id] = asyncio.Event()
            
            logger.debug(
                f"[SessionManager] 会话状态变更: {session_id} "
                f"{old_status.value} → {status.value}"
            )
            return True
    
    async def set_running(self, session_id: str, task_id: str) -> bool:
        """设置会话为运行中"""
        return await self.set_status(session_id, SessionStatus.RUNNING, task_id)
    
    async def set_idle(self, session_id: str) -> bool:
        """设置会话为空闲"""
        return await self.set_status(session_id, SessionStatus.IDLE, None)
    
    async def set_waiting_approval(self, session_id: str) -> bool:
        """设置会话为等待审批"""
        return await self.set_status(session_id, SessionStatus.WAITING_APPROVAL)
    
    # ===== 等待操作 =====
    
    async def wait_for_idle(
        self,
        session_id: str,
        timeout: Optional[float] = None,
    ) -> bool:
        """等待会话变为空闲
        
        Args:
            session_id: 会话 ID
            timeout: 超时时间（秒）
        
        Returns:
            是否成功变为空闲（False 表示超时或会话不存在）
        """
        timeout = timeout or self._idle_timeout
        
        # 检查是否已经空闲
        session = await self.get(session_id)
        if not session:
            return False
        if session.status == SessionStatus.IDLE:
            return True
        
        # 等待状态变化
        event = self._status_events.get(session_id)
        if not event:
            return False
        
        try:
            await asyncio.wait_for(event.wait(), timeout=timeout)
            
            # 检查新状态
            session = await self.get(session_id)
            return session and session.status == SessionStatus.IDLE
            
        except asyncio.TimeoutError:
            return False
    
    async def wait_for_status(
        self,
        session_id: str,
        target_status: SessionStatus,
        timeout: float = 60.0,
    ) -> bool:
        """等待会话达到指定状态
        
        Args:
            session_id: 会话 ID
            target_status: 目标状态
            timeout: 超时时间
        
        Returns:
            是否成功达到目标状态
        """
        # 检查当前状态
        current = await self.get_status(session_id)
        if current == target_status:
            return True
        if current == SessionStatus.NOT_EXISTS:
            return False
        
        # 等待状态变化
        event = self._status_events.get(session_id)
        if not event:
            return False
        
        try:
            await asyncio.wait_for(event.wait(), timeout=timeout)
            
            # 检查新状态
            new_status = await self.get_status(session_id)
            return new_status == target_status
            
        except asyncio.TimeoutError:
            return False
    
    # ===== 消息历史 =====
    
    async def add_message(
        self,
        session_id: str,
        role: str,
        content: str,
    ) -> bool:
        """添加消息到会话历史
        
        Args:
            session_id: 会话 ID
            role: 角色 ("user" / "assistant")
            content: 消息内容
        
        Returns:
            是否添加成功
        """
        async with self._lock:
            session = self._sessions.get(session_id)
            if not session:
                logger.warning(
                    f"[SessionManager] ⚠️ add_message 失败 | "
                    f"session_id={session_id} | role={role} | "
                    f"会话不存在于内存中"
                )
                return False
            
            content_preview = (content[:80] + "...") if len(content) > 80 else content
            logger.info(
                f"[SessionManager] 💬 add_message | "
                f"session_id={session_id} | "
                f"role={role} | "
                f"content_len={len(content)} | "
                f"content={content_preview} | "
                f"当前历史消息数={len(session.message_history)}"
            )
            session.add_message(role, content)
            logger.info(
                f"[SessionManager] ✅ add_message 成功 | "
                f"session_id={session_id} | "
                f"添加后历史消息数={len(session.message_history)}"
            )
            return True
    
    async def get_history(
        self,
        session_id: str,
        max_messages: int = 50,
    ) -> List[Dict[str, Any]]:
        """获取会话消息历史
        
        Args:
            session_id: 会话 ID
            max_messages: 最大消息数
        
        Returns:
            消息历史列表
        """
        session = await self.get(session_id)
        if not session:
            return []
        
        # 返回最近的消息
        return session.message_history[-max_messages:]
    
    async def clear_history(self, session_id: str) -> bool:
        """清空会话消息历史
        
        Args:
            session_id: 会话 ID
        
        Returns:
            是否清空成功
        """
        async with self._lock:
            session = self._sessions.get(session_id)
            if not session:
                return False
            
            session.clear_history()
            return True
    
    # ===== 统计与清理 =====
    
    async def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        async with self._lock:
            status_counts = {}
            for session in self._sessions.values():
                status = session.status.value
                status_counts[status] = status_counts.get(status, 0) + 1
            
            return {
                "total_sessions": len(self._sessions),
                "status_counts": status_counts,
                "idle_timeout": self._idle_timeout,
                "max_sessions": self._max_sessions,
            }
    
    async def _cleanup_idle_sessions(self) -> int:
        """清理空闲超时的会话（内部方法，需在锁内调用）"""
        now = time.time()
        to_remove = []
        
        for session_id, session in self._sessions.items():
            if session.status == SessionStatus.IDLE:
                idle_time = now - session.last_active
                if idle_time > self._idle_timeout:
                    to_remove.append(session_id)
        
        for session_id in to_remove:
            del self._sessions[session_id]
            self._status_events.pop(session_id, None)
        
        if to_remove:
            logger.info(f"[SessionManager] 清理空闲会话: {len(to_remove)} 个")
        
        return len(to_remove)
    
    async def _evict_oldest_idle_session(self) -> bool:
        """移除最老的空闲会话（内部方法，需在锁内调用）"""
        oldest_id = None
        oldest_time = float('inf')
        
        for session_id, session in self._sessions.items():
            if session.status == SessionStatus.IDLE:
                if session.last_active < oldest_time:
                    oldest_time = session.last_active
                    oldest_id = session_id
        
        if oldest_id:
            del self._sessions[oldest_id]
            self._status_events.pop(oldest_id, None)
            logger.warning(f"[SessionManager] 移除最老空闲会话: {oldest_id}")
            return True
        
        return False
    
    async def _cleanup_loop(self) -> None:
        """定期清理循环"""
        while self._running:
            try:
                await asyncio.sleep(60.0)  # 每分钟检查一次
                async with self._lock:
                    await self._cleanup_idle_sessions()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"[SessionManager] 清理循环异常: {e}")


# ===== 全局实例 =====
_manager: Optional[SessionManager] = None


def get_session_manager() -> SessionManager:
    """获取会话管理器实例"""
    global _manager
    if _manager is None:
        _manager = SessionManager()
    return _manager


async def start_session_manager() -> SessionManager:
    """启动会话管理器"""
    manager = get_session_manager()
    await manager.start()
    return manager


async def stop_session_manager() -> None:
    """停止会话管理器"""
    global _manager
    if _manager:
        await _manager.stop()
        _manager = None