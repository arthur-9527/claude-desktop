import { useEffect } from 'react';
import { wsClient } from '../ws-client';

/**
 * 桌面控制处理器 Hook
 *
 * 注册所有 desktop:* 消息的处理器，将 AI 的桌面控制请求
 * 转发给 Electron IPC，并将结果返回给后端。
 */
export function useDesktopControl() {
  useEffect(() => {
    /** 通用桌面请求处理函数 */
    async function handleDesktopRequest(
      data: Record<string, unknown>,
      fn: () => Promise<Record<string, unknown>>,
    ) {
      const requestId = data._requestId as string;
      try {
        const result = await fn();
        wsClient.send('desktop:response', { requestId, ...result });
      } catch (e: any) {
        wsClient.send('desktop:response', { requestId, success: false, error: e.message || String(e) });
      }
    }

    const dt = (fn: (...args: any[]) => Promise<any>, ...args: any[]) =>
      fn(...args).catch(() => ({ success: false, error: 'electronAPI 不可用' }));

    // 截图
    wsClient.on('desktop:screenshot', (d) =>
      handleDesktopRequest(d, () =>
        window.electronAPI?.desktopScreenshot?.({ quality: (d.quality as number) ?? 60, maxWidth: (d.maxWidth as number) ?? 1366, maxHeight: (d.maxHeight as number) ?? 768 })
        ?? Promise.resolve({ success: false, error: 'electronAPI 不可用' })));

    // 屏幕信息
    wsClient.on('desktop:screen:info', (d) =>
      handleDesktopRequest(d, () =>
        window.electronAPI?.desktopScreenInfo?.() ?? Promise.resolve({ success: false, error: 'electronAPI 不可用' })));

    // 鼠标操作
    wsClient.on('desktop:mouse:move', (d) =>
      handleDesktopRequest(d, () =>
        window.electronAPI?.desktopMouseMove?.({ x: (d.x as number) ?? 500, y: (d.y as number) ?? 500 }) ?? Promise.resolve({ success: false, error: 'electronAPI 不可用' })));

    wsClient.on('desktop:mouse:drag', (d) =>
      handleDesktopRequest(d, () =>
        window.electronAPI?.desktopMouseDrag?.({ x: (d.x as number) ?? 500, y: (d.y as number) ?? 500 }) ?? Promise.resolve({ success: false, error: 'electronAPI 不可用' })));

    wsClient.on('desktop:mouse:scroll', (d) =>
      handleDesktopRequest(d, () =>
        window.electronAPI?.desktopMouseScroll?.({ direction: (d.direction as string) ?? 'down', amount: (d.amount as number) ?? 1 }) ?? Promise.resolve({ success: false, error: 'electronAPI 不可用' })));

    wsClient.on('desktop:mouse:leftClick', (d) =>
      handleDesktopRequest(d, () =>
        window.electronAPI?.desktopMouseLeftClick?.(d.x !== undefined && d.y !== undefined ? { x: d.x as number, y: d.y as number } : undefined) ?? Promise.resolve({ success: false, error: 'electronAPI 不可用' })));

    wsClient.on('desktop:mouse:rightClick', (d) =>
      handleDesktopRequest(d, () =>
        window.electronAPI?.desktopMouseRightClick?.(d.x !== undefined && d.y !== undefined ? { x: d.x as number, y: d.y as number } : undefined) ?? Promise.resolve({ success: false, error: 'electronAPI 不可用' })));

    wsClient.on('desktop:mouse:doubleClick', (d) =>
      handleDesktopRequest(d, () =>
        window.electronAPI?.desktopMouseDoubleClick?.(d.x !== undefined && d.y !== undefined ? { x: d.x as number, y: d.y as number } : undefined) ?? Promise.resolve({ success: false, error: 'electronAPI 不可用' })));

    wsClient.on('desktop:mouse:pressLeft', (d) =>
      handleDesktopRequest(d, () =>
        window.electronAPI?.desktopMousePressLeft?.() ?? Promise.resolve({ success: false, error: 'electronAPI 不可用' })));

    wsClient.on('desktop:mouse:releaseLeft', (d) =>
      handleDesktopRequest(d, () =>
        window.electronAPI?.desktopMouseReleaseLeft?.() ?? Promise.resolve({ success: false, error: 'electronAPI 不可用' })));

    wsClient.on('desktop:mouse:position', (d) =>
      handleDesktopRequest(d, () =>
        window.electronAPI?.desktopMousePosition?.() ?? Promise.resolve({ success: false, error: 'electronAPI 不可用' })));

    // 键盘操作
    wsClient.on('desktop:keyboard:type', (d) =>
      handleDesktopRequest(d, () =>
        window.electronAPI?.desktopKeyboardType?.({ text: (d.text as string) ?? '' }) ?? Promise.resolve({ success: false, error: 'electronAPI 不可用' })));

    wsClient.on('desktop:keyboard:hotkey', (d) =>
      handleDesktopRequest(d, () =>
        window.electronAPI?.desktopKeyboardHotkey?.({ keys: (d.keys as string[]) ?? [] }) ?? Promise.resolve({ success: false, error: 'electronAPI 不可用' })));

    wsClient.on('desktop:keyboard:press', (d) =>
      handleDesktopRequest(d, () =>
        window.electronAPI?.desktopKeyboardPress?.({ key: (d.key as string) ?? '' }) ?? Promise.resolve({ success: false, error: 'electronAPI 不可用' })));

    wsClient.on('desktop:keyboard:release', (d) =>
      handleDesktopRequest(d, () =>
        window.electronAPI?.desktopKeyboardRelease?.({ key: (d.key as string) ?? '' }) ?? Promise.resolve({ success: false, error: 'electronAPI 不可用' })));

    // 清理
    const desktopTypes = [
      'desktop:screenshot', 'desktop:screen:info', 'desktop:mouse:move', 'desktop:mouse:drag',
      'desktop:mouse:scroll', 'desktop:mouse:leftClick', 'desktop:mouse:rightClick',
      'desktop:mouse:doubleClick', 'desktop:mouse:pressLeft', 'desktop:mouse:releaseLeft',
      'desktop:mouse:position', 'desktop:keyboard:type', 'desktop:keyboard:hotkey',
      'desktop:keyboard:press', 'desktop:keyboard:release',
    ];
    return () => {
      desktopTypes.forEach(t => wsClient.off(t));
    };
  }, []);
}