/**
 * Electron API 类型声明
 *
 * 声明通过 preload.ts 暴露到 window.electronAPI 的 IPC 接口。
 */

interface ElectronAPI {
  /** 切换窗口显示/隐藏 */
  toggleWindow?: () => void;
  /** 打开外部链接（系统默认浏览器） */
  openExternal?: (url: string) => void;
  /** 打开 HTML 弹窗 */
  openHtmlPopup?: (html: string) => void;
  /** 打开图片弹窗 */
  openImagePopup?: (data: { base64: string; format: string; width: number; height: number }) => void;
  /** 截取桌面屏幕 */
  desktopScreenshot?: (opts: { quality: number; maxWidth: number; maxHeight: number }) => Promise<Record<string, unknown>>;
  /** 获取屏幕信息 */
  desktopScreenInfo?: () => Promise<Record<string, unknown>>;
  /** 鼠标移动 */
  desktopMouseMove?: (opts: { x: number; y: number }) => Promise<Record<string, unknown>>;
  /** 鼠标拖拽 */
  desktopMouseDrag?: (opts: { x: number; y: number }) => Promise<Record<string, unknown>>;
  /** 鼠标滚轮 */
  desktopMouseScroll?: (opts: { direction: string; amount: number }) => Promise<Record<string, unknown>>;
  /** 鼠标左键 */
  desktopMouseLeftClick?: (opts?: { x: number; y: number }) => Promise<Record<string, unknown>>;
  /** 鼠标右键 */
  desktopMouseRightClick?: (opts?: { x: number; y: number }) => Promise<Record<string, unknown>>;
  /** 鼠标双击 */
  desktopMouseDoubleClick?: (opts?: { x: number; y: number }) => Promise<Record<string, unknown>>;
  /** 鼠标按下 */
  desktopMousePressLeft?: () => Promise<Record<string, unknown>>;
  /** 鼠标释放 */
  desktopMouseReleaseLeft?: () => Promise<Record<string, unknown>>;
  /** 鼠标位置 */
  desktopMousePosition?: () => Promise<Record<string, unknown>>;
  /** 键盘输入 */
  desktopKeyboardType?: (opts: { text: string }) => Promise<Record<string, unknown>>;
  /** 键盘快捷键 */
  desktopKeyboardHotkey?: (opts: { keys: string[] }) => Promise<Record<string, unknown>>;
  /** 键盘按下 */
  desktopKeyboardPress?: (opts: { key: string }) => Promise<Record<string, unknown>>;
  /** 键盘释放 */
  desktopKeyboardRelease?: (opts: { key: string }) => Promise<Record<string, unknown>>;
}

declare global {
  interface Window {
    electronAPI?: ElectronAPI;
  }
}

export {};