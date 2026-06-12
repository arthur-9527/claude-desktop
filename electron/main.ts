import { app, BrowserWindow, Tray, Menu, globalShortcut, nativeImage, ipcMain, screen, desktopCapturer, shell } from 'electron';
import * as path from 'path';
import * as fs from 'fs';
import { spawn, ChildProcess } from 'child_process';
import http from 'http';

// ===== 日志系统 =====
let logStream: fs.WriteStream | null = null;

function getLogDir(): string {
  // 使用 userData 目录存储日志（可写入的持久化目录）
  const logDir = path.join(app.getPath('userData'), 'logs');
  if (!fs.existsSync(logDir)) {
    fs.mkdirSync(logDir, { recursive: true });
  }
  return logDir;
}

function log(level: string, message: string, ...args: any[]): void {
  const ts = new Date().toISOString();
  const line = `[${ts}] [${level}] ${message}${args.length > 0 ? ' ' + args.map(a => typeof a === 'object' ? JSON.stringify(a) : String(a)).join(' ') : ''}`;
  
  // 控制台输出
  if (level === 'ERROR') {
    console.error(line);
  } else {
    console.log(line);
  }
  
  // 文件输出
  if (logStream) {
    logStream.write(line + '\n');
  }
}

function initLogging(): void {
  const logDir = getLogDir();
  const logFile = path.join(logDir, 'electron.log');
  logStream = fs.createWriteStream(logFile, { flags: 'a', encoding: 'utf-8' });
  
  log('INFO', '========== Electron 启动 ==========');
  log('INFO', `日志目录: ${logDir}`);
  log('INFO', `日志文件: ${logFile}`);
  log('INFO', `isPackaged: ${app.isPackaged}`);
  log('INFO', `resourcesPath: ${process.resourcesPath}`);
  log('INFO', `userData: ${app.getPath('userData')}`);
  log('INFO', `cwd: ${process.cwd()}`);
  log('INFO', `process.argv: ${JSON.stringify(process.argv)}`);
}

// nut-js 桌面控制
const nutjs = require('@nut-tree-fork/nut-js');

let mainWindow: BrowserWindow | null = null;
let tray: Tray | null = null;
let htmlPopupWindow: BrowserWindow | null = null;
let imagePopupWindow: BrowserWindow | null = null;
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
  // 1. 打包后：检测 resources/ai-backend/ai-backend.exe
  if (app.isPackaged) {
    const packagedBackend = path.join(process.resourcesPath, 'ai-backend', 'ai-backend.exe');
    if (fs.existsSync(packagedBackend)) {
      log('INFO', `[Main] Using packaged backend: ${packagedBackend}`);
      return { cmd: packagedBackend, args: [], cwd: path.dirname(packagedBackend) };
    }
    log('WARN', `[Main] Packaged backend not found at: ${packagedBackend}`);
  }

  const projectDir = path.join(__dirname, '..');  // D:\claude-desktop
  const backendDir = path.join(projectDir, 'backend');
  // 使用 python -m backend.main 以支持相对导入
  const moduleArgs = ['-m', 'backend.main'];

  // 2. venv - .venv (Windows)
  const venvPythonWin1 = path.join(backendDir, '.venv', 'Scripts', 'python.exe');
  if (process.platform === 'win32' && fs.existsSync(venvPythonWin1)) {
    log('INFO', `[Main] Using venv python: ${venvPythonWin1}`);
    return { cmd: venvPythonWin1, args: moduleArgs, cwd: projectDir };
  }

  // 2. venv - venv (Windows)
  const venvPythonWin2 = path.join(backendDir, 'venv', 'Scripts', 'python.exe');
  if (process.platform === 'win32' && fs.existsSync(venvPythonWin2)) {
    log('INFO', `[Main] Using venv python: ${venvPythonWin2}`);
    return { cmd: venvPythonWin2, args: moduleArgs, cwd: projectDir };
  }

  // 3. venv - .venv (Unix)
  const venvPythonUnix1 = path.join(backendDir, '.venv', 'bin', 'python');
  if (fs.existsSync(venvPythonUnix1)) {
    log('INFO', `[Main] Using venv python: ${venvPythonUnix1}`);
    return { cmd: venvPythonUnix1, args: moduleArgs, cwd: projectDir };
  }

  // 4. venv - venv (Unix)
  const venvPythonUnix2 = path.join(backendDir, 'venv', 'bin', 'python');
  if (fs.existsSync(venvPythonUnix2)) {
    log('INFO', `[Main] Using venv python: ${venvPythonUnix2}`);
    return { cmd: venvPythonUnix2, args: moduleArgs, cwd: projectDir };
  }

  // 3. conda (检测 CONDA_PREFIX 环境变量)
  const condaPrefix = process.env.CONDA_PREFIX;
  if (condaPrefix && fs.existsSync(condaPrefix)) {
    const condaPythonWin = path.join(condaPrefix, 'python.exe');
    const condaPythonUnix = path.join(condaPrefix, 'bin', 'python');
    if (process.platform === 'win32' && fs.existsSync(condaPythonWin)) {
      log('INFO', `[Main] Using conda python: ${condaPythonWin}`);
      return { cmd: condaPythonWin, args: moduleArgs, cwd: projectDir };
    }
    if (fs.existsSync(condaPythonUnix)) {
      log('INFO', `[Main] Using conda python: ${condaPythonUnix}`);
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
    log('INFO', `[Main] Starting backend: ${cmd} ${args.join(' ')} (cwd=${cwd})`);

    // 确定 CLAUDE_CONFIG_DIR（打包后指向 resources 下的 .claude 目录）
    const claudeConfigDir = app.isPackaged
      ? path.join(process.resourcesPath, '.claude')
      : path.join(cwd, 'backend', '.claude');

    log('INFO', `[Main] CLAUDE_CONFIG_DIR=${claudeConfigDir}`);
    log('INFO', `[Main] CLAUDE_CONFIG_DIR exists: ${fs.existsSync(claudeConfigDir)}`);

    backendProcess = spawn(cmd, args, {
      cwd,
      env: {
        ...process.env,
        CLAUDE_CONFIG_DIR: claudeConfigDir,
      },
      stdio: ['ignore', 'pipe', 'pipe'],
    });

    backendProcess.stdout?.on('data', (data) => {
      const text = data.toString().trim();
      log('INFO', `[Backend] ${text}`);
    });
    backendProcess.stderr?.on('data', (data) => {
      const text = data.toString().trim();
      log('ERROR', `[Backend ERR] ${text}`);
    });
    backendProcess.on('error', (err) => {
      log('ERROR', `[Main] Failed to start backend: ${err}`);
      reject(err);
    });
    backendProcess.on('exit', (code) => {
      log('INFO', `[Main] Backend exited with code ${code}`);
      backendProcess = null;
    });

    // 轮询健康检查
    const start = Date.now();
    const timeout = 30000; // 30s 超时
    const poll = setInterval(() => {
      http.get(BACKEND_HEALTH_URL, (res) => {
        if (res.statusCode === 200) {
          clearInterval(poll);
          log('INFO', `[Main] Backend ready in ${Date.now() - start}ms`);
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
  // 即使 backendProcess 为空，也要尝试清理可能残留的进程
  if (process.platform === 'win32') {
    // 1. 先尝试优雅终止（给后端时间自行清理 llama-server 等子进程）
    if (backendProcess && !backendProcess.killed) {
      log('INFO', '[Main] Stopping backend gracefully...');
      try {
        backendProcess.kill('SIGTERM');
      } catch (e) {
        log('ERROR', `[Main] Failed to send SIGTERM to backend: ${e}`);
      }
    }

    // 2. 等待最多 3 秒让后端自行清理 llama-server 等子进程
    if (backendProcess && backendProcess.exitCode === null) {
      const startTime = Date.now();
      const maxWait = 3000;
      // 同步轮询等待进程退出
      while (backendProcess && backendProcess.exitCode === null && Date.now() - startTime < maxWait) {
        // busy-wait is acceptable here since we're in shutdown
      }
    }

    // 3. 按进程名强制终止（不依赖进程树关系，更可靠）
    try {
      log('INFO', '[Main] Force killing ai-backend.exe...');
      spawn('taskkill', ['/F', '/IM', 'ai-backend.exe'], { detached: true });
    } catch (e) {
      log('ERROR', `[Main] Failed to kill ai-backend.exe: ${e}`);
    }

    try {
      log('INFO', '[Main] Force killing llama-server.exe...');
      spawn('taskkill', ['/F', '/IM', 'llama-server.exe'], { detached: true });
    } catch (e) {
      log('ERROR', `[Main] Failed to kill llama-server.exe: ${e}`);
    }

    // 4. 按 PID 强制杀死进程树（兜底）
    if (backendProcess) {
      const pid = backendProcess.pid;
      if (pid) {
        try {
          log('INFO', `[Main] Force killing process tree (PID: ${pid})...`);
          spawn('taskkill', ['/pid', String(pid), '/f', '/t'], { detached: true });
        } catch (e) {
          log('ERROR', `[Main] Failed to kill process tree: ${e}`);
        }
      }
    }

    backendProcess = null;
  } else {
    // Unix/Linux
    if (backendProcess && !backendProcess.killed) {
      log('INFO', '[Main] Stopping backend...');
      try {
        backendProcess.kill('SIGTERM');
      } catch (e) {
        log('ERROR', `[Main] Failed to kill backend: ${e}`);
      }
      backendProcess = null;
    }
  }
}

// ===== 配置管理 =====

function getConfigPath(): string {
  if (!configPath) {
    configPath = path.join(app.getPath('userData'), 'config.json');
  }
  return configPath;
}

/** 获取 settings.json 路径（兼容开发环境和打包后环境） */
function getSettingsPath(): string {
  // 打包后: resources/.claude/settings.json
  // 开发: 项目根/backend/.claude/settings.json
  const projectRoot = app.isPackaged
    ? process.resourcesPath
    : path.join(__dirname, '..');
  return path.join(projectRoot, '.claude', 'settings.json');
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

  // 窗口任务栏图标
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
  // 加载托盘图标 ICO 文件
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

function updateTrayMenu(): void {
  const config = loadConfig();

  const contextMenu = Menu.buildFromTemplate([
    {
      label: '显示/隐藏 (Alt+L)',
      click: () => toggleWindow()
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
      }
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
      }
    },
    { type: 'separator' },
    {
      label: config.alwaysOnTop ? '[x] 窗口置顶' : '[ ] 窗口置顶',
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
      label: '🔄 重启',
      click: () => {
        app.relaunch();
        (app as any).isQuitting = true;
        app.quit();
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

  // 拦截窗口内导航：外部链接用系统浏览器打开
  htmlPopupWindow.webContents.on('will-navigate', (event, url) => {
    event.preventDefault();
    if (url.startsWith('data:')) return; // 初始加载
    shell.openExternal(url).catch((err) =>
      console.error('[Main] 打开外部链接失败:', err)
    );
  });

  // 处理 target="_blank" 链接：打开系统浏览器
  htmlPopupWindow.webContents.setWindowOpenHandler(({ url }) => {
    shell.openExternal(url).catch((err) =>
      console.error('[Main] 打开外部链接失败:', err)
    );
    return { action: 'deny' };
  });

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

// ===== 图片预览弹窗（独立窗口） =====

function openImagePopup(base64: string, format: string, width: number, height: number): void {
  if (imagePopupWindow && !imagePopupWindow.isDestroyed()) {
    imagePopupWindow.close();
  }

  const { width: screenWidth, height: screenHeight } = screen.getPrimaryDisplay().workAreaSize;
  const maxW = Math.min(screenWidth * 0.9, width || 1920);
  const maxH = Math.min(screenHeight * 0.85, height || 1080);

  imagePopupWindow = new BrowserWindow({
    width: Math.round(maxW),
    height: Math.round(maxH),
    x: Math.round((screenWidth - maxW) / 2),
    y: Math.round((screenHeight - maxH) / 2),
    frame: false,
    alwaysOnTop: true,
    resizable: true,
    skipTaskbar: false,
  });

  const sizeInfo = (width > 0 && height > 0) ? `${width} × ${height}` : '';
  const imgHtml = `
    <!DOCTYPE html>
    <html><head><meta charset="utf-8">
    <style>
      *{margin:0;padding:0;box-sizing:border-box;}
      html,body{width:100%;height:100%;overflow:hidden;background:rgba(0,0,0,0.92);display:flex;align-items:center;justify-content:center;}
      #ip-close{position:fixed;top:12px;right:12px;z-index:99999;width:36px;height:36px;border:none;border-radius:10px;
        background:rgba(255,255,255,0.15);color:#fff;font-size:16px;cursor:pointer;
        display:flex;align-items:center;justify-content:center;
        transition:background 0.15s;font-family:sans-serif;line-height:1;}
      #ip-close:hover{background:rgba(255,59,48,0.65);}
      #ip-img{max-width:95%;max-height:92%;border-radius:10px;box-shadow:0 8px 40px rgba(0,0,0,0.5);object-fit:contain;}
      #ip-info{position:fixed;bottom:16px;left:50%;transform:translateX(-50%);padding:4px 12px;
        background:rgba(0,0,0,0.5);border-radius:12px;color:rgba(255,255,255,0.55);font-size:11px;letter-spacing:0.3px;font-family:sans-serif;}
    </style></head><body>
    <button id="ip-close" onclick="window.close()" title="关闭 (Esc)">✕</button>
    ${sizeInfo ? '<div id="ip-info">' + sizeInfo + '</div>' : ''}
    <img id="ip-img" src="data:image/${format};base64,${base64}" alt="图片预览" />
    </body></html>
  `;

  imagePopupWindow.loadURL(
    'data:text/html;charset=utf-8,' + encodeURIComponent(imgHtml)
  );

  imagePopupWindow.on('closed', () => {
    imagePopupWindow = null;
  });

  console.log(`[Main] 🖼️ 图片弹窗已打开: ${width}x${height} ${format}`);
}

function closeImagePopup(): void {
  if (imagePopupWindow && !imagePopupWindow.isDestroyed()) {
    imagePopupWindow.close();
    imagePopupWindow = null;
  }
}

// ===== 桌面控制工具函数 =====

function normalizeToPhysical(normX: number, normY: number): { x: number; y: number } {
  const { width, height } = screen.getPrimaryDisplay().size;
  const scaleFactor = screen.getPrimaryDisplay().scaleFactor;
  return {
    x: Math.round(width * scaleFactor * (normX / 1000)),
    y: Math.round(height * scaleFactor * (normY / 1000)),
  };
}

// ===== IPC =====

function setupIpcHandlers(): void {
  // ---- 原有配置相关 ----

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

  ipcMain.handle('open-image-popup', (_event, args: { base64: string; format: string; width: number; height: number }) => {
    openImagePopup(args.base64, args.format, args.width, args.height);
  });

  ipcMain.handle('close-image-popup', () => {
    closeImagePopup();
  });

  ipcMain.handle('open-external', (_event, url: string) => {
    return shell.openExternal(url);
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

      // 转换为 JPEG base64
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
          base64: base64,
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
      const { x, y } = args;
      const phys = normalizeToPhysical(x, y);
      await nutjs.mouse.setPosition({ x: phys.x, y: phys.y });
      return { success: true };
    } catch (error: any) {
      return { success: false, error: error.message || String(error) };
    }
  });

  // ---- 鼠标拖拽 ----
  ipcMain.handle('desktop:mouse:drag', async (_event, args: any) => {
    try {
      const { x, y } = args;
      const phys = normalizeToPhysical(x, y);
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
        case 'up':
          await nutjs.mouse.scrollUp(amount);
          break;
        case 'down':
          await nutjs.mouse.scrollDown(amount);
          break;
        case 'left':
          await nutjs.mouse.scrollLeft(amount);
          break;
        case 'right':
          await nutjs.mouse.scrollRight(amount);
          break;
        default:
          return { success: false, error: `不支持的滚动方向: ${direction}` };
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
      // 转换为归一化坐标 (0-1000)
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
      const { text } = args;
      await nutjs.keyboard.type(text);
      return { success: true };
    } catch (error: any) {
      return { success: false, error: error.message || String(error) };
    }
  });

  // ---- 键盘快捷键 ----
  ipcMain.handle('desktop:keyboard:hotkey', async (_event, args: any) => {
    try {
      const { keys } = args; // e.g. ["ControlLeft", "C"]
      if (!Array.isArray(keys) || keys.length === 0) {
        return { success: false, error: 'keys 参数必须是非空数组' };
      }

      // 按下所有键
      for (const key of keys) {
        await nutjs.keyboard.pressKey(key);
      }
      // 短暂延迟
      await new Promise(resolve => setTimeout(resolve, 50));
      // 逆序释放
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
      const { key } = args;
      await nutjs.keyboard.pressKey(key);
      return { success: true };
    } catch (error: any) {
      return { success: false, error: error.message || String(error) };
    }
  });

  // ---- 键盘释放 ----
  ipcMain.handle('desktop:keyboard:release', async (_event, args: any) => {
    try {
      const { key } = args;
      await nutjs.keyboard.releaseKey(key);
      return { success: true };
    } catch (error: any) {
      return { success: false, error: error.message || String(error) };
    }
  });
}

// ===== 启动 =====

app.whenReady().then(async () => {
  // 初始化日志系统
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