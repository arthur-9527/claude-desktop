import React, { useEffect, useState } from 'react';
import { IconClock, IconX } from '@tabler/icons-react';
import { useApp } from '../context/AppContext';
import { wsClient } from '../ws-client';

interface SessionInfo {
  session_id: string;
  summary?: string;
  first_prompt?: string;
  last_modified: number;
}

export function HistoryPanel() {
  const { setShowHistory, currentSessionId } = useApp();
  const [sessions, setSessions] = useState<SessionInfo[]>([]);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [selectAll, setSelectAll] = useState(false);

  useEffect(() => {
    wsClient.send('session:list', { limit: 50 });
    const handler = (data: Record<string, unknown>) => {
      const list = (data.sessions as SessionInfo[]) || [];
      // 过滤：不展示当前会话、"/clear" 空会话
      const filtered = list.filter(s =>
        s.session_id !== currentSessionId && s.summary !== '/clear'
      );
      setSessions(filtered);
      setSelected(new Set());
      setSelectAll(false);
    };
    wsClient.on('session:list', handler);
    return () => { wsClient.off('session:list', handler); };
  }, []);

  const toggleSelectAll = () => {
    if (selectAll) {
      setSelected(new Set());
    } else {
      setSelected(new Set(sessions.map(s => s.session_id)));
    }
    setSelectAll(!selectAll);
  };

  const toggleSession = (id: string) => {
    const next = new Set(selected);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    setSelected(next);
    setSelectAll(next.size === sessions.length);
  };

  const deleteSelected = () => {
    selected.forEach(id => wsClient.send('session:delete', { session_id: id }));
    setTimeout(() => wsClient.send('session:list', { limit: 50 }), 300);
  };

  const loadSession = (id: string, firstPrompt?: string) => {
    setShowHistory(false);
    wsClient.send('session:messages', { session_id: id });
  };

  return (
    <div className="history-panel open">
      <div className="settings-header">
        <h2>
          <IconClock size={16} stroke={1.5} />
          <span> 历史会话</span>
        </h2>
        <button className="header-btn" onClick={() => setShowHistory(false)}>
          <IconX size={14} stroke={1.5} />
        </button>
      </div>
      <div className="history-list">
        {sessions.length === 0 ? (
          <div className="history-empty">暂无历史会话</div>
        ) : (
          sessions.map(s => {
            const title = s.summary || s.first_prompt || '无标题';
            const timeStr = s.last_modified ? new Date(s.last_modified).toLocaleString('zh-CN') : '';
            return (
              <div key={s.session_id} className={`history-item ${s.session_id === currentSessionId ? 'active' : ''}`}>
                <input
                  type="checkbox"
                  className="history-item-checkbox"
                  checked={selected.has(s.session_id)}
                  onChange={() => toggleSession(s.session_id)}
                  onClick={e => e.stopPropagation()}
                />
                <div className="history-item-body" onClick={() => loadSession(s.session_id, s.first_prompt)}>
                  <div className="history-item-title">{title.slice(0, 60)}</div>
                  <div className="history-item-meta">
                    <span>{timeStr}</span>
                  </div>
                </div>
              </div>
            );
          })
        )}
      </div>
      <div className="history-toolbar">
        <label className="history-toolbar-label">
          <input type="checkbox" checked={selectAll} onChange={toggleSelectAll} />
          全选
        </label>
        <span className="history-toolbar-spacer" />
        <button className="history-toolbar-btn" onClick={() => setShowHistory(false)}>取消</button>
        <button className="history-toolbar-btn danger" disabled={selected.size === 0} onClick={deleteSelected}>
          删除选中 ({selected.size})
        </button>
      </div>
    </div>
  );
}
