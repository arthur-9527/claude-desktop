import React, { useEffect, useRef } from 'react';
import { IconSparkles, IconMessageDots } from '@tabler/icons-react';
import { marked } from 'marked';
import { useApp } from '../App';
import type { Message } from '../App';

export function MessagesArea() {
  const { messages } = useApp();
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (containerRef.current) {
      containerRef.current.scrollTop = containerRef.current.scrollHeight;
    }
  }, [messages]);

  const showWelcome = messages.length === 0;

  return (
    <div className="messages-container" ref={containerRef}>
      {showWelcome ? (
        <div className="welcome">
          <div className="welcome-icon">
            <IconMessageDots size={32} stroke={1.5} color="#2A2A38" />
          </div>
          <div className="welcome-title">你好！我是 AI 助手</div>
          <div className="welcome-desc">
            我可以帮助你回答问题、编写代码、分析文件等。
            <br />
            请在下方输入你的问题开始对话。
          </div>
        </div>
      ) : (
        messages.map((msg) => (
          <MessageBubble key={msg.id} msg={msg} />
        ))
      )}
    </div>
  );
}

function MessageBubble({ msg }: { msg: Message }) {
  return (
    <div className={`message ${msg.role}`}>
      <div className="message-avatar">
        {msg.role === 'assistant' ? (
          <svg width="18" height="18" viewBox="0 0 256 256" fill="none" xmlns="http://www.w3.org/2000/svg">
            <polygon points="148,32 88,140 124,140 108,224 176,108 136,108" fill="#A89EE8"/>
          </svg>
        ) : (
          <IconSparkles size={12} stroke={1.5} color="#A89EE8" />
        )}
      </div>
      <div className="message-content">
        {msg.images && msg.images.length > 0 && (
          <div className="message-images">
            {msg.images.map((img, i) => (
              <div key={i} className="message-image-wrapper">
                <img
                  className="message-image"
                  src={`data:image/${img.format};base64,${img.thumbnail}`}
                  style={{ width: img.width > 240 ? 240 : img.width, height: 'auto' }}
                  loading="lazy"
                  data-image-id={img.imageId}
                  onClick={() => requestImageView(img.imageId)}
                />
              </div>
            ))}
          </div>
        )}
        {msg.files && msg.files.length > 0 &&
          msg.files.map((name, i) => (
            <div key={i} className="file-attachment">
              <span className="file-icon">{'📎'}</span>
              <span>{name}</span>
            </div>
          ))}
        {msg.text && (
          <div className="md-content" dangerouslySetInnerHTML={{ __html: marked.parse(msg.text) as string }} />
        )}
        {msg.panelHtml && msg.panelHtml.html && (
          <button className="view-html-btn" onClick={() => {
            (window as any).electronAPI?.openHtmlPopup((msg.panelHtml as any).html);
          }}>
            查看页面
          </button>
        )}
        {msg.durationMs !== undefined && msg.durationMs > 0 && (
          <div className="bubble-meta">{(msg.durationMs / 1000).toFixed(1)}s</div>
        )}
      </div>
    </div>
  );
}

function requestImageView(imageId: string): void {
  const imgEl = document.querySelector(`img[data-image-id="${imageId}"]`) as HTMLImageElement;
  if (imgEl) {
    if (imgEl.dataset.base64) {
      const fmt = imgEl.src.match(/data:image\/(\w+);/)?.[1] || 'jpeg';
      const w = parseInt(imgEl.dataset.width || '0');
      const h = parseInt(imgEl.dataset.height || '0');
      (window as any).electronAPI?.openImagePopup?.({ base64: imgEl.dataset.base64, format: fmt, width: w, height: h });
      return;
    }
    if (imgEl.src) {
      const parts = imgEl.src.split(';base64,');
      if (parts.length === 2) {
        const fmtMatch = imgEl.src.match(/data:image\/(\w+);/);
        const fmt = fmtMatch ? fmtMatch[1] : 'webp';
        const w = parseInt(imgEl.dataset.width || '0');
        const h = parseInt(imgEl.dataset.height || '0');
        (window as any).electronAPI?.openImagePopup?.({ base64: parts[1], format: fmt, width: w, height: h });
      }
    }
  }
}
