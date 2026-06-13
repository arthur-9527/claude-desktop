/**
 * 窗口管理
 *
 * BrowserWindow 创建、显示/隐藏切换。
 */

import * as path from 'path';
import { BrowserWindow, screen, app } from 'electron';
import { loadConfig } from './config';
import { BACKEND_WS_URL } from './backend';

let mainWindow: BrowserWindow | null = null;

export function getMainWindow(): BrowserWindow | null {
  return mainWindow;
}

export function createWindow(): void {
  const { width: screenWidth, height: screenHeight } = screen.getPrimaryDisplay().workAreaSize;
  const sidebarWidth = 420;

  const config = loadConfig();
  const appIconPath = path.join(__dirname, '..', 'assets', 'icons', 'icon.ico');

  mainWindow = new BrowserWindow({
    width: sidebarWidth,
    height: screenHeight,
    x: screenWidth - sidebarWidth,
    y: 0,
    frame: false,
    transparent: true,
    icon: appIconPath,
    alwaysOnTop: config.alwaysOnTop ?? false,
    resizable: false,
    skipTaskbar: false,
    webPreferences: {
      nodeIntegration: false,
      contextIsolation: true,
      preload: path.join(__dirname, 'preload.js'),
    },
  });

  const isDev = !app.isPackaged && process.env.NODE_ENV !== 'production';
  const wsParam = `?ws=${encodeURIComponent(BACKEND_WS_URL)}`;

  if (isDev) {
    mainWindow.loadURL(`http://localhost:5173${wsParam}`);
  } else {
    const indexPath = path.join(__dirname, '../dist/index.html');
    mainWindow.loadFile(indexPath, { search: wsParam.slice(1) });
  }

  mainWindow.on('close', (event) => {
    if (!(app as any).isQuitting) {
      event.preventDefault();
      mainWindow?.hide();
    }
  });
}

export function toggleWindow(): void {
  if (mainWindow) {
    if (mainWindow.isVisible()) {
      mainWindow.hide();
    } else {
      mainWindow.show();
      mainWindow.focus();
    }
  }
}
