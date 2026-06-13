import { useEffect, useRef } from 'react';
import { wsClient } from '../ws-client';
import { parseImagesFromRaw } from '../utils/image';
import type { Message, ApprovalData } from '../types';

/**
 * WebSocket 消息处理器 Hook
 *
 * 集中管理所有 WS 消息的注册与清理，减少 App.tsx 的代码体积。
 */
export function useWebSocketHandlers(
  setWsStatus: (s: 'connecting' | 'connected' | 'error') => void,
  setMessages: React.Dispatch<React.SetStateAction<Message[]>>,
  setStatusHistory: React.Dispatch<React.SetStateAction<string[]>>,
  setApprovalData: React.Dispatch<React.SetStateAction<ApprovalData | null>>,
  setCurrentSessionId: React.Dispatch<React.SetStateAction<string | null>>,
  setIsExecuting: React.Dispatch<React.SetStateAction<boolean>>,
  setCapabilitiesReady: React.Dispatch<React.SetStateAction<boolean>>,
  setAvailableModels: React.Dispatch<React.SetStateAction<string[]>>,
  setCurrentModel: React.Dispatch<React.SetStateAction<string>>,
) {
  const msgIdCounter = useRef(0);

  useEffect(() => {
    const nextId = () => `msg_${++msgIdCounter.current}`;

    const handlers: Array<[string, (data: Record<string, unknown>) => void]> = [
      ['log:entry', (data) => {
        const msg = (data.message as string) || '';
        if (!msg) return;
        if (msg.includes('历史消息加载完成') || msg.includes('📋')) return;
        setStatusHistory(prev => {
          const next = [...prev, msg];
          if (next.length > 5) next.splice(0, next.length - 5);
          return next;
        });
      }],
      ['approval:request', (data) => {
        const metadata = (data.metadata as Record<string, unknown>) || {};
        setApprovalData({
          id: data.id as string,
          title: (data.title as string) || '工具调用确认',
          content: (data.content as string) || '',
          toolName: (metadata.tool_name as string) || '',
        });
        setStatusHistory([]);
      }],
      ['approval:cancel', () => {
        setApprovalData(null);
        setStatusHistory(['▶️ 继续执行...']);
      }],
      ['task:result', (data) => {
        if (data.session_id) setCurrentSessionId(data.session_id as string);
        setStatusHistory([]);
        setApprovalData(null);
        setIsExecuting(false);
        if (data.cancelled) return;
        if (data.success) {
          const content = (data.content as string) || '';
          const panelHtml = data.panel_html as Record<string, unknown> | undefined;
          const duration = data.duration_ms as number || 0;
          setMessages(prev => [...prev, {
            id: nextId(), role: 'assistant', text: content, panelHtml, durationMs: duration,
          }]);
          const openHtmlPopup = window.electronAPI?.openHtmlPopup;
          if (panelHtml?.html && openHtmlPopup) {
            openHtmlPopup(panelHtml.html as string);
          }
        } else {
          const error = (data.error as string) || '未知错误';
          setMessages(prev => [...prev, { id: nextId(), role: 'assistant', text: `执行失败: ${error}` }]);
        }
      }],
      ['html:show', (data) => {
        const html = (data.html as string) || '';
        if (html) window.electronAPI?.openHtmlPopup?.(html);
      }],
      ['image:upload', (data) => {
        if (data.image_id && data.success) console.log('[App] ✅ 图片上传确认:', data.image_id);
      }],
      ['image:show', (data) => {
        const img = {
          imageId: data.image_id as string,
          thumbnail: data.thumbnail as string,
          width: data.width as number,
          height: data.height as number,
          format: (data.format as string) || 'webp',
          source: (data.source as string) || 'system',
        };
        if (img.source === 'user') {
          setMessages(prev => [...prev, { id: nextId(), role: 'user', text: '', images: [img] }]);
        } else {
          setMessages(prev => [...prev, { id: nextId(), role: 'assistant', text: '', images: [img] }]);
        }
      }],
      ['session:messages', (data) => {
        const session_id = data.session_id as string;
        if (session_id) setCurrentSessionId(session_id);
        const msgs = (data.messages as Array<Record<string, unknown>>) || [];
        if (msgs.length === 0) return;
        const newMsgs: Message[] = [];
        msgs.forEach((m) => {
          const msgType = (m.type as string) || 'user';
          const content = (m.content as string) || '';
          const role = (m.role as string) || 'user';
          const rawMessage = m.raw_message as string | undefined;
          if (!content && msgType !== 'thinking') return;
          if (role === 'user' || msgType === 'user') {
            newMsgs.push({ id: nextId(), role: 'user', text: content, images: parseImagesFromRaw(rawMessage) });
          } else if (msgType !== 'tool_use') {
            let panelHtml: Record<string, unknown> | undefined;
            if (rawMessage) {
              try { const p = JSON.parse(rawMessage); if (p.panel_html) panelHtml = p.panel_html; } catch {}
            }
            newMsgs.push({ id: nextId(), role: 'assistant', text: content, panelHtml });
          }
        });
        setMessages(newMsgs);
        setStatusHistory([]);
      }],
      ['capabilities:ready', () => {
        setCapabilitiesReady(true);
        wsClient.send('session:new', {});
      }],
      ['session:created', (data) => {
        const sid = data.session_id as string;
        if (sid) {
          setCurrentSessionId(sid);
          setMessages([]);
          setStatusHistory([]);
          setApprovalData(null);
          setIsExecuting(false);
        }
      }],
      ['session:delete', () => {
        wsClient.send('session:list', { limit: 50 });
      }],
      ['system:error', (data) => {
        setStatusHistory([]);
        setApprovalData(null);
        setIsExecuting(false);
        const error = (data.error as string) || '系统错误';
        setMessages(prev => [...prev, { id: nextId(), role: 'assistant', text: `系统错误: ${error}` }]);
      }],
      ['model:list', (data) => {
        const models = (data.models as string[]) || [];
        const configuredModel = (data.current as string) || '';
        setAvailableModels(models);
        if (models.length === 0) return;
        const savedModel = localStorage.getItem('selected-model');
        let model = savedModel || configuredModel || models[0];
        if (!models.includes(model)) { model = models[0]; localStorage.removeItem('selected-model'); }
        setCurrentModel(model);
      }],
    ];

    handlers.forEach(([type, handler]) => wsClient.on(type, handler));

    return () => {
      handlers.forEach(([type, handler]) => wsClient.off(type, handler));
    };
  }, []);
}