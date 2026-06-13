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
  processText: string;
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

// ===== 工具名称到友好提示的映射表 =====
const TOOL_LABEL_MAP: Record<string, string> = {
  // 文件操作
  read_file: '📖 正在读取文件...',
  write_to_file: '✏️ 正在写入文件...',
  replace_in_file: '✏️ 正在编辑文件...',
  search_files: '🔍 正在检索代码...',
  list_files: '📁 正在浏览目录...',
  list_code_definition_names: '🔬 正在分析代码结构...',

  // 命令执行
  execute_command: '⚡ 正在执行命令...',

  // 网络/搜索
  web_search: '🌐 正在检索网络内容...',
  web_fetch: '🌐 正在获取网页内容...',

  // 交互
  ask_followup_question: '❓ 正在等待用户输入...',
  attempt_completion: '✅ 正在生成结果...',
  plan_mode_respond: '📋 正在规划方案...',

  // 任务管理
  new_task: '🆕 正在创建子任务...',

  // 桌面操作
  desktop_screenshot: '📷 正在截取屏幕...',
  desktop_screen_info: '🖥️ 正在获取屏幕信息...',
  desktop_mouse_move: '🖱️ 正在移动鼠标...',
  desktop_mouse_drag: '🖱️ 正在拖拽鼠标...',
  desktop_mouse_scroll: '🖱️ 正在滚动鼠标...',
  desktop_mouse_leftClick: '🖱️ 正在点击鼠标...',
  desktop_mouse_rightClick: '🖱️ 正在右键点击...',
  desktop_mouse_doubleClick: '🖱️ 正在双击鼠标...',
  desktop_mouse_pressLeft: '🖱️ 正在按下鼠标...',
  desktop_mouse_releaseLeft: '🖱️ 正在释放鼠标...',
  desktop_mouse_position: '🖱️ 正在获取鼠标位置...',
  desktop_keyboard_type: '⌨️ 正在输入文本...',
  desktop_keyboard_hotkey: '⌨️ 正在按下快捷键...',
  desktop_keyboard_press: '⌨️ 正在按下按键...',
  desktop_keyboard_release: '⌨️ 正在释放按键...',

  // MCP 工具
  use_mcp_tool: '🔌 正在调用外部工具...',
  access_mcp_resource: '🔌 正在访问外部资源...',

  // 其他
  generate_explanation: '📝 正在生成解释...',
  load_mcp_documentation: '📚 正在加载文档...',
};

// 桌面工具前缀映射（批量匹配 desktop_xxx）
const DESKTOP_PREFIX_MAP: Record<string, string> = {
  'desktop_screenshot': '📷 正在截取屏幕...',
  'desktop_screen_': '🖥️ 正在获取桌面信息...',
  'desktop_mouse_': '🖱️ 正在操作鼠标...',
  'desktop_keyboard_': '⌨️ 正在输入...',
};

// ===== 增强版日志格式化函数 =====
function formatLogMessage(msg: string, extra?: Record<string, unknown>): string {
  if (!msg) return '⏳ 处理中...';

  // 优先使用 extra 中的 event_type 精确匹配
  const eventType = extra?.event_type as string;
  const toolName = extra?.tool_name as string;

  // ========== 工具调用 ==========
  if (eventType === 'tool_use' || (toolName && msg.startsWith('Tool:'))) {
    if (toolName) {
      // 剥离 mcp__{server}__ 前缀，获取实际工具名
      // 例如: mcp__desktop__desktop_screenshot → desktop_screenshot
      let strippedName = toolName;
      const mcpMatch = toolName.match(/^mcp__\w+__/);
      if (mcpMatch) {
        strippedName = toolName.slice(mcpMatch[0].length);
      }

      // 精确匹配（用剥离后的名称）
      if (TOOL_LABEL_MAP[strippedName]) return TOOL_LABEL_MAP[strippedName];
      // 桌面工具前缀匹配
      for (const [prefix, label] of Object.entries(DESKTOP_PREFIX_MAP)) {
        if (strippedName.startsWith(prefix)) return label;
      }
      // MCP 工具友好回退: [服务器名] 工具名
      if (mcpMatch) {
        const serverPart = toolName.slice(4, -strippedName.length - 2); // mcp__{server}__
        const friendlyName = strippedName.replace(/_/g, ' ');
        return `🔌 [${serverPart}] ${friendlyName}...`;
      }
      // web_search 相关
      if (toolName.includes('search') || toolName.includes('web')) return '🔍 正在检索...';
    }
    return '🔧 正在执行工具...';
  }

  // ========== 工具结果 ==========
  if (eventType === 'tool_result' || msg.startsWith('Tool Result:')) {
    if (toolName) {
      // 剥离 mcp__ 前缀显示友好名称
      const stripped = toolName.replace(/^mcp__\w+__/, '').replace(/_/g, ' ');
      return `✅ ${stripped} 执行完毕`;
    }
    return '✅ 工具执行完毕';
  }

  // ========== 思考 ==========
  if (eventType === 'thinking' || msg.toLowerCase().startsWith('thinking')) {
    return '💭 正在思考...';
  }

  // ========== 文本输出 ==========
  if (eventType === 'text' || msg.toLowerCase().startsWith('output')) {
    const text = msg.replace(/^output:?\s*/i, '').slice(0, 60);
    return `💬 ${text}${msg.length > 60 ? '...' : ''}`;
  }

  // ========== 生命周期 ==========
  if (msg.includes('任务开始')) return '🚀 正在启动...';
  if (msg.includes('任务完成') || msg.includes('执行完成')) return '🎉 任务完成！';
  if (msg.includes('任务失败')) return '❌ 任务失败';
  if (msg.includes('任务错误')) return '❌ 执行出错...';

  // ========== 通用回退 ==========
  if (msg.includes('错误') || msg.includes('error') || msg.includes('Error')) return '⚠️ 处理中...';

  // 直接截取展示
  return `${msg.slice(0, 50)}${msg.length > 50 ? '...' : ''}`;
}

// ===== App Component =====
export function App() {
  const [wsStatus, setWsStatus] = useState<WsStatus>('error');
  const [messages, setMessages] = useState<Message[]>([]);
  const [processText, setProcessText] = useState('');
  const [approvalData, setApprovalData] = useState<ApprovalData | null>(null);
  const [currentSessionId, setCurrentSessionId] = useState<string | null>(null);
  const [currentModel, setCurrentModel] = useState('');
  const [availableModels, setAvailableModels] = useState<string[]>([]);
  const [modelDropdownOpen, setModelDropdownOpen] = useState(false);
  const [showSettings, setShowSettings] = useState(false);
  const [showHistory, setShowHistory] = useState(false);
  const [isExecuting, setIsExecuting] = useState(false);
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

  // Register WS message handlers (with cleanup for StrictMode double-mount)
  useEffect(() => {
    const handlers: Array<[string, (data: Record<string, unknown>) => void]> = [
      ['log:entry', (data) => {
        const msg = (data.message as string) || '';
        const extra = data.extra as Record<string, unknown> | undefined;
        setProcessText(formatLogMessage(msg, extra));
      }],
      ['approval:request', (data) => {
        const metadata = (data.metadata as Record<string, unknown>) || {};
        setApprovalData({
          id: data.id as string,
          title: (data.title as string) || '工具调用确认',
          content: (data.content as string) || '',
          toolName: (metadata.tool_name as string) || '',
        });
        setProcessText('');
      }],
      ['approval:cancel', () => {
        setApprovalData(null);
        setProcessText('▶️ 继续执行...');
      }],
      ['task:result', (data) => {
        if (data.session_id) setCurrentSessionId(data.session_id as string);
        setProcessText('');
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
        setProcessText('📋 历史消息加载完成');
      }],
      ['session:delete', () => { wsClient.send('session:list', { limit: 50 }); }],
      ['system:error', (data) => {
        setProcessText('');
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

    setProcessText('🚀 正在启动...');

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
    if (!sent) setProcessText('⚠️ 未连接到后端，请检查后端是否运行');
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
    setProcessText('');
    setApprovalData(null);
    setIsExecuting(false);
  }, []);

  const clearApproval = useCallback(() => {
    setApprovalData(null);
  }, []);

  const interruptTask = useCallback(() => {
    wsClient.send('task:cancel', { session_id: currentSessionId });
    setProcessText('⏹️ 正在中断...');
  }, [currentSessionId]);

  const ctx: AppContextType = {
    wsStatus, messages, processText, approvalData, clearApproval,
    currentSessionId, currentModel, availableModels,
    modelDropdownOpen, toggleModelDropdown, closeModelDropdown, selectModel,
    sendMessage, handleQuickCommand, newSession,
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