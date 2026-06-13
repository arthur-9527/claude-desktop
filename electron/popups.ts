/**
 * 弹窗管理
 *
 * HTML 弹窗和图片预览弹窗。
 */

import { BrowserWindow, screen, shell } from 'electron';

let htmlPopupWindow: BrowserWindow | null = null;
let imagePopupWindow: BrowserWindow | null = null;

export function openHtmlPopup(html: string): void {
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

  htmlPopupWindow.webContents.on('will-navigate', (event, url) => {
    event.preventDefault();
    if (url.startsWith('data:')) return;
    shell.openExternal(url).catch((err) =>
      console.error('[Main] 打开外部链接失败:', err)
    );
  });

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

export function closeHtmlPopup(): void {
  if (htmlPopupWindow && !htmlPopupWindow.isDestroyed()) {
    htmlPopupWindow.close();
    htmlPopupWindow = null;
  }
}

export function openImagePopup(base64: string, format: string, width: number, height: number): void {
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

export function closeImagePopup(): void {
  if (imagePopupWindow && !imagePopupWindow.isDestroyed()) {
    imagePopupWindow.close();
    imagePopupWindow = null;
  }
}
