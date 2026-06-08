const { app, BrowserWindow, Tray, Menu, globalShortcut, nativeImage } = require('electron');
const path = require('path');

let mainWindow: any = null;
let tray: any = null;

function createWindow(): void {
  mainWindow = new BrowserWindow({
    width: 180,
    height: 80,
    frame: false,
    transparent: true,
    alwaysOnTop: true,
    resizable: false,
    skipTaskbar: true,
    webPreferences: {
      nodeIntegration: false,
      contextIsolation: true,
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
  mainWindow.on('close', (event: any) => {
    if (!app.isQuitting) {
      event.preventDefault();
      mainWindow.hide();
    }
  });
}

function createTray(): void {
  // 创建一个简单的托盘图标 (16x16 像素)
  const icon = nativeImage.createEmpty();
  // 使用默认图标或创建简单的图标
  tray = new Tray(icon.isEmpty() ? nativeImage.createFromDataURL('data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAAABHNCSVQICAgIfAhkiAAAAAlwSFlzAAAAdgAAAHYBTnsmCAAAABl0RVh0U29mdHdhcmUAd3d3Lmlua3NjYXBlLm9yZ5vuPBoAAADlSURBVDiNpZMxCsJAEEXfJoWFnkDwBHoCj+IJPIWtN/AWeANv4w18AwfgyS9QaGJjY5PYxRKFVCpkoezN/uCu8+7s7LrAwP8IJr0VgAFIAXJJ5xnQUogBq2oOp5SWAZqILGhtQXmNxRrEpICjTAZ3YgIdWBQJoA5UgaOQCvaAX7AGjvLKplBdByl0yw4K6eYTqMB3Lgd7APXeTkqC4fyXALzIAlqAFdKBn8DlwB/yh3XwUkyRAGqgAPeASaQC5oEVPku4T6TulrgB/9QF91TjfumldB7sAAAAASUVORK5CYII=') : icon);
  
  const contextMenu = Menu.buildFromTemplate([
    { 
      label: '显示/隐藏 (Alt+L)', 
      click: () => toggleWindow() 
    },
    { type: 'separator' },
    { 
      label: '退出', 
      click: () => {
        app.isQuitting = true;
        app.quit();
      } 
    },
  ]);

  tray.setToolTip('Hello World 桌宠');
  tray.setContextMenu(contextMenu);
  
  // 点击托盘图标也可以切换显示
  tray.on('click', () => toggleWindow());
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

app.whenReady().then(() => {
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