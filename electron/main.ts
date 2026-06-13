/**
 * Electron 主进程入口
 *
 * 负责应用生命周期管理，具体实现委托给各模块。
 */

import { app, BrowserWindow, globalShortcut } from 'electron';
import { initLogging, log } from './logging';
import { loadConfig, setOpenAtLogin } from './config';
import { startBackend, stopBackend } from './backend';
import { createWindow } from './window';
import { createTray, registerShortcut } from './tray';
import { setupIpcHandlers } from './ipc-handlers';

// ===== 启动 =====

app.whenReady().then(async () => {
  initLogging();
  setupIpcHandlers();

  const config = loadConfig();
  if (config.openAtLogin) {
    setOpenAtLogin(true);
  }

  // 启动 Python 后端
  try {
    await startBackend();
  } catch (e) {
    log('ERROR', `[Main] Backend failed to start, continuing without it: ${e}`);
  }

  createWindow();
  createTray();
  registerShortcut();
});

app.on('window-all-closed', () => {
  // 不退出应用，保持托盘运行
});

app.on('will-quit', () => {
  globalShortcut.unregisterAll();
  stopBackend();
});

app.on('before-quit', () => {
  stopBackend();
});

app.on('activate', () => {
  if (BrowserWindow.getAllWindows().length === 0) {
    createWindow();
  }
});
