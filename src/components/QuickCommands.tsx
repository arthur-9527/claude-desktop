import React from 'react';
import { useApp } from '../App';

export function QuickCommands() {
  const { handleQuickCommand } = useApp();
  const cmds = ['翻译', '润色', '总结', '解释代码'];

  return (
    <div className="quick-commands">
      {cmds.map(cmd => (
        <button key={cmd} className="quick-cmd-btn" onClick={() => handleQuickCommand(cmd)}>
          {cmd}
        </button>
      ))}
    </div>
  );
}
