/**
 * 系统托盘
 *
 * 托盘图标、右键菜单、Alt+L 快捷键注册。
 */

import { Tray, Menu, globalShortcut, nativeImage, shell, app } from 'electron';
import * as path from 'path';
import { loadConfig, saveConfig, setOpenAtLogin, getSettingsPath } from './config';
import { getMainWindow, toggleWindow } from './window';

let tray: Tray | null = null;

export function getTray(): Tray | null {
  return tray;
}

export function createTray(): void {
  const trayIconPath = app.isPackaged
    ? path.join(process.resourcesPath, 'assets', 'icons', 'tray-icon.ico')
    : path.join(__dirname, '..', 'assets', 'icons', 'tray-icon.ico');
  const icon = nativeImage.createFromPath(trayIconPath);
  if (icon.isEmpty()) {
    console.warn('[Main] Tray icon not found at:', trayIconPath);
  }

  tray = new Tray(icon);
  updateTrayMenu();
  tray.setToolTip('AI 侧边栏助手');
  tray.on('click', () => toggleWindow());
}

export function updateTrayMenu(): void {
  const config = loadConfig();

  const contextMenu = Menu.buildFromTemplate([
    {
      label: '显示/隐藏 (Alt+L)',
      click: () => toggleWindow(),
    },
    { type: 'separator' },
    {
      label: '📝 编辑配置',
      click: () => {
        const settingsPath = getSettingsPath();
        console.log('[Main] 打开配置文件:', settingsPath);
        shell.openPath(settingsPath).then((err) => {
          if (err) {
            console.error('[Main] 打开配置文件失败:', err);
          }
        });
      },
    },
    { type: 'separator' },
    {
      label: config.openAtLogin ? '[x] 开机自启动' : '[ ] 开机自启动',
      click: () => {
        const newConfig = loadConfig();
        newConfig.openAtLogin = !newConfig.openAtLogin;
        saveConfig(newConfig);
        setOpenAtLogin(newConfig.openAtLogin);
        updateTrayMenu();
      },
    },
    { type: 'separator' },
    {
      label: config.alwaysOnTop ? '[x] 窗口置顶' : '[ ] 窗口置顶',
      click: () => {
        const newConfig = loadConfig();
        newConfig.alwaysOnTop = !newConfig.alwaysOnTop;
        saveConfig(newConfig);
        const mainWindow = getMainWindow();
        if (mainWindow) {
          mainWindow.setAlwaysOnTop(newConfig.alwaysOnTop);
        }
        updateTrayMenu();
      },
    },
    { type: 'separator' },
    {
      label: '🔄 重启',
      click: () => {
        app.relaunch();
        (app as any).isQuitting = true;
        app.quit();
      },
    },
    { type: 'separator' },
    {
      label: '退出',
      click: () => {
        (app as any).isQuitting = true;
        app.quit();
      },
    },
  ]);

  tray?.setContextMenu(contextMenu);
}

export function registerShortcut(): void {
  const ret = globalShortcut.register('Alt+L', () => {
    toggleWindow();
  });

  if (!ret) {
    console.error('全局快捷键 Alt+L 注册失败');
  }
}
