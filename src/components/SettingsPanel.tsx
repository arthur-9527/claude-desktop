import React from 'react';
import { IconSettings, IconX } from '@tabler/icons-react';
import { useApp } from '../App';

export function SettingsPanel() {
  const { setShowSettings } = useApp();

  return (
    <div className="settings-panel open">
      <div className="settings-header">
        <h2>
          <IconSettings size={16} stroke={1.5} />
          <span> 设置</span>
        </h2>
        <button className="header-btn" onClick={() => setShowSettings(false)}>
          <IconX size={14} stroke={1.5} />
        </button>
      </div>
      <div className="settings-content">
        <div className="settings-empty">
          <div className="settings-empty-icon">
            <IconSettings size={48} stroke={1.5} />
          </div>
          <div>暂无设置项</div>
        </div>
      </div>
    </div>
  );
}
