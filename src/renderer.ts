/**
 * 前端渲染器
 *
 * 接入 WebSocket，处理完整的消息流程：
 * - 用户发送 → task:submit
 * - 后端过程 → log:entry → 单行覆写过程状态
 * - 后端审批 → approval:request → 审批按钮
 * - 后端结果 → task:result → 最终气泡 + HTML 弹窗
 * - 图片上传 → image:upload → 缩略图预览 → 发送 → image:show
 */

import { wsClient } from './ws-client.js';
import { marked } from 'marked';

// 配置 marked：安全渲染
marked.setOptions({
  breaks: true,       // 单换行转 <br>
  gfm: true,          // GitHub Flavored Markdown
});

// ===== DOM 元素 =====
const messagesContainer = document.getElementById('messages')!;
const processZone = document.getElementById('process-zone')!;
const wsIndicator = document.getElementById('ws-indicator')!;
const messageInput = document.getElementById('message-input') as HTMLTextAreaElement;
const sendBtn = document.getElementById('send-btn')!;
const uploadBtn = document.getElementById('upload-btn')!;
const fileInput = document.getElementById('file-input') as HTMLInputElement;
const uploadFilesContainer = document.getElementById('upload-files')!;
const dropZone = document.getElementById('drop-zone')!;
const settingsBtn = document.getElementById('settings-btn')!;
const settingsPanel = document.getElementById('settings-panel')!;
const closeSettingsBtn = document.getElementById('close-settings-btn')!;
const minimizeBtn = document.getElementById('minimize-btn')!;
const historyBtn = document.getElementById('history-btn')!;
const historyPanel = document.getElementById('history-panel')!;
const closeHistoryBtn = document.getElementById('close-history-btn')!;
const historyList = document.getElementById('history-list')!;
const historySelectAll = document.getElementById('history-select-all') as HTMLInputElement;
const historyCancelBtn = document.getElementById('history-cancel-btn')!;
const historyDeleteBtn = document.getElementById('history-delete-btn')!;
const newSessionBtn = document.getElementById('new-session-btn')!;
const modelSelector = document.getElementById('model-selector')!;
const modelCurrent = document.getElementById('model-current')!;
const modelDropdown = document.getElementById('model-dropdown')!;

// ===== 模型状态 =====
let currentModel: string = '';
let availableModels: string[] = [];
let modelDropdownOpen = false;

// ===== 一般状态 =====
let uploadedFiles: File[] = [];
let uploadedImages: Array<{ imageId: string; thumbnail: string; base64: string; width: number; height: number; format: string }> = [];
let currentStatusLine: HTMLElement | null = null;   // 当前过程状态行
let currentApprovalBar: HTMLElement | null = null;  // 当前审批栏
let currentHtmlContent: string = '';                 // 当前弹窗 HTML 内容（用于新窗口打开）
let currentSessionId: string | null = null;           // 当前会话 ID（用于多轮对话）

// ===== 图片处理 =====

/** 检测 WebP 支持 */
function supportsWebP(): boolean {
  try {
    return document.createElement('canvas').toDataURL('image/webp', 0.1).startsWith('data:image/webp');
  } catch {
    return false;
  }
}

// qwopus-27b via LiteLLM 不支持 WebP，统一使用 JPEG
const IMAGE_FORMAT = 'jpeg';
const IMAGE_MIME = 'image/jpeg';

/** 压缩图片到 720p，返回 Base64 */
function compressImage(file: File, maxWidth = 1280, maxHeight = 720, quality = 0.8): Promise<{
  base64: string;
  width: number;
  height: number;
  format: string;
}> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    const url = URL.createObjectURL(file);

    img.onload = () => {
      URL.revokeObjectURL(url);

      let { width, height } = img;
      // 等比缩放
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

      const base64 = canvas.toDataURL(IMAGE_MIME, quality);
      resolve({
        base64: base64.split(',')[1], // 去掉 data:image/... 前缀
        width,
        height,
        format: IMAGE_FORMAT,
      });
    };

    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error('图片加载失败'));
    };
    img.src = url;
  });
}

/** 生成缩略图，maxSize 指最大宽度 */
function generateThumbnail(base64Data: string, maxSize = 240, quality = 0.7): Promise<string> {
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

      const thumb = canvas.toDataURL(IMAGE_MIME, quality);
      resolve(thumb.split(',')[1]);
    };
    img.onerror = () => reject(new Error('缩略图生成失败'));
    img.src = `data:${IMAGE_MIME};base64,${base64Data}`;
  });
}

/** 检测文件是否为图片 */
function isImageFile(file: File): boolean {
  return file.type.startsWith('image/');
}

/** 生成唯一图片 ID（前端侧） */
function generateImageId(): string {
  const arr = new Uint8Array(12);
  crypto.getRandomValues(arr);
  return 'img_' + Array.from(arr).map(b => b.toString(16).padStart(2, '0')).join('');
}

// ===== 初始化 =====
function init(): void {
  setupEventListeners();
  bindWsStatus();
  wsClient.connect();
}

/** 绑定 WS 状态到标题栏指示灯 */
function bindWsStatus(): void {
  wsClient.onStatusChange((status) => {
    wsIndicator.className = 'ws-indicator ' + status;
    wsIndicator.title = {
      connecting: 'WebSocket 连接中...',
      connected: 'WebSocket 已连接',
      error: 'WebSocket 断开',
    }[status];

    // WS 连接成功后请求模型列表
    if (status === 'connected') {
      console.log('[App] WS 已连接，请求模型列表...');
      wsClient.send('model:list', {});
    }
  });
}

// ===== 事件监听 =====
function setupEventListeners(): void {
  // 发送消息
  sendBtn.addEventListener('click', sendMessage);
  messageInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  });

  // 模型切换 — 点击弹出/收回下拉菜单
  modelCurrent.addEventListener('click', (e) => {
    e.stopPropagation();
    toggleModelDropdown();
  });

  // 点击页面其他地方关闭下拉
  document.addEventListener('click', () => {
    if (modelDropdownOpen) closeModelDropdown();
  });

  // 自动调整输入框高度
  messageInput.addEventListener('input', () => {
    messageInput.style.height = 'auto';
    messageInput.style.height = Math.min(messageInput.scrollHeight, 120) + 'px';
  });

  // 上传文件
  uploadBtn.addEventListener('click', () => fileInput.click());
  fileInput.addEventListener('change', handleFileSelect);

  // 拖拽
  document.addEventListener('dragover', (e) => {
    e.preventDefault();
    dropZone.classList.add('active');
  });
  document.addEventListener('dragleave', (e) => {
    if (e.relatedTarget === null) dropZone.classList.remove('active');
  });
  document.addEventListener('drop', (e) => {
    e.preventDefault();
    dropZone.classList.remove('active');
    handleFileDrop(e);
  });

  // 剪贴板粘贴图片 (Ctrl+V)
  document.addEventListener('paste', async (e) => {
    const items = e.clipboardData?.items;
    if (!items) return;
    const imageFiles: File[] = [];
    for (const item of items) {
      if (item.type.startsWith('image/')) {
        const file = item.getAsFile();
        if (file) imageFiles.push(file);
      }
    }
    if (imageFiles.length > 0) {
      await processUploadedFiles(imageFiles);
    }
  });

  // 设置面板
  settingsBtn.addEventListener('click', () => settingsPanel.classList.add('open'));
  closeSettingsBtn.addEventListener('click', () => settingsPanel.classList.remove('open'));

  // 历史面板
  historyBtn.addEventListener('click', () => {
    historyPanel.classList.add('open');
    wsClient.send('session:list', { limit: 50 });
  });
  closeHistoryBtn.addEventListener('click', () => historyPanel.classList.remove('open'));

  // 新建会话
  newSessionBtn.addEventListener('click', () => {
    currentSessionId = null;
    console.log('[App] 创建新会话');
    clearMessages();
    hideStatus();
    showStatus('新会话已创建');
    removeWelcome();
  });

  minimizeBtn.addEventListener('click', () => {
    window.electronAPI?.toggleWindow();
  });
}

// ===== 消息发送 =====
async function sendMessage(): Promise<void> {
  const content = messageInput.value.trim();
  const hasImages = uploadedImages.length > 0;
  const hasFiles = uploadedFiles.length > 0;

  if (!content && !hasImages && !hasFiles) return;

  // 移除欢迎消息
  removeWelcome();

  // 收集所有附件信息用于气泡显示
  const fileNames = uploadedFiles.map(f => f.name);
  const imageInfos = uploadedImages.map(img => ({
    imageId: img.imageId,
    thumbnail: img.thumbnail,
    base64: img.base64,
    width: img.width,
    height: img.height,
    format: img.format,
  }));

  // 1. 创建用户气泡（显示缩略图 + 文件名）
  addUserBubble(content, fileNames, imageInfos);

  // 2. 显示过程状态行
  showStatus('正在启动...');

  // 3. 通过 WebSocket 发送任务
  console.log('[App] 发送任务:', content, 'session=', currentSessionId, 'model=', currentModel);

  const taskData: Record<string, unknown> = {
    prompt: content,
    session_id: currentSessionId,
    continue_session: currentSessionId !== null,
    metadata: {
      model: currentModel || undefined,
    },
  };

  // 图片随消息一起发送（不再单独上传）
  if (hasImages) {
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

  if (!sent) {
    console.error('[App] ❌ WS 未连接，消息未发送！');
    showStatus('未连接到后端，请检查后端是否运行');
  }

  // 清空输入
  messageInput.value = '';
  messageInput.style.height = 'auto';
  uploadedFiles = [];
  uploadedImages = [];
  renderUploadedFiles();
}

// ===== 气泡管理 =====
function addUserBubble(
  text: string,
  files?: string[],
  images?: Array<{ imageId: string; thumbnail: string; base64?: string; width: number; height: number; format: string }>
): HTMLElement {
  const div = document.createElement('div');
  div.className = 'message user';

  const avatar = document.createElement('div');
  avatar.className = 'message-avatar';
  avatar.innerHTML = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="width:16px;height:16px"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>';

  const contentDiv = document.createElement('div');
  contentDiv.className = 'message-content';

  // 图片缩略图（滑动窗口）
  if (images && images.length > 0) {
    const imgContainer = document.createElement('div');
    imgContainer.className = 'message-images';
    images.forEach(img => {
      const wrapper = document.createElement('div');
      wrapper.className = 'message-image-wrapper';
      const el = document.createElement('img');
      el.className = 'message-image';
      el.src = `data:image/${img.format};base64,${img.thumbnail}`;
      el.style.width = img.width > 240 ? '240px' : img.width + 'px';
      el.style.height = 'auto';
      el.loading = 'lazy';
      el.title = '点击查看原图';
      el.dataset.imageId = img.imageId;
      el.dataset.width = String(img.width);
      el.dataset.height = String(img.height);
      if (img.base64) {
        el.dataset.base64 = img.base64;
      }
      el.addEventListener('click', () => {
        requestImageView(img.imageId);
      });
      wrapper.appendChild(el);
      imgContainer.appendChild(wrapper);
    });
    contentDiv.appendChild(imgContainer);
  }

  // 文件附件
  if (files && files.length > 0) {
    files.forEach(name => {
      const att = document.createElement('div');
      att.className = 'file-attachment';
      att.innerHTML = `<span class="file-icon"><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="width:14px;height:14px;vertical-align:middle"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/><polyline points="10 9 9 9 8 9"/></svg></span><span>${name}</span>`;
      contentDiv.appendChild(att);
    });
  }

  if (text) {
    const p = document.createElement('div');
    p.className = 'md-content';
    p.innerHTML = marked.parse(text) as string;
    contentDiv.appendChild(p);
  }

  div.appendChild(avatar);
  div.appendChild(contentDiv);
  messagesContainer.appendChild(div);
  scrollToBottom();

  return div;
}

function addAssistantBubble(text: string, panelHtml?: Record<string, unknown>, images?: Array<{
  imageId: string; thumbnail: string; width: number; height: number; format: string; source: string;
}>): HTMLElement {
  const div = document.createElement('div');
  div.className = 'message assistant';

  const avatar = document.createElement('div');
  avatar.className = 'message-avatar';
  avatar.innerHTML = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="width:16px;height:16px"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>';

  const contentDiv = document.createElement('div');
  contentDiv.className = 'message-content';

  // 图片缩略图
  if (images && images.length > 0) {
    const imgContainer = document.createElement('div');
    imgContainer.className = 'message-images';
    images.forEach(img => {
      const wrapper = document.createElement('div');
      wrapper.className = 'message-image-wrapper';
      const el = document.createElement('img');
      el.className = 'message-image';
      el.src = `data:image/${img.format};base64,${img.thumbnail}`;
      el.style.width = img.width > 240 ? '240px' : img.width + 'px';
      el.style.height = 'auto';
      el.loading = 'lazy';
      el.title = '点击查看原图';
      el.dataset.imageId = img.imageId;
      el.dataset.width = String(img.width);
      el.dataset.height = String(img.height);
      el.addEventListener('click', () => {
        requestImageView(img.imageId);
      });
      wrapper.appendChild(el);
      imgContainer.appendChild(wrapper);
    });
    contentDiv.appendChild(imgContainer);
  }

  if (text) {
    const p = document.createElement('div');
    p.className = 'md-content';
    p.innerHTML = marked.parse(text) as string;
    contentDiv.appendChild(p);
  }

  // 如果有 HTML 面板，添加查看按钮
  if (panelHtml && panelHtml.html) {
    const btn = document.createElement('button');
    btn.className = 'view-html-btn';
    btn.textContent = '查看页面';
    btn.addEventListener('click', () => {
      showHtmlPopup(panelHtml.html as string);
    });
    contentDiv.appendChild(btn);
  }

  div.appendChild(avatar);
  div.appendChild(contentDiv);
  messagesContainer.appendChild(div);
  scrollToBottom();

  return div;
}

// ===== 过程状态行 =====
function showStatus(text: string): void {
  removeApprovalBar();

  if (!currentStatusLine) {
    currentStatusLine = document.createElement('div');
    currentStatusLine.className = 'status-line';
    processZone.appendChild(currentStatusLine);
  }

  currentStatusLine.innerHTML = `<span class="status-text">${text}</span>`;
}

function hideStatus(): void {
  if (currentStatusLine) {
    currentStatusLine.remove();
    currentStatusLine = null;
  }
}

// ===== 审批栏 =====
function showApprovalBar(data: Record<string, unknown>): void {
  hideStatus();

  const id = data.id as string;
  const title = (data.title as string) || '工具调用确认';
  const content = (data.content as string) || '';
  const metadata = (data.metadata as Record<string, unknown>) || {};
  const toolName = (metadata.tool_name as string) || '';

  if (currentApprovalBar) {
    currentApprovalBar.remove();
  }

  currentApprovalBar = document.createElement('div');
  currentApprovalBar.className = 'approval-bar';
  currentApprovalBar.innerHTML = `
    <div class="approval-header">${escapeHtml(title)}</div>
    <div class="approval-tool">工具: <strong>${escapeHtml(toolName)}</strong></div>
    <div class="approval-detail">${escapeHtml(content)}</div>
    <div class="approval-actions">
      <button class="approval-btn approve" data-id="${escapeHtml(id)}" data-approved="true">批准</button>
      <button class="approval-btn reject" data-id="${escapeHtml(id)}" data-approved="false">拒绝</button>
    </div>
  `;

  processZone.appendChild(currentApprovalBar);

  // 绑定按钮事件
  currentApprovalBar.querySelector('.approve')?.addEventListener('click', () => {
    wsClient.send('approval:response', { id, approved: true });
    removeApprovalBar();
    showStatus('继续执行...');
  });

  currentApprovalBar.querySelector('.reject')?.addEventListener('click', () => {
    wsClient.send('approval:response', { id, approved: false });
    removeApprovalBar();
    hideStatus();
    addAssistantBubble('工具调用已被拒绝。');
  });
}

function removeApprovalBar(): void {
  if (currentApprovalBar) {
    currentApprovalBar.remove();
    currentApprovalBar = null;
  }
}

// ===== HTML 弹窗管理（独立 Electron 窗口） =====

function showHtmlPopup(html: string): void {
  currentHtmlContent = html;

  if (window.electronAPI?.openHtmlPopup) {
    window.electronAPI.openHtmlPopup(html);
  } else {
    const blob = new Blob([html], { type: 'text/html' });
    const url = URL.createObjectURL(blob);
    window.open(url, '_blank');
  }

  console.log('[App] 📄 HTML 弹窗已打开，内容长度:', html.length);
}

function hideHtmlPopup(): void {
  if (window.electronAPI?.closeHtmlPopup) {
    window.electronAPI.closeHtmlPopup();
  }
  console.log('[App] 📄 HTML 弹窗已关闭');
}

// ===== 图片预览弹窗 =====

let imagePreviewOverlay: HTMLElement | null = null;

/** 直接显示图片预览（无需后端请求） */
function requestImageView(imageId: string): void {
  // 在当前消息气泡中查找对应图片元素
  const imgEl = document.querySelector(`img[data-image-id="${imageId}"]`) as HTMLImageElement;
  if (imgEl) {
    // 优先使用 dataset 中的原图 base64（用户上传的图片才有）
    if (imgEl.dataset.base64) {
      const fmt = imgEl.src.match(/data:image\/(\w+);/)?.[1] || 'jpeg';
      const w = parseInt(imgEl.dataset.width || '0');
      const h = parseInt(imgEl.dataset.height || '0');
      showImagePreview(imgEl.dataset.base64, fmt, w, h);
      return;
    }
    // 回退：从 src（缩略图）提取 base64
    if (imgEl.src) {
      const parts = imgEl.src.split(';base64,');
      if (parts.length === 2) {
        const base64 = parts[1];
        const fmtMatch = imgEl.src.match(/data:image\/(\w+);/);
        const fmt = fmtMatch ? fmtMatch[1] : 'webp';
        const w = parseInt(imgEl.dataset.width || '0');
        const h = parseInt(imgEl.dataset.height || '0');
        showImagePreview(base64, fmt, w, h);
        return;
      }
    }
  }
  // 回退：从上传缓冲区查找
  const uploaded = uploadedImages.find(img => img.imageId === imageId);
  if (uploaded) {
    showImagePreview(uploaded.base64, uploaded.format, uploaded.width, uploaded.height);
  }
}

function showImageLoadingOverlay(): void {
  removeImagePreview();

  imagePreviewOverlay = document.createElement('div');
  imagePreviewOverlay.className = 'image-preview-overlay';
  imagePreviewOverlay.innerHTML = `
    <div class="image-preview-close" id="image-preview-close">
      <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
    </div>
    <div class="image-preview-loading">加载中...</div>
  `;
  document.body.appendChild(imagePreviewOverlay);

  imagePreviewOverlay.addEventListener('click', (e) => {
    if (e.target === imagePreviewOverlay || (e.target as HTMLElement).id === 'image-preview-close') {
      removeImagePreview();
    }
  });
  document.addEventListener('keydown', handleImagePreviewEsc);
}

function handleImagePreviewEsc(e: KeyboardEvent): void {
  if (e.key === 'Escape') {
    removeImagePreview();
  }
}

/** 显示图片预览——优先使用 Electron 独立窗口（与 HTML 弹窗一致） */
function showImagePreview(base64Data: string, format: string, width: number, height: number): void {
  if (window.electronAPI?.openImagePopup) {
    window.electronAPI.openImagePopup({ base64: base64Data, format, width, height });
    return;
  }
}

function removeImagePreview(): void {
  if (imagePreviewOverlay) {
    imagePreviewOverlay.remove();
    imagePreviewOverlay = null;
    document.removeEventListener('keydown', handleImagePreviewEsc);
  }
}

// ===== 消息处理器注册 =====
function registerMessageHandlers(): void {
  // 过程日志 → 更新状态行
  wsClient.on('log:entry', (data) => {
    const message = (data.message as string) || '';
    const text = formatLogMessage(message);
    showStatus(text);
  });

  // 审批请求 → 显示审批栏
  wsClient.on('approval:request', (data) => {
    showApprovalBar(data);
  });

  // 审批取消（后端超时）
  wsClient.on('approval:cancel', () => {
    removeApprovalBar();
    showStatus('继续执行...');
  });

  // 任务结果 → 隐藏过程，显示最终气泡，自动弹出 HTML（首次完成时）
  wsClient.on('task:result', (data) => {
    if (data.session_id) {
      currentSessionId = data.session_id as string;
      console.log('[App] 保存 session_id:', currentSessionId);
    }

    hideStatus();
    removeApprovalBar();

    if (data.success) {
      const content = (data.content as string) || '';
      const duration = data.duration_ms as number || 0;
      const panelHtml = data.panel_html as Record<string, unknown> | undefined;

      const bubble = addAssistantBubble(content, panelHtml);

      if (duration > 0) {
        const meta = document.createElement('div');
        meta.className = 'bubble-meta';
        meta.textContent = `${(duration / 1000).toFixed(1)}s`;
        bubble.querySelector('.message-content')?.appendChild(meta);
      }

      if (panelHtml && panelHtml.html) {
        showHtmlPopup(panelHtml.html as string);
      }
    } else {
      const error = (data.error as string) || '未知错误';
      addAssistantBubble(`执行失败: ${error}`);
    }
  });

  // HTML 面板 → 弹窗显示（后端主动推送）
  wsClient.on('html:show', (data) => {
    const html = (data.html as string) || '';
    if (html) {
      showHtmlPopup(html);
    }
  });

  // 图片上传确认
  wsClient.on('image:upload', (data) => {
    const imageId = data.image_id as string;
    const success = data.success as boolean;
    if (success && imageId) {
      console.log('[App] ✅ 图片上传确认:', imageId);
    }
  });

  // 图片展示（系统/用户图片）
  wsClient.on('image:show', (data) => {
    const imageId = data.image_id as string;
    const thumbnail = data.thumbnail as string;
    const width = data.width as number;
    const height = data.height as number;
    const source = (data.source as string) || 'system';
    const format = (data.format as string) || 'webp';

    console.log('[App] 🖼️ 收到图片展示:', imageId, source, `${width}x${height}`);

    if (source === 'user') {
      addUserBubble('', [], [{ imageId, thumbnail, width, height, format }]);
    } else {
      addAssistantBubble('', undefined, [{ imageId, thumbnail, width, height, format, source }]);
    }
  });

  // 图片原图返回
  wsClient.on('image:request', (data) => {
    const base64Data = data.base64_data as string;
    const width = data.width as number;
    const height = data.height as number;
    const format = (data.format as string) || 'webp';

    if (base64Data) {
      showImagePreview(base64Data, format, width, height);
    }
  });

  // 历史会话列表
  wsClient.on('session:list', (data) => {
    const sessions = (data.sessions as Array<Record<string, unknown>>) || [];
    historySelectAll.checked = false;
    updateDeleteButton();
    if (sessions.length === 0) {
      historyList.innerHTML = '<div class="history-empty">暂无历史会话</div>';
      return;
    }
    historyList.innerHTML = '';
    sessions.forEach((s) => {
      const sesId = s.session_id as string;
      const title = (s.summary as string) || (s.first_prompt as string) || '无标题';
      const mtime = s.last_modified as number || 0;
      const timeStr = mtime ? new Date(mtime).toLocaleString('zh-CN') : '';

      const item = document.createElement('div');
      item.className = 'history-item' + (sesId === currentSessionId ? ' active' : '');
      const cb = document.createElement('input');
      cb.type = 'checkbox';
      cb.className = 'history-item-checkbox';
      cb.dataset.sessionId = sesId;
      cb.addEventListener('click', (e) => {
        e.stopPropagation();
        updateDeleteButton();
        settleSelectAll();
      });
      const body = document.createElement('div');
      body.className = 'history-item-body';
      body.innerHTML = `
        <div class="history-item-title">${escapeHtml(title.slice(0, 60))}</div>
        <div class="history-item-meta">
          <span>${timeStr}</span>
        </div>
      `;
      body.addEventListener('click', () => {
        currentSessionId = sesId;
        historyPanel.classList.remove('open');
        console.log('[App] 切换到会话:', sesId);
        removeWelcome();
        clearMessages();
        showStatus('加载历史消息...');
        wsClient.send('session:messages', { session_id: sesId });
      });
      item.appendChild(cb);
      item.appendChild(body);
      historyList.appendChild(item);
    });
  });

  // 全选/取消全选
  historySelectAll.addEventListener('change', () => {
    const checked = historySelectAll.checked;
    historyList.querySelectorAll<HTMLInputElement>('.history-item-checkbox').forEach((cb) => {
      cb.checked = checked;
    });
    updateDeleteButton();
  });

  // 取消按钮
  historyCancelBtn.addEventListener('click', () => {
    historySelectAll.checked = false;
    historyList.querySelectorAll<HTMLInputElement>('.history-item-checkbox').forEach((cb) => {
      cb.checked = false;
    });
    historyPanel.classList.remove('open');
    updateDeleteButton();
  });

  // 删除选中
  historyDeleteBtn.addEventListener('click', () => {
    const checked = historyList.querySelectorAll<HTMLInputElement>('.history-item-checkbox:checked');
    if (checked.length === 0) return;
    checked.forEach((cb) => {
      wsClient.send('session:delete', { session_id: cb.dataset.sessionId });
    });
    setTimeout(() => {
      wsClient.send('session:list', { limit: 50 });
    }, 300);
  });

  // 会话消息历史 → 渲染气泡
  wsClient.on('session:messages', (data) => {
    const msgs = (data.messages as Array<Record<string, unknown>>) || [];
    renderHistoryMessages(msgs);
  });

  // 会话删除结果 → 刷新列表
  wsClient.on('session:delete', () => {
    wsClient.send('session:list', { limit: 50 });
  });

  // 系统状态
  wsClient.on('system:status', (data) => {
    const status = data.status as string;
    console.log('[App] 系统状态:', status);
    if (status === 'connected') {
      removeWelcome();
    }
  });

  // 系统错误
  wsClient.on('system:error', (data) => {
    hideStatus();
    removeApprovalBar();
    const error = (data.error as string) || '系统错误';
    addAssistantBubble(`系统错误: ${error}`);
  });

  // ===== 桌面控制 → 调用 Electron main 进程的 IPC handlers =====

  /** 通用桌面控制响应：调用 IPC → 回复后端 */
  async function handleDesktopRequest(data: Record<string, unknown>, action: string, fn: () => Promise<any>): Promise<void> {
    const requestId = data._requestId as string;
    console.log(`[App] 🖥️ 收到桌面控制请求: ${action}, requestId=${requestId}`, data);
    try {
      const result = await fn();
      console.log(`[App] 🖥️ ${action} 执行结果:`, result);
      wsClient.send('desktop:response', { requestId, ...result });
    } catch (e: any) {
      console.error(`[App] 🖥️ ${action} 执行异常:`, e);
      wsClient.send('desktop:response', { requestId, success: false, error: e.message || String(e) });
    }
  }

  wsClient.on('desktop:screenshot', (data) => {
    const quality = (data.quality as number) ?? 60;
    const maxWidth = (data.maxWidth as number) ?? 1366;
    const maxHeight = (data.maxHeight as number) ?? 768;
    handleDesktopRequest(data, 'screenshot', () =>
      window.electronAPI?.desktopScreenshot({ quality, maxWidth, maxHeight }) ??
      Promise.resolve({ success: false, error: 'electronAPI 不可用' })
    );
  });

  wsClient.on('desktop:screen:info', (data) => {
    handleDesktopRequest(data, 'screen:info', () =>
      window.electronAPI?.desktopScreenInfo?.() ??
      Promise.resolve({ success: false, error: 'electronAPI 不可用' })
    );
  });

  wsClient.on('desktop:mouse:move', (data) => {
    const x = (data.x as number) ?? 500;
    const y = (data.y as number) ?? 500;
    handleDesktopRequest(data, 'mouse:move', () =>
      window.electronAPI?.desktopMouseMove?.({ x, y }) ??
      Promise.resolve({ success: false, error: 'electronAPI 不可用' })
    );
  });

  wsClient.on('desktop:mouse:drag', (data) => {
    const x = (data.x as number) ?? 500;
    const y = (data.y as number) ?? 500;
    handleDesktopRequest(data, 'mouse:drag', () =>
      window.electronAPI?.desktopMouseDrag?.({ x, y }) ??
      Promise.resolve({ success: false, error: 'electronAPI 不可用' })
    );
  });

  wsClient.on('desktop:mouse:scroll', (data) => {
    const direction = (data.direction as string) ?? 'down';
    const amount = (data.amount as number) ?? 1;
    handleDesktopRequest(data, 'mouse:scroll', () =>
      window.electronAPI?.desktopMouseScroll?.({ direction, amount }) ??
      Promise.resolve({ success: false, error: 'electronAPI 不可用' })
    );
  });

  wsClient.on('desktop:mouse:leftClick', (data) => {
    const x = data.x as number | undefined;
    const y = data.y as number | undefined;
    handleDesktopRequest(data, 'mouse:leftClick', () =>
      window.electronAPI?.desktopMouseLeftClick?.(x !== undefined && y !== undefined ? { x, y } : undefined) ??
      Promise.resolve({ success: false, error: 'electronAPI 不可用' })
    );
  });

  wsClient.on('desktop:mouse:rightClick', (data) => {
    const x = data.x as number | undefined;
    const y = data.y as number | undefined;
    handleDesktopRequest(data, 'mouse:rightClick', () =>
      window.electronAPI?.desktopMouseRightClick?.(x !== undefined && y !== undefined ? { x, y } : undefined) ??
      Promise.resolve({ success: false, error: 'electronAPI 不可用' })
    );
  });

  wsClient.on('desktop:mouse:doubleClick', (data) => {
    const x = data.x as number | undefined;
    const y = data.y as number | undefined;
    handleDesktopRequest(data, 'mouse:doubleClick', () =>
      window.electronAPI?.desktopMouseDoubleClick?.(x !== undefined && y !== undefined ? { x, y } : undefined) ??
      Promise.resolve({ success: false, error: 'electronAPI 不可用' })
    );
  });

  wsClient.on('desktop:mouse:pressLeft', (data) => {
    handleDesktopRequest(data, 'mouse:pressLeft', () =>
      window.electronAPI?.desktopMousePressLeft?.() ??
      Promise.resolve({ success: false, error: 'electronAPI 不可用' })
    );
  });

  wsClient.on('desktop:mouse:releaseLeft', (data) => {
    handleDesktopRequest(data, 'mouse:releaseLeft', () =>
      window.electronAPI?.desktopMouseReleaseLeft?.() ??
      Promise.resolve({ success: false, error: 'electronAPI 不可用' })
    );
  });

  wsClient.on('desktop:mouse:position', (data) => {
    handleDesktopRequest(data, 'mouse:position', () =>
      window.electronAPI?.desktopMousePosition?.() ??
      Promise.resolve({ success: false, error: 'electronAPI 不可用' })
    );
  });

  wsClient.on('desktop:keyboard:type', (data) => {
    const text = (data.text as string) ?? '';
    handleDesktopRequest(data, 'keyboard:type', () =>
      window.electronAPI?.desktopKeyboardType?.({ text }) ??
      Promise.resolve({ success: false, error: 'electronAPI 不可用' })
    );
  });

  wsClient.on('desktop:keyboard:hotkey', (data) => {
    const keys = (data.keys as string[]) ?? [];
    handleDesktopRequest(data, 'keyboard:hotkey', () =>
      window.electronAPI?.desktopKeyboardHotkey?.({ keys }) ??
      Promise.resolve({ success: false, error: 'electronAPI 不可用' })
    );
  });

  wsClient.on('desktop:keyboard:press', (data) => {
    const key = (data.key as string) ?? '';
    handleDesktopRequest(data, 'keyboard:press', () =>
      window.electronAPI?.desktopKeyboardPress?.({ key }) ??
      Promise.resolve({ success: false, error: 'electronAPI 不可用' })
    );
  });

  wsClient.on('desktop:keyboard:release', (data) => {
    const key = (data.key as string) ?? '';
    handleDesktopRequest(data, 'keyboard:release', () =>
      window.electronAPI?.desktopKeyboardRelease?.({ key }) ??
      Promise.resolve({ success: false, error: 'electronAPI 不可用' })
    );
  });

  // 模型列表 → 填充自定义下拉菜单
  wsClient.on('model:list', (data) => {
    const models = (data.models as string[]) || [];
    const configuredModel = (data.current as string) || '';

    console.log('[App] 收到模型列表:', models, '配置默认:', configuredModel);

    availableModels = models;

    const savedModel = localStorage.getItem('selected-model');

    if (models.length === 0) {
      currentModel = '';
      modelCurrent.textContent = '无可用模型';
      return;
    }

    currentModel = savedModel || configuredModel || models[0];
    if (!models.includes(currentModel)) {
      currentModel = models[0];
      localStorage.removeItem('selected-model');
    }

    updateModelDisplay();
    console.log('[App] 模型下拉已填充，选中:', currentModel);
  });
}

// ===== 模型下拉菜单交互 =====

function toggleModelDropdown(): void {
  if (modelDropdownOpen) {
    closeModelDropdown();
  } else {
    openModelDropdown();
  }
}

function openModelDropdown(): void {
  modelDropdown.innerHTML = '';
  availableModels.forEach((m) => {
    const div = document.createElement('div');
    div.className = 'model-option' + (m === currentModel ? ' active' : '');
    div.textContent = m;
    div.addEventListener('click', (e) => {
      e.stopPropagation();
      selectModel(m);
    });
    modelDropdown.appendChild(div);
  });
  modelDropdown.classList.add('open');
  modelDropdownOpen = true;
}

function closeModelDropdown(): void {
  modelDropdown.classList.remove('open');
  modelDropdownOpen = false;
}

function selectModel(model: string): void {
  currentModel = model;
  localStorage.setItem('selected-model', model);
  closeModelDropdown();
  updateModelDisplay();
  console.log('[App] 切换模型:', model);
}

function updateModelDisplay(): void {
  modelCurrent.textContent = currentModel || '选择模型';
}

// ===== 工具函数 =====

function formatLogMessage(msg: string): string {
  if (!msg) return '处理中...';

  const lower = msg.toLowerCase();

  if (lower.startsWith('thinking') || lower.startsWith('thinking:')) {
    return '正在思考...';
  }
  if (lower.startsWith('output') || lower.startsWith('output:')) {
    const text = msg.replace(/^output:?\s*/i, '').slice(0, 50);
    return `${text}${msg.length > 50 ? '...' : ''}`;
  }
  if (lower.startsWith('tool result') || lower.startsWith('tool result:')) {
    const text = msg.replace(/^tool result:?\s*/i, '').slice(0, 40);
    return `${text}${msg.length > 40 ? '...' : ''}`;
  }
  if (lower.includes('任务开始')) {
    return '正在启动...';
  }
  if (lower.includes('任务完成') || lower.includes('执行完成')) {
    return '完成！';
  }
  if (lower.includes('任务失败') || lower.includes('任务错误')) {
    return '执行出错...';
  }
  if (lower.includes('错误') || lower.includes('error')) {
    return '处理中...';
  }

  return `${msg.slice(0, 40)}${msg.length > 40 ? '...' : ''}`;
}

function escapeHtml(str: string): string {
  const div = document.createElement('div');
  div.textContent = str;
  return div.innerHTML;
}

function updateDeleteButton(): void {
  const count = historyList.querySelectorAll<HTMLInputElement>('.history-item-checkbox:checked').length;
  historyDeleteBtn.textContent = `删除选中 (${count})`;
  historyDeleteBtn.disabled = count === 0;
}

function settleSelectAll(): void {
  const all = historyList.querySelectorAll<HTMLInputElement>('.history-item-checkbox');
  const checked = historyList.querySelectorAll<HTMLInputElement>('.history-item-checkbox:checked');
  historySelectAll.checked = all.length > 0 && checked.length === all.length;
}

function removeWelcome(): void {
  const welcome = messagesContainer.querySelector('.welcome');
  if (welcome) welcome.remove();
}

function clearMessages(): void {
  const bubbles = messagesContainer.querySelectorAll('.message');
  bubbles.forEach(b => b.remove());
}

function renderHistoryMessages(msgs: Array<Record<string, unknown>>): void {
  hideStatus();
  if (!msgs || msgs.length === 0) {
    showStatus('该会话无消息记录');
    return;
  }
  console.log('[App] 渲染历史消息:', msgs.length, '条');

  msgs.forEach((m) => {
    const msgType = (m.type as string) || 'user';
    const content = (m.content as string) || '';
    const role = (m.role as string) || 'user';
    const rawMessage = m.raw_message as string | undefined;

    if (!content && msgType !== 'thinking') return;

    if (role === 'user' || msgType === 'user') {
      // 解析 raw_message 中的图片数据
      const images = parseImagesFromRaw(rawMessage);
      addUserBubble(content, undefined, images);
    } else if (msgType === 'tool_use') {
      // 跳过所有 MCP 工具调用（不在聊天窗口显示）
      try {
        const tc = JSON.parse(content);
        const toolName = tc.tool || '';
        if (toolName.startsWith('mcp__')) return;
      } catch {}
      const div = document.createElement('div');
      div.className = 'message assistant tool-msg';
      let toolLabel = content;
      try {
        const tc = JSON.parse(content);
        toolLabel = `${tc.tool || '工具'}`;
      } catch { /* use raw */ }
      div.innerHTML = `
        <div class="message-avatar"><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="width:16px;height:16px"><path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/></svg></div>
        <div class="message-content"><small>${escapeHtml(toolLabel.slice(0, 120))}</small></div>
      `;
      messagesContainer.appendChild(div);
    } else {
      // 解析 raw_message 中的 panel_html
      let panelHtml: Record<string, unknown> | undefined;
      if (rawMessage) {
        try {
          const parsed = JSON.parse(rawMessage);
          if (parsed.panel_html) {
            panelHtml = parsed.panel_html as Record<string, unknown>;
          }
        } catch { /* ignore parse errors */ }
      }
      addAssistantBubble(content, panelHtml);
    }
  });

  showStatus('历史消息加载完成');
}

/** 从 raw_message JSON 解析图片数据 */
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
  } catch { /* ignore parse errors for non-image raw_message */ }
  return undefined;
}

function scrollToBottom(): void {
  messagesContainer.scrollTop = messagesContainer.scrollHeight;
}

// ===== 文件处理 =====
function handleFileSelect(): void {
  const files = Array.from(fileInput.files || []);
  processUploadedFiles(files);
  fileInput.value = '';
}

function handleFileDrop(e: DragEvent): void {
  const files = Array.from(e.dataTransfer?.files || []);
  processUploadedFiles(files);
}

async function processUploadedFiles(files: File[]): Promise<void> {
  for (const file of files) {
    if (isImageFile(file)) {
      // 图片：压缩并本地缓存（随消息一起发送到后端）
      try {
        showStatus('压缩图片中...');
        const compressed = await compressImage(file);
        const thumbnail = await generateThumbnail(compressed.base64, 240, 0.7);
        const imageId = generateImageId();

        // 本地缓存（base64 + thumbnail），发送消息时一起发出
        uploadedImages.push({
          imageId,
          thumbnail,
          base64: compressed.base64,
          width: compressed.width,
          height: compressed.height,
          format: compressed.format,
        });

        console.log(`[App] 📷 图片已压缩: ${imageId} (${compressed.width}x${compressed.height}, ${compressed.format})`);
      } catch (e) {
        console.error('[App] 图片处理失败:', e);
        showStatus('图片处理失败，请重试');
        uploadedFiles.push(file);
      }
    } else {
      uploadedFiles.push(file);
    }
  }

  hideStatus();
  renderUploadedFiles();
}

function renderUploadedFiles(): void {
  uploadFilesContainer.innerHTML = '';

  // 图片预览
  uploadedImages.forEach((img, index) => {
    const div = document.createElement('div');
    div.className = 'upload-file upload-image-preview';
    div.innerHTML = `
      <span class="upload-thumb" style="background-image:url(data:image/${img.format};base64,${img.thumbnail})"></span>
      <span class="upload-image-size">${img.width}×${img.height}</span>
      <span class="remove-file" data-image-index="${index}">
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" style="width:14px;height:14px"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
      </span>
    `;
    uploadFilesContainer.appendChild(div);
  });

  // 普通文件
  uploadedFiles.forEach((file, index) => {
    const div = document.createElement('div');
    div.className = 'upload-file';
    div.innerHTML = `
      <span><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="width:14px;height:14px;vertical-align:middle"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/><polyline points="10 9 9 9 8 9"/></svg></span>
      <span>${file.name}</span>
      <span class="remove-file" data-index="${index}">
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" style="width:14px;height:14px"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
      </span>
    `;
    uploadFilesContainer.appendChild(div);
  });

  // 绑定删除事件 — 图片
  uploadFilesContainer.querySelectorAll('.remove-file[data-image-index]').forEach(btn => {
    btn.addEventListener('click', () => {
      const idx = parseInt((btn as HTMLElement).dataset.imageIndex || '0');
      uploadedImages.splice(idx, 1);
      renderUploadedFiles();
    });
  });

  // 绑定删除事件 — 文件
  uploadFilesContainer.querySelectorAll('.remove-file[data-index]').forEach(btn => {
    btn.addEventListener('click', () => {
      const idx = parseInt((btn as HTMLElement).dataset.index || '0');
      uploadedFiles.splice(idx, 1);
      renderUploadedFiles();
    });
  });
}

// ===== 启动 =====
registerMessageHandlers();
init();