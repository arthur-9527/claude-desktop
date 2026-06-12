import React, { useState, useEffect, useCallback } from 'react';
import { IconSettings, IconX } from '@tabler/icons-react';
import { useApp } from '../App';
import { wsClient } from '../ws-client';

interface ServiceStatus {
  available: boolean;
  running: boolean;
  port: number;
  pid: number | null;
}

interface CategoryItem {
  name: string;
  label: string;
  description: string;
  skill_count: number;
  enabled: boolean;
  is_service: boolean;
  config: Record<string, unknown>;
  service_status?: ServiceStatus;
}

interface SkillsListData {
  skills: CategoryItem[];
}

export function SettingsPanel() {
  const { setShowSettings } = useApp();

  const [categories, setCategories] = useState<CategoryItem[]>([]);
  const [loading, setLoading] = useState<Record<string, boolean>>({});
  const [errorMsg, setErrorMsg] = useState('');
  const [portValues, setPortValues] = useState<Record<string, number>>({});

  const fetchCategories = useCallback(() => {
    wsClient.send('skills:list', {});
  }, []);

  useEffect(() => {
    fetchCategories();

    const onSkillsList = (data: Record<string, unknown>) => {
      const listData = data as unknown as SkillsListData;
      const cats = listData.skills || [];
      setCategories(cats);

      // 初始化端口值
      const ports: Record<string, number> = {};
      cats.forEach((c: CategoryItem) => {
        if (c.is_service && c.config?.port) {
          ports[c.name] = c.config.port as number;
        } else if (c.is_service && c.service_status?.port) {
          ports[c.name] = c.service_status.port;
        }
      });
      setPortValues(ports);
      setErrorMsg('');
    };

    const onSkillsToggle = (data: Record<string, unknown>) => {
      setLoading((prev) => ({ ...prev, [data.name as string]: false }));
      if (data.success === null) {
        setLoading((prev) => ({ ...prev, [data.name as string]: true }));
        return;
      }
      if (data.success === false && data.message) {
        setErrorMsg(data.message as string);
      }
      fetchCategories();
    };

    const onSkillsStart = (data: Record<string, unknown>) => {
      setLoading((prev) => ({ ...prev, [data.name as string]: false }));
      if (data.success === null) {
        setLoading((prev) => ({ ...prev, [data.name as string]: true }));
        return;
      }
      if (data.success === false && data.message) {
        setErrorMsg(data.message as string);
      }
      fetchCategories();
    };

    const onSkillsStop = (data: Record<string, unknown>) => {
      setLoading((prev) => ({ ...prev, [data.name as string]: false }));
      if (data.success === false && data.message) {
        setErrorMsg(data.message as string);
      }
      fetchCategories();
    };

    const onSkillsChanged = () => {
      fetchCategories();
    };

    wsClient.on('skills:list', onSkillsList);
    wsClient.on('skills:toggle', onSkillsToggle);
    wsClient.on('skills:start', onSkillsStart);
    wsClient.on('skills:stop', onSkillsStop);
    wsClient.on('skills:changed', onSkillsChanged);

    return () => {
      wsClient.off('skills:list', onSkillsList);
      wsClient.off('skills:toggle', onSkillsToggle);
      wsClient.off('skills:start', onSkillsStart);
      wsClient.off('skills:stop', onSkillsStop);
      wsClient.off('skills:changed', onSkillsChanged);
    };
  }, [fetchCategories]);

  const handleToggle = useCallback(
    (cat: CategoryItem) => {
      setErrorMsg('');
      setLoading((prev) => ({ ...prev, [cat.name]: true }));

      if (cat.is_service) {
        // 服务型：启动/停止
        if (cat.service_status?.running) {
          wsClient.send('skills:stop', { name: cat.name });
        } else {
          wsClient.send('skills:start', {
            name: cat.name,
            config: { port: portValues[cat.name] || 8889 },
          });
        }
      } else {
        // 普通：切换启用/禁用
        wsClient.send('skills:toggle', {
          name: cat.name,
          enabled: !cat.enabled,
        });
      }
    },
    [portValues]
  );

  const handlePortChange = useCallback(
    (catName: string, value: number) => {
      setPortValues((prev) => ({ ...prev, [catName]: value }));
    },
    []
  );

  return (
    <div className="settings-panel open">
      <div className="settings-header">
        <h2>
          <IconSettings size={16} stroke={1.5} />
          <span> Skills 设置</span>
        </h2>
        <button className="header-btn" onClick={() => setShowSettings(false)}>
          <IconX size={14} stroke={1.5} />
        </button>
      </div>
      <div className="settings-content">
        {categories.length === 0 && (
          <div className="settings-empty">
            <div className="settings-empty-icon">
              <IconSettings size={48} stroke={1.5} />
            </div>
            <div>暂无 Skills</div>
          </div>
        )}

        {categories.map((cat) => (
          <div key={cat.name} className="settings-section" style={{ marginBottom: 16 }}>
            {/* 主卡片 */}
            <div className="settings-item" style={{ flexDirection: 'column', alignItems: 'stretch' }}>
              {/* 头部：名称 + 开关 */}
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 4 }}>
                <div className="settings-item-label">
                  <span style={{ fontWeight: 500 }}>{cat.label}</span>
                  <span style={{ color: '#888', fontSize: 11, marginLeft: 6 }}>
                    ({cat.skill_count} 个 skill)
                  </span>
                </div>
                <button
                  className={`toggle-btn ${cat.is_service ? (cat.service_status?.running ? 'active' : '') : cat.enabled ? 'active' : ''}`}
                  onClick={() => handleToggle(cat)}
                  disabled={loading[cat.name]}
                >
                  {loading[cat.name]
                    ? '...'
                    : cat.is_service
                      ? cat.service_status?.running
                        ? '停止'
                        : '启动'
                      : cat.enabled
                        ? '已启用'
                        : '已禁用'}
                </button>
              </div>

              {/* 描述 */}
              <div style={{ fontSize: 11, color: '#999', lineHeight: 1.5 }}>
                {cat.description}
              </div>

              {/* 服务型：端口配置 */}
              {cat.is_service && cat.config?.port !== undefined && (
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginTop: 8 }}>
                  <span style={{ fontSize: 12, color: '#ccc' }}>端口:</span>
                  <input
                    type="number"
                    className="port-input"
                    value={portValues[cat.name] || (cat.config.port as number)}
                    onChange={(e) =>
                      handlePortChange(cat.name, parseInt(e.target.value) || 8080)
                    }
                    min={1024}
                    max={65535}
                    disabled={cat.service_status?.running}
                    style={{ width: 80 }}
                  />
                  {cat.service_status?.running ? (
                    <span className="status-badge running">● 运行中</span>
                  ) : (
                    <span className="status-badge stopped">○ 已停止</span>
                  )}
                </div>
              )}
            </div>
          </div>
        ))}

        {errorMsg && <div className="settings-error">{errorMsg}</div>}
      </div>
    </div>
  );
}