import React from 'react';
import { useApp } from '../App';
import { wsClient } from '../ws-client';

export function ProcessZone() {
  const { processText, approvalData, clearApproval } = useApp();

  if (!processText && !approvalData) return null;

  return (
    <div className="process-zone">
      {processText && (
        <div className="status-line">
          <span className="status-text">{processText}</span>
          <span className="status-spinner" />
        </div>
      )}

      {approvalData && (
        <div className="approval-bar">
          <div className="approval-header">{approvalData.title}</div>
          <div className="approval-tool">工具: <strong>{approvalData.toolName}</strong></div>
          <div className="approval-detail">{approvalData.content}</div>
          <div className="approval-actions">
            <button
              className="approval-btn approve"
              onClick={() => {
                wsClient.send('approval:response', { id: approvalData.id, approved: true });
                clearApproval();
              }}
            >
              批准
            </button>
            <button
              className="approval-btn reject"
              onClick={() => {
                wsClient.send('approval:response', { id: approvalData.id, approved: false });
                clearApproval();
              }}
            >
              拒绝
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
