import { app, BrowserWindow, Tray, Menu, globalShortcut, nativeImage, ipcMain, screen } from 'electron';
import * as path from 'path';
import * as fs from 'fs';
import { spawn, ChildProcess } from 'child_process';
import http from 'http';

let mainWindow: BrowserWindow | null = null;
let tray: Tray | null = null;
let htmlPopupWindow: BrowserWindow | null = null;
let configPath: string = '';

// ===== 后端管理 =====

let backendProcess: ChildProcess | null = null;

// 后端配置
const BACKEND_HOST = '127.0.0.1';
const BACKEND_PORT = 8765;
const BACKEND_HEALTH_URL = `http://${BACKEND_HOST}:${BACKEND_PORT}/health`;
const BACKEND_WS_URL = `ws://${BACKEND_HOST}:${BACKEND_PORT}`;

/**
 * 检测 Python 解释器
 * 优先级: backend/.venv > conda > 系统 python
 */
function findPython(): { cmd: string; args: string[]; cwd: string } {
  const projectDir = path.join(__dirname, '..');  // D:\claude-desktop
  const backendDir = path.join(projectDir, 'backend');
  // 使用 python -m backend.main 以支持相对导入
  const moduleArgs = ['-m', 'backend.main'];

  // 1. venv - .venv (Windows)
  const venvPythonWin1 = path.join(backendDir, '.venv', 'Scripts', 'python.exe');
  if (process.platform === 'win32' && fs.existsSync(venvPythonWin1)) {
    console.log(`[Main] Using venv python: ${venvPythonWin1}`);
    return { cmd: venvPythonWin1, args: moduleArgs, cwd: projectDir };
  }

  // 2. venv - venv (Windows)
  const venvPythonWin2 = path.join(backendDir, 'venv', 'Scripts', 'python.exe');
  if (process.platform === 'win32' && fs.existsSync(venvPythonWin2)) {
    console.log(`[Main] Using venv python: ${venvPythonWin2}`);
    return { cmd: venvPythonWin2, args: moduleArgs, cwd: projectDir };
  }

  // 3. venv - .venv (Unix)
  const venvPythonUnix1 = path.join(backendDir, '.venv', 'bin', 'python');
  if (fs.existsSync(venvPythonUnix1)) {
    console.log(`[Main] Using venv python: ${venvPythonUnix1}`);
    return { cmd: venvPythonUnix1, args: moduleArgs, cwd: projectDir };
  }

  // 4. venv - venv (Unix)
  const venvPythonUnix2 = path.join(backendDir, 'venv', 'bin', 'python');
  if (fs.existsSync(venvPythonUnix2)) {
    console.log(`[Main] Using venv python: ${venvPythonUnix2}`);
    return { cmd: venvPythonUnix2, args: moduleArgs, cwd: projectDir };
  }

  // 3. conda (检测 CONDA_PREFIX 环境变量)
  const condaPrefix = process.env.CONDA_PREFIX;
  if (condaPrefix && fs.existsSync(condaPrefix)) {
    const condaPythonWin = path.join(condaPrefix, 'python.exe');
    const condaPythonUnix = path.join(condaPrefix, 'bin', 'python');
    if (process.platform === 'win32' && fs.existsSync(condaPythonWin)) {
      console.log(`[Main] Using conda python: ${condaPythonWin}`);
      return { cmd: condaPythonWin, args: moduleArgs, cwd: projectDir };
    }
    if (fs.existsSync(condaPythonUnix)) {
      console.log(`[Main] Using conda python: ${condaPythonUnix}`);
      return { cmd: condaPythonUnix, args: moduleArgs, cwd: projectDir };
    }
  }

  // 4. 系统 python
  const cmd = process.platform === 'win32' ? 'python' : 'python3';
  return { cmd, args: moduleArgs, cwd: projectDir };
}

function startBackend(): Promise<void> {
  return new Promise((resolve, reject) => {
    const { cmd, args, cwd } = findPython();
    console.log(`[Main] Starting backend: ${cmd} ${args.join(' ')} (cwd=${cwd})`);

    backendProcess = spawn(cmd, args, {
      cwd,
      env: { ...process.env },
      stdio: ['ignore', 'pipe', 'pipe'],
    });

    backendProcess.stdout?.on('data', (data) => {
      console.log(`[Backend] ${data.toString().trim()}`);
    });
    backendProcess.stderr?.on('data', (data) => {
      console.error(`[Backend ERR] ${data.toString().trim()}`);
    });
    backendProcess.on('error', (err) => {
      console.error(`[Main] Failed to start backend: ${err}`);
      reject(err);
    });
    backendProcess.on('exit', (code) => {
      console.log(`[Main] Backend exited with code ${code}`);
      backendProcess = null;
    });

    // 轮询健康检查
    const start = Date.now();
    const timeout = 30000; // 30s 超时
    const poll = setInterval(() => {
      http.get(BACKEND_HEALTH_URL, (res) => {
        if (res.statusCode === 200) {
          clearInterval(poll);
          console.log(`[Main] Backend ready in ${Date.now() - start}ms`);
          resolve();
        }
      }).on('error', () => {
        if (Date.now() - start > timeout) {
          clearInterval(poll);
          reject(new Error('Backend startup timeout'));
        }
      });
    }, 500);
  });
}

function stopBackend(): void {
  if (backendProcess && !backendProcess.killed) {
    console.log('[Main] Stopping backend...');
    try {
      backendProcess.kill();
    } catch (e) {
      console.error('[Main] Failed to kill backend:', e);
    }
    backendProcess = null;
  }
}

// ===== 配置管理 =====

function getConfigPath(): string {
  if (!configPath) {
    configPath = path.join(app.getPath('userData'), 'config.json');
  }
  return configPath;
}

const defaultConfig = {
  openAtLogin: false,
  alwaysOnTop: false,
};

function loadConfig(): any {
  try {
    const cfgPath = getConfigPath();
    if (fs.existsSync(cfgPath)) {
      const data = fs.readFileSync(cfgPath, 'utf-8');
      return { ...defaultConfig, ...JSON.parse(data) };
    }
  } catch (e) {
    console.error('读取配置失败:', e);
  }
  return { ...defaultConfig };
}

function saveConfig(config: any): void {
  try {
    fs.writeFileSync(getConfigPath(), JSON.stringify(config, null, 2));
  } catch (e) {
    console.error('保存配置失败:', e);
  }
}

function setOpenAtLogin(enabled: boolean): void {
  app.setLoginItemSettings({
    openAtLogin: enabled,
    openAsHidden: true,
  });
}

// ===== 窗口 =====

function createWindow(): void {
  const { width: screenWidth, height: screenHeight } = screen.getPrimaryDisplay().workAreaSize;
  const sidebarWidth = 420;

  const config = loadConfig();

  mainWindow = new BrowserWindow({
    width: sidebarWidth,
    height: screenHeight,
    x: screenWidth - sidebarWidth,
    y: 0,
    frame: false,
    transparent: true,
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

  // 透传 WS URL 给前端
  const wsParam = `?ws=${encodeURIComponent(BACKEND_WS_URL)}`;

  if (isDev) {
    mainWindow.loadURL(`http://localhost:5173${wsParam}`);
  } else {
    const indexPath = path.join(__dirname, '../dist/index.html');
    mainWindow.loadFile(indexPath, { search: wsParam.slice(1) });
  }

  // 关闭时隐藏而不是退出
  mainWindow.on('close', (event) => {
    if (!(app as any).isQuitting) {
      event.preventDefault();
      mainWindow?.hide();
    }
  });
}

function createTray(): void {
  const icon = nativeImage.createFromDataURL('data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAAABHNCSVQICAgIfAhkiAAAAAlwSFlzAAAAdgAAAHYBTnsmCAAAABl0RVh0U29mdHdhcmUAd3d3Lmlua3NjYXBlLm9yZ5vuPBoAAACtSURBVDiNpZMxCsJAEEXfJoWFrkDwBHoCj+IJPIWtN/AWeANv4w18AwfgyS9QaGJjY5PYRRFCKhUy0Lz5G9zFu7PrsvMGDMEWYAFSAGLb5QpIKeACVHAaOQEtoBJsAtRwBtSBDdAPzjcQdWAWJIEG0AI64K06iZgHG3ANOALV4BSsgXNQC06BLaAFdKADtIBVfANXwCMwBdbACNgtA/+xBf2wHj9gDn8h1wKYAGdAu7kGPlHPhu8MOPUPfRwDzjdGdnMzAQAAAAASUVORK5CYII=');

  tray = new Tray(icon);
  updateTrayMenu();
  tray.setToolTip('AI 侧边栏助手');
  tray.on('click', () => toggleWindow());
}

function updateTrayMenu(): void {
  const config = loadConfig();

  const contextMenu = Menu.buildFromTemplate([
    {
      label: '显示/隐藏 (Alt+L)',
      click: () => toggleWindow()
    },
    { type: 'separator' },
    {
      label: config.openAtLogin ? '☑ 开机自启动' : '☐ 开机自启动',
      click: () => {
        const newConfig = loadConfig();
        newConfig.openAtLogin = !newConfig.openAtLogin;
        saveConfig(newConfig);
        setOpenAtLogin(newConfig.openAtLogin);
        updateTrayMenu();
      }
    },
    { type: 'separator' },
    {
      label: config.alwaysOnTop ? '☑ 窗口置顶' : '☐ 窗口置顶',
      click: () => {
        const newConfig = loadConfig();
        newConfig.alwaysOnTop = !newConfig.alwaysOnTop;
        saveConfig(newConfig);
        if (mainWindow) {
          mainWindow.setAlwaysOnTop(newConfig.alwaysOnTop);
        }
        updateTrayMenu();
      }
    },
    { type: 'separator' },
    {
      label: '退出',
      click: () => {
        (app as any).isQuitting = true;
        app.quit();
      }
    },
  ]);

  tray?.setContextMenu(contextMenu);
}

function toggleWindow(): void {
  if (mainWindow) {
    if (mainWindow.isVisible()) {
      mainWindow.hide();
    } else {
      mainWindow.show();
      mainWindow.focus();
    }
  }
}

function registerShortcut(): void {
  const ret = globalShortcut.register('Alt+L', () => {
    toggleWindow();
  });

  if (!ret) {
    console.error('全局快捷键 Alt+L 注册失败');
  }
}

// ===== HTML 弹窗（独立窗口） =====

function openHtmlPopup(html: string): void {
  // 如果已有弹窗，关闭旧的
  if (htmlPopupWindow && !htmlPopupWindow.isDestroyed()) {
    htmlPopupWindow.close();
  }

  const { width: screenWidth, height: screenHeight } = screen.getPrimaryDisplay().workAreaSize;
  const popupWidth = 800;
  const popupHeight = 600;

  htmlPopupWindow = new BrowserWindow({
    width: popupWidth,
    height: popupHeight,
    x: Math.round((screenWidth - popupWidth) / 2),
    y: Math.round((screenHeight - popupHeight) / 2),
    frame: false,
    alwaysOnTop: true,
    resizable: true,
    skipTaskbar: false,
  });

  // 包裹 HTML：注入漂浮关闭按钮（frame: false 无原生标题栏）
  const wrappedHtml =
    '<!DOCTYPE html><html><head><meta charset="utf-8"><style>' +
    '#cb-popup-close{position:fixed;top:10px;right:10px;z-index:99999;' +
    'width:36px;height:36px;border:none;border-radius:10px;' +
    'background:rgba(0,0,0,0.45);color:#fff;font-size:16px;' +
    'cursor:pointer;display:flex;align-items:center;justify-content:center;' +
    'transition:background 0.15s;font-family:sans-serif;line-height:1;}' +
    '#cb-popup-close:hover{background:rgba(255,59,48,0.75);}' +
    '</style></head><body>' +
    '<button id="cb-popup-close" onclick="window.close()" title="关闭 (Esc)">✕</button>' +
    html +
    '</body></html>';

  htmlPopupWindow.loadURL(
    'data:text/html;charset=utf-8,' + encodeURIComponent(wrappedHtml)
  );

  htmlPopupWindow.on('closed', () => {
    htmlPopupWindow = null;
  });

  console.log('[Main] 📄 HTML 弹窗已打开，长度:', html.length);
}

function closeHtmlPopup(): void {
  if (htmlPopupWindow && !htmlPopupWindow.isDestroyed()) {
    htmlPopupWindow.close();
    htmlPopupWindow = null;
  }
}

// ===== IPC =====

function setupIpcHandlers(): void {
  ipcMain.handle('get-config', () => {
    return loadConfig();
  });

  ipcMain.handle('set-config', (_event, config: any) => {
    const currentConfig = loadConfig();
    const newConfig = { ...currentConfig, ...config };
    saveConfig(newConfig);

    if (config.openAtLogin !== undefined) {
      setOpenAtLogin(config.openAtLogin);
    }

    return newConfig;
  });

  ipcMain.handle('toggle-window', () => {
    toggleWindow();
  });

  ipcMain.handle('open-html-popup', (_event, html: string) => {
    openHtmlPopup(html);
  });

  ipcMain.handle('close-html-popup', () => {
    closeHtmlPopup();
  });

  ipcMain.handle('toggle-always-on-top', () => {
    const newConfig = loadConfig();
    newConfig.alwaysOnTop = !newConfig.alwaysOnTop;
    saveConfig(newConfig);
    if (mainWindow) {
      mainWindow.setAlwaysOnTop(newConfig.alwaysOnTop);
    }
    updateTrayMenu();
    return newConfig.alwaysOnTop;
  });
}

// ===== 启动 =====

app.whenReady().then(async () => {
  setupIpcHandlers();

  const config = loadConfig();
  if (config.openAtLogin) {
    setOpenAtLogin(true);
  }

  // 启动 Python 后端
  try {
    await startBackend();
  } catch (e) {
    console.error('[Main] Backend failed to start, continuing without it:', e);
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