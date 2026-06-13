import React, { ReactNode } from 'react';
import { IconX } from '@tabler/icons-react';

interface Props {
  icon: ReactNode;
  title: string;
  onClose: () => void;
}

export function PanelHeader({ icon, title, onClose }: Props) {
  return (
    <div className="settings-header">
      <h2>{icon}<span> {title}</span></h2>
      <button className="header-btn" onClick={onClose}>
        <IconX size={14} stroke={1.5} />
      </button>
    </div>
  );
}
