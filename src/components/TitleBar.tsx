import React from 'react';
import { IconSparkles, IconSettings, IconMinus, IconX } from '@tabler/icons-react';
import { useApp } from '../App';

export function TitleBar() {
  const {
    wsStatus, newSession, showSettings, setShowSettings,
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
          <IconSparkles size={16} stroke={1.5} color="#A89EE8" />
        </span>
        <span>AI 助手</span>
        <span className={`ws-indicator ${wsStatus}`} title={wsLabel[wsStatus] || ''} />
      </div>
      <div className="header-actions">
        <button className="header-btn" title="新建会话" onClick={newSession}>
          <IconSparkles size={14} stroke={1.5} />
        </button>
        <button className={`header-btn ${showSettings ? 'active' : ''}`} title="设置" onClick={() => setShowSettings(!showSettings)}>
          <IconSettings size={14} stroke={1.5} />
        </button>
        <button className="header-btn" title="最小化到托盘 (Alt+L)" onClick={() => (window as any).electronAPI?.toggleWindow()}>
          <IconMinus size={14} stroke={1.5} />
        </button>
        <button className="header-btn header-close-btn" title="关闭窗口" onClick={() => window.close()}>
          <IconX size={14} stroke={1.5} />
        </button>
      </div>
    </div>
  );
}