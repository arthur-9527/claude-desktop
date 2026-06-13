/**
 * IPC 处理器注册
 *
 * 所有 Electron IPC handler 的注册（配置、窗口、弹窗、桌面控制）。
 */

import { ipcMain, desktopCapturer, screen, shell } from 'electron';
import { loadConfig, saveConfig, setOpenAtLogin } from './config';
import { toggleWindow, getMainWindow } from './window';
import { updateTrayMenu } from './tray';
import { openHtmlPopup, closeHtmlPopup, openImagePopup, closeImagePopup } from './popups';
import { normalizeToPhysical } from './desktop-utils';

// nut-js 桌面控制
const nutjs = require('@nut-tree-fork/nut-js');

export function setupIpcHandlers(): void {
  // ---- 配置相关 ----
  ipcMain.handle('get-config', () => loadConfig());

  ipcMain.handle('set-config', (_event, config: any) => {
    const currentConfig = loadConfig();
    const newConfig = { ...currentConfig, ...config };
    saveConfig(newConfig);
    if (config.openAtLogin !== undefined) {
      setOpenAtLogin(config.openAtLogin);
    }
    return newConfig;
  });

  ipcMain.handle('toggle-window', () => toggleWindow());

  // ---- 弹窗 ----
  ipcMain.handle('open-html-popup', (_event, html: string) => openHtmlPopup(html));
  ipcMain.handle('close-html-popup', () => closeHtmlPopup());

  ipcMain.handle('open-image-popup', (_event, args: { base64: string; format: string; width: number; height: number }) => {
    openImagePopup(args.base64, args.format, args.width, args.height);
  });
  ipcMain.handle('close-image-popup', () => closeImagePopup());

  // ---- 外部链接 ----
  ipcMain.handle('open-external', (_event, url: string) => shell.openExternal(url));

  // ---- 窗口置顶 ----
  ipcMain.handle('toggle-always-on-top', () => {
    const newConfig = loadConfig();
    newConfig.alwaysOnTop = !newConfig.alwaysOnTop;
    saveConfig(newConfig);
    const mainWindow = getMainWindow();
    if (mainWindow) {
      mainWindow.setAlwaysOnTop(newConfig.alwaysOnTop);
    }
    updateTrayMenu();
    return newConfig.alwaysOnTop;
  });

  // ===== 桌面控制 IPC Handlers =====

  // ---- 截图 ----
  ipcMain.handle('desktop:screenshot', async (_event, args: any) => {
    try {
      const { quality = 60, maxWidth = 1366, maxHeight = 768 } = args || {};
      const sources = await desktopCapturer.getSources({
        types: ['screen'],
        thumbnailSize: { width: maxWidth, height: maxHeight },
      });
      if (!sources || sources.length === 0) {
        return { success: false, error: '未找到屏幕源' };
      }
      const source = sources[0];
      const img = source.thumbnail;
      const size = img.getSize();
      let nativeImg = img;
      if (size.width > maxWidth || size.height > maxHeight) {
        nativeImg = img.resize({ width: maxWidth, height: maxHeight });
      }
      const jpegData = nativeImg.toJPEG(quality);
      const base64 = jpegData.toString('base64');
      return {
        success: true,
        data: {
          base64,
          width: nativeImg.getSize().width,
          height: nativeImg.getSize().height,
        },
      };
    } catch (error: any) {
      return { success: false, error: error.message || String(error) };
    }
  });

  // ---- 屏幕信息 ----
  ipcMain.handle('desktop:screen:info', async () => {
    try {
      const display = screen.getPrimaryDisplay();
      return {
        success: true,
        data: {
          width: display.size.width,
          height: display.size.height,
          scaleFactor: display.scaleFactor,
          workAreaWidth: display.workAreaSize.width,
          workAreaHeight: display.workAreaSize.height,
        },
      };
    } catch (error: any) {
      return { success: false, error: error.message || String(error) };
    }
  });

  // ---- 鼠标移动 ----
  ipcMain.handle('desktop:mouse:move', async (_event, args: any) => {
    try {
      const phys = normalizeToPhysical(args.x, args.y);
      await nutjs.mouse.setPosition({ x: phys.x, y: phys.y });
      return { success: true };
    } catch (error: any) {
      return { success: false, error: error.message || String(error) };
    }
  });

  // ---- 鼠标拖拽 ----
  ipcMain.handle('desktop:mouse:drag', async (_event, args: any) => {
    try {
      const phys = normalizeToPhysical(args.x, args.y);
      await nutjs.mouse.drag([{ x: phys.x, y: phys.y }]);
      return { success: true };
    } catch (error: any) {
      return { success: false, error: error.message || String(error) };
    }
  });

  // ---- 鼠标滚轮 ----
  ipcMain.handle('desktop:mouse:scroll', async (_event, args: any) => {
    try {
      const { direction, amount = 1 } = args;
      switch (direction) {
        case 'up': await nutjs.mouse.scrollUp(amount); break;
        case 'down': await nutjs.mouse.scrollDown(amount); break;
        case 'left': await nutjs.mouse.scrollLeft(amount); break;
        case 'right': await nutjs.mouse.scrollRight(amount); break;
        default: return { success: false, error: `不支持的滚动方向: ${direction}` };
      }
      return { success: true };
    } catch (error: any) {
      return { success: false, error: error.message || String(error) };
    }
  });

  // ---- 鼠标左键 ----
  ipcMain.handle('desktop:mouse:leftClick', async (_event, args: any) => {
    try {
      if (args && args.x !== undefined && args.y !== undefined) {
        const phys = normalizeToPhysical(args.x, args.y);
        await nutjs.mouse.setPosition({ x: phys.x, y: phys.y });
      }
      await nutjs.mouse.click(nutjs.Button.LEFT);
      return { success: true };
    } catch (error: any) {
      return { success: false, error: error.message || String(error) };
    }
  });

  // ---- 鼠标右键 ----
  ipcMain.handle('desktop:mouse:rightClick', async (_event, args: any) => {
    try {
      if (args && args.x !== undefined && args.y !== undefined) {
        const phys = normalizeToPhysical(args.x, args.y);
        await nutjs.mouse.setPosition({ x: phys.x, y: phys.y });
      }
      await nutjs.mouse.click(nutjs.Button.RIGHT);
      return { success: true };
    } catch (error: any) {
      return { success: false, error: error.message || String(error) };
    }
  });

  // ---- 鼠标双击 ----
  ipcMain.handle('desktop:mouse:doubleClick', async (_event, args: any) => {
    try {
      if (args && args.x !== undefined && args.y !== undefined) {
        const phys = normalizeToPhysical(args.x, args.y);
        await nutjs.mouse.setPosition({ x: phys.x, y: phys.y });
      }
      await nutjs.mouse.doubleClick(nutjs.Button.LEFT);
      return { success: true };
    } catch (error: any) {
      return { success: false, error: error.message || String(error) };
    }
  });

  // ---- 鼠标按下 ----
  ipcMain.handle('desktop:mouse:pressLeft', async () => {
    try {
      await nutjs.mouse.pressButton(nutjs.Button.LEFT);
      return { success: true };
    } catch (error: any) {
      return { success: false, error: error.message || String(error) };
    }
  });

  // ---- 鼠标释放 ----
  ipcMain.handle('desktop:mouse:releaseLeft', async () => {
    try {
      await nutjs.mouse.releaseButton(nutjs.Button.LEFT);
      return { success: true };
    } catch (error: any) {
      return { success: false, error: error.message || String(error) };
    }
  });

  // ---- 鼠标位置查询 ----
  ipcMain.handle('desktop:mouse:position', async () => {
    try {
      const point = await nutjs.mouse.getPosition();
      const display = screen.getPrimaryDisplay();
      const scaleFactor = display.scaleFactor;
      return {
        success: true,
        data: {
          x: Math.round(point.x / (display.size.width * scaleFactor) * 1000),
          y: Math.round(point.y / (display.size.height * scaleFactor) * 1000),
        },
      };
    } catch (error: any) {
      return { success: false, error: error.message || String(error) };
    }
  });

  // ---- 键盘输入文本 ----
  ipcMain.handle('desktop:keyboard:type', async (_event, args: any) => {
    try {
      await nutjs.keyboard.type(args.text);
      return { success: true };
    } catch (error: any) {
      return { success: false, error: error.message || String(error) };
    }
  });

  // ---- 键盘快捷键 ----
  ipcMain.handle('desktop:keyboard:hotkey', async (_event, args: any) => {
    try {
      const { keys } = args;
      if (!Array.isArray(keys) || keys.length === 0) {
        return { success: false, error: 'keys 参数必须是非空数组' };
      }
      for (const key of keys) {
        await nutjs.keyboard.pressKey(key);
      }
      await new Promise(resolve => setTimeout(resolve, 50));
      for (const key of [...keys].reverse()) {
        await nutjs.keyboard.releaseKey(key);
      }
      return { success: true };
    } catch (error: any) {
      return { success: false, error: error.message || String(error) };
    }
  });

  // ---- 键盘按下 ----
  ipcMain.handle('desktop:keyboard:press', async (_event, args: any) => {
    try {
      await nutjs.keyboard.pressKey(args.key);
      return { success: true };
    } catch (error: any) {
      return { success: false, error: error.message || String(error) };
    }
  });

  // ---- 键盘释放 ----
  ipcMain.handle('desktop:keyboard:release', async (_event, args: any) => {
    try {
      await nutjs.keyboard.releaseKey(args.key);
      return { success: true };
    } catch (error: any) {
      return { success: false, error: error.message || String(error) };
    }
  });
}
