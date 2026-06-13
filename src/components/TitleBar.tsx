import React from 'react';
import { IconSparkles, IconClock, IconSettings, IconMinus } from '@tabler/icons-react';
import { useApp } from '../context/AppContext';

export function TitleBar() {
  const {
    wsStatus, newSession, showSettings, setShowSettings,
    showHistory, setShowHistory,
  } = useApp();

  const wsLabel: Record<string, string> = {
    connecting: 'WebSocket 连接中...',
    connected: 'WebSocket 已连接',
    error: 'WebSocket 断开',
  };

  return (
    <div className="header">
      <div className="header-title">
        <span className="logo">
          <svg width="26" height="26" viewBox="0 0 26 26" fill="none" xmlns="http://www.w3.org/2000/svg">
            <rect width="26" height="26" rx="8" fill="#26215C"/>
            <svg x="6.5" y="6.5" width="13" height="13" viewBox="0 0 256 256" fill="none">
              <polygon points="148,32 88,140 124,140 108,224 176,108 136,108" fill="#A89EE8"/>
            </svg>
          </svg>
        </span>
        <span>AI 助手</span>
        <span className={`ws-indicator ${wsStatus}`} title={wsLabel[wsStatus] || ''} />
      </div>
      <div className="header-actions">
        <button className="header-btn" title="新建会话" onClick={newSession}>
          <IconSparkles size={14} stroke={1.5} />
        </button>
        <button className={`header-btn ${showHistory ? 'active' : ''}`} title="历史记录" onClick={() => setShowHistory(!showHistory)}>
          <IconClock size={14} stroke={1.5} />
        </button>
        <button className={`header-btn ${showSettings ? 'active' : ''}`} title="设置" onClick={() => setShowSettings(!showSettings)}>
          <IconSettings size={14} stroke={1.5} />
        </button>
        <button className="header-btn" title="最小化到托盘 (Alt+L)" onClick={() => window.electronAPI?.toggleWindow()}>
          <IconMinus size={14} stroke={1.5} />
        </button>
      </div>
    </div>
  );
}