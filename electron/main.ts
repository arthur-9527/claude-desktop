import { app, BrowserWindow, Tray, Menu, globalShortcut, nativeImage, ipcMain, screen } from 'electron';
import * as path from 'path';
import * as fs from 'fs';

let mainWindow: BrowserWindow | null = null;
let tray: Tray | null = null;
let configPath: string = '';

// 获取配置文件路径（需要在 app ready 后调用）
function getConfigPath(): string {
  if (!configPath) {
    configPath = path.join(app.getPath('userData'), 'config.json');
  }
  return configPath;
}

// 默认配置
const defaultConfig = {
  openAtLogin: false,
};

// 读取配置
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

// 保存配置
function saveConfig(config: any): void {
  try {
    fs.writeFileSync(getConfigPath(), JSON.stringify(config, null, 2));
  } catch (e) {
    console.error('保存配置失败:', e);
  }
}

// 设置开机自启动
function setOpenAtLogin(enabled: boolean): void {
  app.setLoginItemSettings({
    openAtLogin: enabled,
    openAsHidden: true,
  });
}

function createWindow(): void {
  const { width: screenWidth, height: screenHeight } = screen.getPrimaryDisplay().workAreaSize;
  const sidebarWidth = 420;
  
  mainWindow = new BrowserWindow({
    width: sidebarWidth,
    height: screenHeight,
    x: screenWidth - sidebarWidth,
    y: 0,
    frame: false,
    transparent: true,
    alwaysOnTop: false,
    resizable: false,
    skipTaskbar: false,
    webPreferences: {
      nodeIntegration: false,
      contextIsolation: true,
      preload: path.join(__dirname, 'preload.js'),
    },
  });

  // 开发模式：加载 Vite 开发服务器
  const isDev = !app.isPackaged && process.env.NODE_ENV !== 'production';

  if (isDev) {
    mainWindow.loadURL('http://localhost:5173');
  } else {
    // 生产模式：加载打包后的文件
    const indexPath = path.join(__dirname, '../dist/index.html');
    mainWindow.loadFile(indexPath);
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
  // 创建托盘图标
  const icon = nativeImage.createFromDataURL('data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAAABHNCSVQICAgIfAhkiAAAAAlwSFlzAAAAdgAAAHYBTnsmCAAAABl0RVh0U29mdHdhcmUAd3d3Lmlua3NjYXBlLm9yZ5vuPBoAAACtSURBVDiNpZMxCsJAEEXfJoWFrkDwBHoCj+IJPIWtN/AWeANv4w18AwfgyS9QaGJjY5PYRRFCKhUy0Lz5G9zFu7PrsvMGDMEWYAFSAGLb5QpIKeACVHAaOQEtoBJsAtRwBtSBDdAPzjcQdWAWJIEG0AI64K06iZgHG3ANOALV4BSsgXNQC06BLaAFdKADtIBVfANXwCMwBdbACNgtA/+xBf2wHj9gDn8h1wKYAGdAu7kGPlHPhu8MOPUPfRwDzjdGdnMzAQAAAAASUVORK5CYII=');
  
  tray = new Tray(icon);
  
  updateTrayMenu();
  
  tray.setToolTip('AI 侧边栏助手');
  
  // 点击托盘图标也可以切换显示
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
  // 注册全局快捷键 Alt+L
  const ret = globalShortcut.register('Alt+L', () => {
    toggleWindow();
  });

  if (!ret) {
    console.error('全局快捷键 Alt+L 注册失败');
  }
}

// 设置 IPC 处理
function setupIpcHandlers(): void {
  ipcMain.handle('get-config', () => {
    return loadConfig();
  });

  ipcMain.handle('set-config', (_event, config: any) => {
    const currentConfig = loadConfig();
    const newConfig = { ...currentConfig, ...config };
    saveConfig(newConfig);
    
    // 更新开机自启动设置
    if (config.openAtLogin !== undefined) {
      setOpenAtLogin(config.openAtLogin);
    }
    
    return newConfig;
  });

  ipcMain.handle('toggle-window', () => {
    toggleWindow();
  });
}

app.whenReady().then(() => {
  // 设置 IPC 处理
  setupIpcHandlers();
  
  // 应用启动时同步开机自启动设置
  const config = loadConfig();
  if (config.openAtLogin) {
    setOpenAtLogin(true);
  }
  
  createWindow();
  createTray();
  registerShortcut();
});

app.on('window-all-closed', () => {
  // 不退出应用，保持托盘运行
});

app.on('will-quit', () => {
  // 注销所有快捷键
  globalShortcut.unregisterAll();
});

app.on('activate', () => {
  if (BrowserWindow.getAllWindows().length === 0) {
    createWindow();
  }
});