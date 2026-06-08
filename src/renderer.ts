// 类型声明
declare global {
  interface Window {
    electronAPI: {
      getConfig: () => Promise<any>;
      setConfig: (config: any) => Promise<any>;
      toggleWindow: () => Promise<void>;
    };
  }
}

// DOM 元素
const messagesContainer = document.getElementById('messages')!;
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

// 状态
let uploadedFiles: File[] = [];
let messages: Array<{ role: 'user' | 'assistant'; content: string; files?: string[] }> = [];

// 初始化
async function init() {
  // 设置事件监听
  setupEventListeners();
  
  // 加载保存的消息
  loadMessages();
}

// 设置事件监听
function setupEventListeners() {
  // 发送消息
  sendBtn.addEventListener('click', sendMessage);
  messageInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  });
  
  // 自动调整输入框高度
  messageInput.addEventListener('input', () => {
    messageInput.style.height = 'auto';
    messageInput.style.height = Math.min(messageInput.scrollHeight, 120) + 'px';
  });
  
  // 上传文件按钮
  uploadBtn.addEventListener('click', () => fileInput.click());
  fileInput.addEventListener('change', handleFileSelect);
  
  // 拖拽上传
  document.addEventListener('dragover', (e) => {
    e.preventDefault();
    dropZone.classList.add('active');
  });
  
  document.addEventListener('dragleave', (e) => {
    if (e.relatedTarget === null) {
      dropZone.classList.remove('active');
    }
  });
  
  document.addEventListener('drop', (e) => {
    e.preventDefault();
    dropZone.classList.remove('active');
    handleFileDrop(e);
  });
  
  // 设置面板
  settingsBtn.addEventListener('click', () => {
    settingsPanel.classList.add('open');
  });
  
  closeSettingsBtn.addEventListener('click', () => {
    settingsPanel.classList.remove('open');
  });
  
  // 最小化按钮
  minimizeBtn.addEventListener('click', () => {
    window.electronAPI.toggleWindow();
  });
}

// 发送消息
function sendMessage() {
  const content = messageInput.value.trim();
  if (!content && uploadedFiles.length === 0) return;
  
  // 移除欢迎消息
  const welcome = messagesContainer.querySelector('.welcome');
  if (welcome) welcome.remove();
  
  // 创建用户消息
  const fileNames = uploadedFiles.map(f => f.name);
  addMessage('user', content, fileNames);
  
  // 模拟 AI 回复（实际使用时替换为真实 API 调用）
  setTimeout(() => {
    addMessage('assistant', '收到你的消息！这是一个演示回复。实际使用时，这里会调用 AI API 进行响应。');
  }, 500);
  
  // 清空输入
  messageInput.value = '';
  messageInput.style.height = 'auto';
  uploadedFiles = [];
  renderUploadedFiles();
}

// 添加消息到界面
function addMessage(role: 'user' | 'assistant', content: string, files?: string[]) {
  const messageDiv = document.createElement('div');
  messageDiv.className = `message ${role}`;
  
  const avatar = document.createElement('div');
  avatar.className = 'message-avatar';
  avatar.textContent = role === 'user' ? '👤' : '🤖';
  
  const messageContent = document.createElement('div');
  messageContent.className = 'message-content';
  
  // 添加文件附件显示
  if (files && files.length > 0) {
    files.forEach(fileName => {
      const fileAttachment = document.createElement('div');
      fileAttachment.className = 'file-attachment';
      fileAttachment.innerHTML = `<span class="file-icon">📄</span><span>${fileName}</span>`;
      messageContent.appendChild(fileAttachment);
    });
  }
  
  // 添加文本内容
  if (content) {
    const textContent = document.createElement('div');
    textContent.textContent = content;
    messageContent.appendChild(textContent);
  }
  
  messageDiv.appendChild(avatar);
  messageDiv.appendChild(messageContent);
  messagesContainer.appendChild(messageDiv);
  
  // 滚动到底部
  messagesContainer.scrollTop = messagesContainer.scrollHeight;
  
  // 保存消息
  messages.push({ role, content, files });
  saveMessages();
}

// 处理文件选择
function handleFileSelect() {
  const files = Array.from(fileInput.files || []);
  addFiles(files);
  fileInput.value = '';
}

// 处理文件拖拽
function handleFileDrop(e: DragEvent) {
  const files = Array.from(e.dataTransfer?.files || []);
  addFiles(files);
}

// 添加文件
function addFiles(files: File[]) {
  uploadedFiles.push(...files);
  renderUploadedFiles();
}

// 渲染已上传文件列表
function renderUploadedFiles() {
  uploadFilesContainer.innerHTML = '';
  
  uploadedFiles.forEach((file, index) => {
    const fileDiv = document.createElement('div');
    fileDiv.className = 'upload-file';
    fileDiv.innerHTML = `
      <span>📄</span>
      <span>${file.name}</span>
      <span class="remove-file" data-index="${index}">✕</span>
    `;
    uploadFilesContainer.appendChild(fileDiv);
  });
  
  // 绑定删除事件
  uploadFilesContainer.querySelectorAll('.remove-file').forEach(btn => {
    btn.addEventListener('click', (e) => {
      const index = parseInt((e.target as HTMLElement).dataset.index || '0');
      uploadedFiles.splice(index, 1);
      renderUploadedFiles();
    });
  });
}

// 保存消息到 localStorage
function saveMessages() {
  try {
    localStorage.setItem('ai-chat-messages', JSON.stringify(messages));
  } catch (e) {
    console.error('保存消息失败:', e);
  }
}

// 加载消息
function loadMessages() {
  try {
    const saved = localStorage.getItem('ai-chat-messages');
    if (saved) {
      messages = JSON.parse(saved);
      // 渲染消息
      if (messages.length > 0) {
        const welcome = messagesContainer.querySelector('.welcome');
        if (welcome) welcome.remove();
        
        messages.forEach(msg => {
          addMessageToUI(msg.role, msg.content, msg.files);
        });
      }
    }
  } catch (e) {
    console.error('加载消息失败:', e);
  }
}

// 仅添加到 UI，不保存
function addMessageToUI(role: 'user' | 'assistant', content: string, files?: string[]) {
  const messageDiv = document.createElement('div');
  messageDiv.className = `message ${role}`;
  
  const avatar = document.createElement('div');
  avatar.className = 'message-avatar';
  avatar.textContent = role === 'user' ? '👤' : '🤖';
  
  const messageContent = document.createElement('div');
  messageContent.className = 'message-content';
  
  if (files && files.length > 0) {
    files.forEach(fileName => {
      const fileAttachment = document.createElement('div');
      fileAttachment.className = 'file-attachment';
      fileAttachment.innerHTML = `<span class="file-icon">📄</span><span>${fileName}</span>`;
      messageContent.appendChild(fileAttachment);
    });
  }
  
  if (content) {
    const textContent = document.createElement('div');
    textContent.textContent = content;
    messageContent.appendChild(textContent);
  }
  
  messageDiv.appendChild(avatar);
  messageDiv.appendChild(messageContent);
  messagesContainer.appendChild(messageDiv);
}

// 初始化应用
init();