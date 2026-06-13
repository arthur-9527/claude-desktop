import React, { useState, useEffect, useCallback, useRef, createContext, useContext } from 'react';
import { wsClient } from './ws-client';
import { marked } from 'marked';
import { TitleBar } from './components/TitleBar';
import { MessagesArea } from './components/MessagesArea';
import { InputBar } from './components/InputBar';
import { ProcessZone } from './components/ProcessZone';
import { SettingsPanel } from './components/SettingsPanel';
import { HistoryPanel } from './components/HistoryPanel';
import { useWebSocketHandlers } from './hooks/useWebSocketHandlers';
import { useDesktopControl } from './hooks/useDesktopControl';
import type { ImageAttachment, ApprovalData, WsStatus, AppContextType, Message } from './types';

// Marked setup
marked.setOptions({ breaks: true, gfm: true });

// ===== Context =====
const AppContext = createContext<AppContextType>(null!);
export const useApp = () => useContext(AppContext);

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

  // Register WS message handlers
  useWebSocketHandlers(
    setWsStatus,
    setMessages,
    setStatusHistory,
    setApprovalData,
    setCurrentSessionId,
    setIsExecuting,
    setCapabilitiesReady,
    setAvailableModels,
    setCurrentModel,
  );

  // Register desktop control handlers
  useDesktopControl();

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
      id: `msg_${Date.now()}`, role: 'user', text, files: fileNames, images: imageInfos,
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