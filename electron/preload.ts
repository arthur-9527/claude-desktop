import { contextBridge, ipcRenderer } from 'electron';

// 暴露安全的 API 给渲染进程
contextBridge.exposeInMainWorld('electronAPI', {
  // 获取配置
  getConfig: () => ipcRenderer.invoke('get-config'),
  
  // 设置配置
  setConfig: (config: any) => ipcRenderer.invoke('set-config', config),
  
  // 切换窗口显示
  toggleWindow: () => ipcRenderer.invoke('toggle-window'),

  // HTML 弹窗（独立窗口）
  openHtmlPopup: (html: string) => ipcRenderer.invoke('open-html-popup', html),
  closeHtmlPopup: () => ipcRenderer.invoke('close-html-popup'),
});
