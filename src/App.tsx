import React, { useState, useEffect, useCallback, useRef, createContext, useContext } from 'react';
import { wsClient } from './ws-client';
import { marked } from 'marked';
import { TitleBar } from './components/TitleBar';
import { MessagesArea } from './components/MessagesArea';
import { InputBar } from './components/InputBar';
import { ProcessZone } from './components/ProcessZone';
import { SettingsPanel } from './components/SettingsPanel';
import { HistoryPanel } from './components/HistoryPanel';

// ===== Types =====
export interface ImageAttachment {
  imageId: string;
  thumbnail: string;
  base64: string;
  width: number;
  height: number;
  format: string;
}

export interface Message {
  id: string;
  role: 'user' | 'assistant';
  text: string;
  files?: string[];
  images?: Array<{
    imageId: string;
    thumbnail: string;
    width: number;
    height: number;
    format: string;
    source?: string;
  }>;
  panelHtml?: Record<string, unknown>;
  durationMs?: number;
}

export interface ApprovalData {
  id: string;
  title: string;
  content: string;
  toolName: string;
}

type WsStatus = 'connecting' | 'connected' | 'error';

// ===== Context =====
interface AppContextType {
  wsStatus: WsStatus;
  messages: Message[];
  statusHistory: string[];
  approvalData: ApprovalData | null;
  clearApproval: () => void;
  currentSessionId: string | null;
  currentModel: string;
  availableModels: string[];
  modelDropdownOpen: boolean;
  toggleModelDropdown: () => void;
  closeModelDropdown: () => void;
  selectModel: (model: string) => void;
  sendMessage: (text: string, images: ImageAttachment[], files: File[]) => void;
  handleQuickCommand: (cmd: string) => void;
  newSession: () => void;
  capabilitiesReady: boolean;
  isExecuting: boolean;
  interruptTask: () => void;
  showSettings: boolean;
  setShowSettings: (v: boolean) => void;
  showHistory: boolean;
  setShowHistory: (v: boolean) => void;
  scrollToBottomRef: React.RefObject<HTMLDivElement | null>;
}

const AppContext = createContext<AppContextType>(null!);
export const useApp = () => useContext(AppContext);

// ===== Image processing =====

export function generateImageId(): string {
  const arr = new Uint8Array(12);
  crypto.getRandomValues(arr);
  return 'img_' + Array.from(arr).map(b => b.toString(16).padStart(2, '0')).join('');
}

export function compressImage(file: File, maxWidth = 1280, maxHeight = 720, quality = 0.8): Promise<{
  base64: string; width: number; height: number; format: string;
}> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    const url = URL.createObjectURL(file);
    img.onload = () => {
      URL.revokeObjectURL(url);
      let { width, height } = img;
      if (width > maxWidth || height > maxHeight) {
        const ratio = Math.min(maxWidth / width, maxHeight / height);
        width = Math.round(width * ratio);
        height = Math.round(height * ratio);
      }
      const canvas = document.createElement('canvas');
      canvas.width = width;
      canvas.height = height;
      const ctx = canvas.getContext('2d')!;
      ctx.drawImage(img, 0, 0, width, height);
      const base64 = canvas.toDataURL('image/jpeg', quality);
      resolve({ base64: base64.split(',')[1], width, height, format: 'jpeg' });
    };
    img.onerror = () => { URL.revokeObjectURL(url); reject(new Error('图片加载失败')); };
    img.src = url;
  });
}

export function generateThumbnail(base64Data: string, maxSize = 240, quality = 0.7): Promise<string> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => {
      let { width, height } = img;
      if (width > maxSize) {
        const ratio = maxSize / width;
        width = maxSize;
        height = Math.round(height * ratio);
      }
      const canvas = document.createElement('canvas');
      canvas.width = width;
      canvas.height = height;
      const ctx = canvas.getContext('2d')!;
      ctx.drawImage(img, 0, 0, width, height);
      resolve(canvas.toDataURL('image/jpeg', quality).split(',')[1]);
    };
    img.onerror = () => reject(new Error('缩略图生成失败'));
    img.src = `data:image/jpeg;base64,${base64Data}`;
  });
}

// Marked setup
marked.setOptions({ breaks: true, gfm: true });

// ===== 日志消息渲染：前端只负责展示后端发来的 message =====

interface LogEntryData {
  message?: string;
  status?: string;
  tool_name?: string;
  [key: string]: unknown;
}

// ===== App Component =====
export function App() {
  const [wsStatus, setWsStatus] = useState<WsStatus>('error');
  const [messages, setMessages] = useState<Message[]>([]);
  const [statusHistory, setStatusHistory] = useState<string[]>([]);
  const [approvalData, setApprovalData] = useState<ApprovalData | null>(null);
  const [currentSessionId, setCurrentSessionId] = useState<string | null>(null);
  const [currentModel, setCurrentModel] = useState('');
  const [availableModels, setAvailableModels] = useState<string[]>([]);
  const [modelDropdownOpen, setModelDropdownOpen] = useState(false);
  const [showSettings, setShowSettings] = useState(false);
  const [showHistory, setShowHistory] = useState(false);
  const [isExecuting, setIsExecuting] = useState(false);
  const [capabilitiesReady, setCapabilitiesReady] = useState(false);
  const scrollToBottomRef = useRef<HTMLDivElement | null>(null);

  const msgIdCounter = useRef(0);
  const nextId = () => `msg_${++msgIdCounter.current}`;

  // WS status binding
  useEffect(() => {
    wsClient.onStatusChange((status) => {
      setWsStatus(status);
      if (status === 'connected') {
        wsClient.send('model:list', {});
      }
    });
    wsClient.connect();
  }, []);

  // 拦截所有 .md-content a 点击，用系统浏览器打开
  useEffect(() => {
    const handler = (e: MouseEvent) => {
      const target = e.target as HTMLElement;
      const anchor = target.closest('.md-content a') as HTMLAnchorElement | null;
      if (anchor && anchor.href) {
        e.preventDefault();
        const url = anchor.href;
        if (window.electronAPI?.openExternal) {
          window.electronAPI.openExternal(url);
        } else {
          window.open(url, '_blank');
        }
      }
    };
    document.addEventListener('click', handler, true);
    return () => document.removeEventListener('click', handler, true);
  }, []);

  // 历史状态栏自动消失：除最后一条（主状态栏）外，5 秒后清除
  useEffect(() => {
    if (statusHistory.length <= 1) return;
    const timer = setTimeout(() => {
      setStatusHistory(prev => prev.length <= 1 ? prev : [prev[prev.length - 1]]);
    }, 5000);
    return () => clearTimeout(timer);
  }, [statusHistory]);

  // Register WS message handlers (with cleanup for StrictMode double-mount)
  useEffect(() => {
    const handlers: Array<[string, (data: Record<string, unknown>) => void]> = [
      ['log:entry', (data) => {
        const msg = (data.message as string) || '';
        if (!msg) return;
        // 跳过非任务状态消息
        if (msg.includes('历史消息加载完成') || msg.includes('📋')) return;
        setStatusHistory(prev => {
          const next = [...prev, msg];
          // 最多保留 5 条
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
        // 如果是取消结果，不添加消息
        if (data.cancelled) {
          return;
        }
        if (data.success) {
          const content = (data.content as string) || '';
          const panelHtml = data.panel_html as Record<string, unknown> | undefined;
          const duration = data.duration_ms as number || 0;
          setMessages(prev => [...prev, {
            id: nextId(), role: 'assistant' as const, text: content, panelHtml, durationMs: duration,
          }]);
          if (panelHtml?.html) {
            window.electronAPI?.openHtmlPopup(panelHtml.html as string);
          }
        } else {
          const error = (data.error as string) || '未知错误';
          setMessages(prev => [...prev, { id: nextId(), role: 'assistant' as const, text: `执行失败: ${error}` }]);
        }
      }],
      ['html:show', (data) => {
        const html = (data.html as string) || '';
        if (html) window.electronAPI?.openHtmlPopup(html);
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
          setMessages(prev => [...prev, { id: nextId(), role: 'user' as const, text: '', images: [img] }]);
        } else {
          setMessages(prev => [...prev, { id: nextId(), role: 'assistant' as const, text: '', images: [img] }]);
        }
      }],
      ['session:messages', (data) => {
        const session_id = data.session_id as string;
        if (session_id) setCurrentSessionId(session_id);
        const msgs = (data.messages as Array<Record<string, unknown>>) || [];
        if (msgs.length === 0) { setProcessText('该会话无消息记录'); return; }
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
        // 模型能力检测完成后，自动创建新对话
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
      ['session:delete', (data) => {
        // 如果删除的是当前会话，自动创建新对话
        const deletedSid = data.session_id as string;
        if (deletedSid && deletedSid === currentSessionId) {
          wsClient.send('session:new', {});
        }
        wsClient.send('session:list', { limit: 50 });
      }],
      ['system:error', (data) => {
        setStatusHistory([]);
        setApprovalData(null);
        setIsExecuting(false);
        const error = (data.error as string) || '系统错误';
        setMessages(prev => [...prev, { id: nextId(), role: 'assistant' as const, text: `系统错误: ${error}` }]);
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

    // Desktop control handlers
    async function handleDesktopRequest(data: Record<string, unknown>, fn: () => Promise<any>) {
      const requestId = data._requestId as string;
      try {
        const result = await fn();
        wsClient.send('desktop:response', { requestId, ...result });
      } catch (e: any) {
        wsClient.send('desktop:response', { requestId, success: false, error: e.message || String(e) });
      }
    }

    const dt = (fn: (...args: any[]) => Promise<any>, ...args: any[]) => fn(...args).catch(() => ({ success: false, error: 'electronAPI 不可用' }));

    wsClient.on('desktop:screenshot', (d) => handleDesktopRequest(d, () => window.electronAPI?.desktopScreenshot?.({ quality: (d.quality as number) ?? 60, maxWidth: (d.maxWidth as number) ?? 1366, maxHeight: (d.maxHeight as number) ?? 768 }) ?? Promise.resolve({ success: false, error: 'electronAPI 不可用' })));
    wsClient.on('desktop:screen:info', (d) => handleDesktopRequest(d, () => window.electronAPI?.desktopScreenInfo?.() ?? Promise.resolve({ success: false, error: 'electronAPI 不可用' })));
    wsClient.on('desktop:mouse:move', (d) => handleDesktopRequest(d, () => window.electronAPI?.desktopMouseMove?.({ x: (d.x as number) ?? 500, y: (d.y as number) ?? 500 }) ?? Promise.resolve({ success: false, error: 'electronAPI 不可用' })));
    wsClient.on('desktop:mouse:drag', (d) => handleDesktopRequest(d, () => window.electronAPI?.desktopMouseDrag?.({ x: (d.x as number) ?? 500, y: (d.y as number) ?? 500 }) ?? Promise.resolve({ success: false, error: 'electronAPI 不可用' })));
    wsClient.on('desktop:mouse:scroll', (d) => handleDesktopRequest(d, () => window.electronAPI?.desktopMouseScroll?.({ direction: (d.direction as string) ?? 'down', amount: (d.amount as number) ?? 1 }) ?? Promise.resolve({ success: false, error: 'electronAPI 不可用' })));
    wsClient.on('desktop:mouse:leftClick', (d) => handleDesktopRequest(d, () => window.electronAPI?.desktopMouseLeftClick?.(d.x !== undefined && d.y !== undefined ? { x: d.x as number, y: d.y as number } : undefined) ?? Promise.resolve({ success: false, error: 'electronAPI 不可用' })));
    wsClient.on('desktop:mouse:rightClick', (d) => handleDesktopRequest(d, () => window.electronAPI?.desktopMouseRightClick?.(d.x !== undefined && d.y !== undefined ? { x: d.x as number, y: d.y as number } : undefined) ?? Promise.resolve({ success: false, error: 'electronAPI 不可用' })));
    wsClient.on('desktop:mouse:doubleClick', (d) => handleDesktopRequest(d, () => window.electronAPI?.desktopMouseDoubleClick?.(d.x !== undefined && d.y !== undefined ? { x: d.x as number, y: d.y as number } : undefined) ?? Promise.resolve({ success: false, error: 'electronAPI 不可用' })));
    wsClient.on('desktop:mouse:pressLeft', (d) => handleDesktopRequest(d, () => window.electronAPI?.desktopMousePressLeft?.() ?? Promise.resolve({ success: false, error: 'electronAPI 不可用' })));
    wsClient.on('desktop:mouse:releaseLeft', (d) => handleDesktopRequest(d, () => window.electronAPI?.desktopMouseReleaseLeft?.() ?? Promise.resolve({ success: false, error: 'electronAPI 不可用' })));
    wsClient.on('desktop:mouse:position', (d) => handleDesktopRequest(d, () => window.electronAPI?.desktopMousePosition?.() ?? Promise.resolve({ success: false, error: 'electronAPI 不可用' })));
    wsClient.on('desktop:keyboard:type', (d) => handleDesktopRequest(d, () => window.electronAPI?.desktopKeyboardType?.({ text: (d.text as string) ?? '' }) ?? Promise.resolve({ success: false, error: 'electronAPI 不可用' })));
    wsClient.on('desktop:keyboard:hotkey', (d) => handleDesktopRequest(d, () => window.electronAPI?.desktopKeyboardHotkey?.({ keys: (d.keys as string[]) ?? [] }) ?? Promise.resolve({ success: false, error: 'electronAPI 不可用' })));
    wsClient.on('desktop:keyboard:press', (d) => handleDesktopRequest(d, () => window.electronAPI?.desktopKeyboardPress?.({ key: (d.key as string) ?? '' }) ?? Promise.resolve({ success: false, error: 'electronAPI 不可用' })));
    wsClient.on('desktop:keyboard:release', (d) => handleDesktopRequest(d, () => window.electronAPI?.desktopKeyboardRelease?.({ key: (d.key as string) ?? '' }) ?? Promise.resolve({ success: false, error: 'electronAPI 不可用' })));

    // Cleanup: remove all handlers to prevent double registration in StrictMode
    return () => {
      handlers.forEach(([type, handler]) => wsClient.off(type, handler));
      const desktopTypes = [
        'desktop:screenshot', 'desktop:screen:info', 'desktop:mouse:move', 'desktop:mouse:drag',
        'desktop:mouse:scroll', 'desktop:mouse:leftClick', 'desktop:mouse:rightClick',
        'desktop:mouse:doubleClick', 'desktop:mouse:pressLeft', 'desktop:mouse:releaseLeft',
        'desktop:mouse:position', 'desktop:keyboard:type', 'desktop:keyboard:hotkey',
        'desktop:keyboard:press', 'desktop:keyboard:release',
      ];
      desktopTypes.forEach(t => wsClient.off(t));
    };
  }, []);

  // Send message
  const sendMessage = useCallback(async (text: string, uploadedImages: ImageAttachment[], uploadedFiles: File[]) => {
    if (!text && uploadedImages.length === 0 && uploadedFiles.length === 0) return;

    setIsExecuting(true);

    const fileNames = uploadedFiles.map(f => f.name);
    const imageInfos = uploadedImages.map(img => ({
      imageId: img.imageId,
      thumbnail: img.thumbnail,
      width: img.width,
      height: img.height,
      format: img.format,
    }));

    setMessages(prev => [...prev, {
      id: nextId(), role: 'user', text, files: fileNames, images: imageInfos,
    }]);

    setStatusHistory(['🚀 正在启动...']);

    const taskData: Record<string, unknown> = {
      prompt: text,
      session_id: currentSessionId,
      continue_session: currentSessionId !== null,
      metadata: { model: currentModel || undefined },
    };

    if (uploadedImages.length > 0) {
      taskData.images = uploadedImages.map(img => ({
        image_id: img.imageId,
        base64_data: img.base64,
        thumbnail: img.thumbnail,
        width: img.width,
        height: img.height,
        format: img.format,
      }));
    }

    const sent = wsClient.send('task:submit', taskData);
    if (!sent) setStatusHistory(['⚠️ 未连接到后端，请检查后端是否运行']);
  }, [currentSessionId, currentModel]);

  const handleQuickCommand = useCallback((cmd: string) => {
    const el = document.getElementById('message-input') as HTMLTextAreaElement | null;
    if (el) {
      el.value = cmd;
      el.focus();
      el.style.height = 'auto';
      el.style.height = Math.min(el.scrollHeight, 120) + 'px';
    }
  }, []);

  const toggleModelDropdown = useCallback(() => setModelDropdownOpen(prev => !prev), []);
  const closeModelDropdown = useCallback(() => setModelDropdownOpen(false), []);
  const selectModel = useCallback((model: string) => {
    setCurrentModel(model);
    localStorage.setItem('selected-model', model);
    setModelDropdownOpen(false);
  }, []);

  const newSession = useCallback(() => {
    setCurrentSessionId(null);
    setMessages([]);
    setStatusHistory([]);
    setApprovalData(null);
    setIsExecuting(false);
    // 向後端發送 session:new 請求
    wsClient.send('session:new', {});
  }, []);

  const clearApproval = useCallback(() => {
    setApprovalData(null);
  }, []);

  const interruptTask = useCallback(() => {
    wsClient.send('task:cancel', { session_id: currentSessionId });
    setStatusHistory(['⏹️ 正在中断...']);
  }, [currentSessionId]);

  const ctx: AppContextType = {
    wsStatus, messages, statusHistory, approvalData, clearApproval,
    currentSessionId, currentModel, availableModels,
    modelDropdownOpen, toggleModelDropdown, closeModelDropdown, selectModel,
    sendMessage, handleQuickCommand, newSession, capabilitiesReady,
    showSettings, setShowSettings, showHistory, setShowHistory,
    scrollToBottomRef, isExecuting, interruptTask,
  };

  return (
    <AppContext.Provider value={ctx}>
      <div className="sidebar">
        <TitleBar />
        <MessagesArea />
        <ProcessZone />
        <InputBar />
        {showSettings && <SettingsPanel />}
        {showHistory && <HistoryPanel />}
      </div>
    </AppContext.Provider>
  );
}

function parseImagesFromRaw(rawMessage?: string): Array<{ imageId: string; thumbnail: string; width: number; height: number; format: string }> | undefined {
  if (!rawMessage) return undefined;
  try {
    const parsed = JSON.parse(rawMessage);
    if (parsed.images && Array.isArray(parsed.images) && parsed.images.length > 0) {
      return parsed.images.map((img: Record<string, unknown>) => ({
        imageId: (img.image_id as string) || '',
        thumbnail: (img.thumbnail as string) || '',
        width: (img.width as number) || 0,
        height: (img.height as number) || 0,
        format: (img.format as string) || 'webp',
      }));
    }
  } catch {}
  return undefined;
}