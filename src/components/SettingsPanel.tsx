import React, { useState, useEffect, useCallback } from 'react';
import { IconSettings, IconX, IconEye, IconPlayerPlay, IconPlayerStop } from '@tabler/icons-react';
import { useApp } from '../App';
import { wsClient } from '../ws-client';

interface VisionStatus {
  available: boolean;
  running: boolean;
  port: number;
  pid: number | null;
}

export function SettingsPanel() {
  const { setShowSettings } = useApp();

  const [visionStatus, setVisionStatus] = useState<VisionStatus>({
    available: false,
    running: false,
    port: 8889,
    pid: null,
  });
  const [visionPort, setVisionPort] = useState(8889);
  const [loading, setLoading] = useState(false);
  const [savingPort, setSavingPort] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  // 请求 vision 状态
  const fetchVisionStatus = useCallback(() => {
    wsClient.send('vision:status', {});
  }, []);

  // 监听 vision 消息
  useEffect(() => {
    // 初始状态查询
    fetchVisionStatus();

    const onStatus = (data: Record<string, unknown>) => {
      const status: VisionStatus = {
        available: data.available as boolean,
        running: data.running as boolean,
        port: (data.port as number) || 8080,
        pid: data.pid as number | null,
      };
      setVisionStatus(status);
      setVisionPort(status.port);
      setErrorMsg('');
    };

    const onStart = (data: Record<string, unknown>) => {
      if (data.success === null) {
        // 正在启动中，保持 loading
        return;
      }
      setLoading(false);
      if (data.success) {
        fetchVisionStatus();
      } else {
        setErrorMsg((data.message as string) || '启动失败');
      }
    };

    const onStop = (data: Record<string, unknown>) => {
      setLoading(false);
      if (data.success) {
        fetchVisionStatus();
      } else {
        setErrorMsg((data.message as string) || '停止失败');
      }
    };

    const onChanged = (data: Record<string, unknown>) => {
      setVisionStatus({
        available: data.available as boolean,
        running: data.running as boolean,
        port: (data.port as number) || 8080,
        pid: data.pid as number | null,
      });
      setErrorMsg('');
    };

    const onPort = (data: Record<string, unknown>) => {
      setSavingPort(false);
      if (data.success) {
        setVisionPort(data.port as number);
      } else {
        setErrorMsg((data.message as string) || '端口保存失败');
      }
    };

    wsClient.on('vision:status', onStatus);
    wsClient.on('vision:start', onStart);
    wsClient.on('vision:stop', onStop);
    wsClient.on('vision:changed', onChanged);
    wsClient.on('vision:port', onPort);

    return () => {
      wsClient.off('vision:status', onStatus);
      wsClient.off('vision:start', onStart);
      wsClient.off('vision:stop', onStop);
      wsClient.off('vision:changed', onChanged);
      wsClient.off('vision:port', onPort);
    };
  }, [fetchVisionStatus]);

  // 切换开关
  const handleToggle = useCallback(() => {
    setErrorMsg('');
    setLoading(true);
    if (visionStatus.running) {
      wsClient.send('vision:stop', {});
    } else {
      wsClient.send('vision:start', { port: visionPort });
    }
  }, [visionStatus.running, visionPort]);

  // 保存端口
  const handlePortSave = useCallback(() => {
    setSavingPort(true);
    wsClient.send('vision:port', { port: visionPort });
  }, [visionPort]);

  return (
    <div className="settings-panel open">
      <div className="settings-header">
        <h2>
          <IconSettings size={16} stroke={1.5} />
          <span> 设置</span>
        </h2>
        <button className="header-btn" onClick={() => setShowSettings(false)}>
          <IconX size={14} stroke={1.5} />
        </button>
      </div>
      <div className="settings-content">
        {/* Vision 模型设置 */}
        {visionStatus.available && (
          <div className="settings-section">
            <div className="settings-section-title">
              <IconEye size={16} stroke={1.5} />
              <span> 视觉模型</span>
            </div>

            {/* 开关 */}
            <div className="settings-item">
              <div className="settings-item-label">UI-TARS Vision</div>
              <div className="settings-item-control">
                <button
                  className={`toggle-btn ${visionStatus.running ? 'active' : ''}`}
                  onClick={handleToggle}
                  disabled={loading}
                >
                  {loading ? (
                    '...'
                  ) : visionStatus.running ? (
                    <>
                      <IconPlayerStop size={14} stroke={1.5} />
                      <span> 关闭</span>
                    </>
                  ) : (
                    <>
                      <IconPlayerPlay size={14} stroke={1.5} />
                      <span> 开启</span>
                    </>
                  )}
                </button>
              </div>
            </div>

            {/* 状态 */}
            <div className="settings-item">
              <span className="settings-item-label">状态</span>
              <span className={`status-badge ${visionStatus.running ? 'running' : 'stopped'}`}>
                {visionStatus.running ? '● 运行中' : '○ 已停止'}
              </span>
            </div>

            {/* 端口配置 */}
            <div className="settings-item">
              <span className="settings-item-label">端口</span>
              <div className="settings-item-control">
                <div className="port-input-group">
                  <input
                    type="number"
                    className="port-input"
                    value={visionPort}
                    onChange={(e) => setVisionPort(parseInt(e.target.value) || 8080)}
                    min={1024}
                    max={65535}
                    disabled={visionStatus.running}
                  />
                  <button
                    className="port-save-btn"
                    onClick={handlePortSave}
                    disabled={savingPort || visionStatus.running}
                  >
                    {savingPort ? '...' : '保存'}
                  </button>
                </div>
                {visionStatus.running && (
                  <div className="settings-hint">需要停止服务后才能修改端口</div>
                )}
              </div>
            </div>

            {/* 错误提示 */}
            {errorMsg && (
              <div className="settings-error">{errorMsg}</div>
            )}

            {/* 提示信息 */}
            <div className="settings-hint" style={{ marginTop: 8 }}>
              开启后，大模型将获得图片理解、UI 坐标提取、OCR 识别等视觉能力。
              需要约 6GB 显存/内存，首次启动约需 10-30 秒。
            </div>
          </div>
        )}

        {/* 无 vision skill */}
        {!visionStatus.available && (
          <div className="settings-empty">
            <div className="settings-empty-icon">
              <IconSettings size={48} stroke={1.5} />
            </div>
            <div>暂无设置项</div>
          </div>
        )}
      </div>
    </div>
  );
}