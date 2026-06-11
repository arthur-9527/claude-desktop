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

  // 用系统浏览器打开外部链接
  openExternal: (url: string) => ipcRenderer.invoke('open-external', url),

  // 图片预览弹窗（独立窗口）
  openImagePopup: (args: { base64: string; format: string; width: number; height: number }) =>
    ipcRenderer.invoke('open-image-popup', args),
  closeImagePopup: () => ipcRenderer.invoke('close-image-popup'),

  // ===== 桌面控制 API =====

  // 截图
  desktopScreenshot: (args?: { quality?: number; maxWidth?: number; maxHeight?: number }) =>
    ipcRenderer.invoke('desktop:screenshot', args),

  // 屏幕信息
  desktopScreenInfo: () => ipcRenderer.invoke('desktop:screen:info'),

  // 鼠标移动 (归一化坐标 0-1000)
  desktopMouseMove: (args: { x: number; y: number }) =>
    ipcRenderer.invoke('desktop:mouse:move', args),

  // 鼠标拖拽 (归一化坐标 0-1000)
  desktopMouseDrag: (args: { x: number; y: number }) =>
    ipcRenderer.invoke('desktop:mouse:drag', args),

  // 鼠标滚轮
  desktopMouseScroll: (args: { direction: string; amount?: number }) =>
    ipcRenderer.invoke('desktop:mouse:scroll', args),

  // 鼠标左键点击 (可选坐标)
  desktopMouseLeftClick: (args?: { x?: number; y?: number }) =>
    ipcRenderer.invoke('desktop:mouse:leftClick', args),

  // 鼠标右键点击 (可选坐标)
  desktopMouseRightClick: (args?: { x?: number; y?: number }) =>
    ipcRenderer.invoke('desktop:mouse:rightClick', args),

  // 鼠标双击 (可选坐标)
  desktopMouseDoubleClick: (args?: { x?: number; y?: number }) =>
    ipcRenderer.invoke('desktop:mouse:doubleClick', args),

  // 鼠标按下左键 (拖拽开始)
  desktopMousePressLeft: () => ipcRenderer.invoke('desktop:mouse:pressLeft'),

  // 鼠标释放左键 (拖拽结束)
  desktopMouseReleaseLeft: () => ipcRenderer.invoke('desktop:mouse:releaseLeft'),

  // 鼠标位置查询
  desktopMousePosition: () => ipcRenderer.invoke('desktop:mouse:position'),

  // 键盘输入文本
  desktopKeyboardType: (args: { text: string }) =>
    ipcRenderer.invoke('desktop:keyboard:type', args),

  // 键盘快捷键
  desktopKeyboardHotkey: (args: { keys: string[] }) =>
    ipcRenderer.invoke('desktop:keyboard:hotkey', args),

  // 键盘按下
  desktopKeyboardPress: (args: { key: string }) =>
    ipcRenderer.invoke('desktop:keyboard:press', args),

  // 键盘释放
  desktopKeyboardRelease: (args: { key: string }) =>
    ipcRenderer.invoke('desktop:keyboard:release', args),
});