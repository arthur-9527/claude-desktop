/**
 * WebSocket 客户端
 *
 * 连接后端，发送/接收 JSON 消息，支持自动重连。
 * 暴露 onStatusChange 回调供外部更新 UI 指示器。
 */

type MessageHandler = (data: Record<string, unknown>) => void;
type StatusHandler = (status: 'connecting' | 'connected' | 'error') => void;

class WSClient {
  private _ws: WebSocket | null = null;
  private _url: string;
  private _handlers: Map<string, MessageHandler[]> = new Map();
  private _statusHandlers: StatusHandler[] = [];
  private _reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private _reconnectDelay = 3000;
  private _intentionalClose = false;

  constructor(url: string = 'ws://127.0.0.1:8765') {
    this._url = url;
  }

  /** 注册状态变化回调 */
  onStatusChange(handler: StatusHandler): void {
    this._statusHandlers.push(handler);
  }

  private _notifyStatus(status: 'connecting' | 'connected' | 'error'): void {
    this._statusHandlers.forEach(fn => {
      try { fn(status); } catch { /* ignore */ }
    });
  }

  /** 连接 WebSocket */
  connect(): void {
    if (this._ws && (this._ws.readyState === WebSocket.OPEN || this._ws.readyState === WebSocket.CONNECTING)) {
      console.log('[WS] 已有连接，跳过');
      return;
    }

    this._intentionalClose = false;
    console.log('[WS] 🔌 连接中...', this._url);
    this._notifyStatus('connecting');

    try {
      this._ws = new WebSocket(this._url);
    } catch (e) {
      console.error('[WS] ❌ 创建连接失败:', e);
      this._notifyStatus('error');
      this._scheduleReconnect();
      return;
    }

    this._ws.onopen = () => {
      console.log('[WS] ✅ 已连接');
      this._notifyStatus('connected');
      if (this._reconnectTimer) {
        clearTimeout(this._reconnectTimer);
        this._reconnectTimer = null;
      }
    };

    this._ws.onmessage = (event: MessageEvent) => {
      try {
        const msg = JSON.parse(event.data as string);
        const type = msg.type as string;
        const data = msg.data as Record<string, unknown>;

        // ⭐ 把 requestId 注入 data，让 handler 可以回复
        const handlerData: Record<string, unknown> = { ...data };
        if (msg.requestId) {
          handlerData._requestId = msg.requestId;
        }
        if (msg.timestamp) {
          handlerData._timestamp = msg.timestamp;
        }

        console.log(`[WS] 📩 收到: type=${type}`, handlerData);

        const handlers = this._handlers.get(type);
        if (handlers) {
          handlers.forEach((fn) => {
            try {
              fn(handlerData);
            } catch (e) {
              console.error('[WS] 消息处理异常:', type, e);
            }
          });
        }
      } catch (e) {
        console.error('[WS] 消息解析失败:', e);
      }
    };

    this._ws.onclose = () => {
      console.log('[WS] 🔴 已断开');
      this._notifyStatus('error');
      if (!this._intentionalClose) {
        this._scheduleReconnect();
      }
    };

    this._ws.onerror = (e) => {
      console.error('[WS] ⚠️ 连接错误:', e);
      this._notifyStatus('error');
    };
  }

  /** 断开连接 */
  disconnect(): void {
    this._intentionalClose = true;
    if (this._reconnectTimer) {
      clearTimeout(this._reconnectTimer);
      this._reconnectTimer = null;
    }
    if (this._ws) {
      this._ws.close();
      this._ws = null;
    }
    this._notifyStatus('error');
  }

  /** 发送消息 */
  send(type: string, data: Record<string, unknown> = {}): boolean {
    if (!this._ws || this._ws.readyState !== WebSocket.OPEN) {
      console.warn(`[WS] ⚠️ 未连接 (readyState=${this._ws?.readyState ?? 'null'})，无法发送: ${type}`);
      this._notifyStatus('error');
      return false;
    }

    const msg = JSON.stringify({
      type,
      data,
      timestamp: Date.now() / 1000,
    });

    console.log(`[WS] 📤 发送: type=${type}`, data);
    this._ws.send(msg);
    return true;
  }

  /** 注册消息处理器 */
  on(type: string, handler: MessageHandler): void {
    if (!this._handlers.has(type)) {
      this._handlers.set(type, []);
    }
    this._handlers.get(type)!.push(handler);
  }

  /** 移除消息处理器 */
  off(type: string, handler?: MessageHandler): void {
    if (!handler) {
      this._handlers.delete(type);
      return;
    }
    const handlers = this._handlers.get(type);
    if (handlers) {
      const idx = handlers.indexOf(handler);
      if (idx >= 0) handlers.splice(idx, 1);
      if (handlers.length === 0) this._handlers.delete(type);
    }
  }

  get isConnected(): boolean {
    return this._ws !== null && this._ws.readyState === WebSocket.OPEN;
  }

  private _scheduleReconnect(): void {
    if (this._reconnectTimer) return;
    console.log(`[WS] ⏳ ${this._reconnectDelay / 1000}s 后重连...`);
    this._notifyStatus('connecting');
    this._reconnectTimer = setTimeout(() => {
      this._reconnectTimer = null;
      this.connect();
    }, this._reconnectDelay);
  }
}

/** 从 URL query 参数读取 WebSocket 地址，默认 fallback */
function getWsUrl(): string {
  const params = new URLSearchParams(window.location.search);
  return params.get('ws') || 'ws://127.0.0.1:8765';
}

/** 全局单例 */
export const wsClient = new WSClient(getWsUrl());