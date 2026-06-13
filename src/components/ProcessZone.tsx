import React from 'react';
import { useApp } from '../context/AppContext';
import { wsClient } from '../ws-client';

export function ProcessZone() {
  const { statusHistory, approvalData, clearApproval } = useApp();

  const hasContent = statusHistory.length > 0 || approvalData;

  if (!hasContent) return null;

  return (
    <div className="process-zone">
      {statusHistory.length > 0 && (
        <div className="status-list">
          {statusHistory.map((text, idx) => {
            const isMain = idx === statusHistory.length - 1;
            return (
              <div
                key={`${idx}-${text.slice(0, 8)}`}
                className={`status-line${isMain ? ' main' : ''}`}
              >
                <span className="status-text">{text}</span>
                {isMain && <span className="status-spinner" />}
              </div>
            );
          })}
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
