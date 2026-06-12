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

// ===== Skill 级别配置类型 =====

interface ConfigSchemaField {
  type: string;
  label?: string;
  description?: string;
  default?: string | number | boolean;
  required?: boolean;
  secret?: boolean;
  min?: number;
  max?: number;
}

interface SkillConfigItem {
  name: string;
  description: string;
  category: string;
  config: Record<string, ConfigSchemaField>;
  user_config: Record<string, string | number | boolean>;
}

interface SkillConfigListData {
  skills: SkillConfigItem[];
}

export function SettingsPanel() {
  const { setShowSettings } = useApp();

  const [categories, setCategories] = useState<CategoryItem[]>([]);
  const [loading, setLoading] = useState<Record<string, boolean>>({});
  const [errorMsg, setErrorMsg] = useState('');
  const [portValues, setPortValues] = useState<Record<string, number>>({});

  // Skill 级别配置状态
  const [skillConfigs, setSkillConfigs] = useState<SkillConfigItem[]>([]);
  const [skillFormValues, setSkillFormValues] = useState<Record<string, Record<string, string | number | boolean>>>({});
  const [skillSaving, setSkillSaving] = useState<Record<string, boolean>>({});

  const fetchCategories = useCallback(() => {
    wsClient.send('skills:list', {});
  }, []);

  const fetchSkillConfigs = useCallback(() => {
    wsClient.send('skill:config:list', {});
  }, []);

  useEffect(() => {
    fetchCategories();
    fetchSkillConfigs();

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

    // Skill 配置处理器
    const onSkillConfigList = (data: Record<string, unknown>) => {
      const listData = data as unknown as SkillConfigListData;
      const skills = listData.skills || [];
      setSkillConfigs(skills);

      // 初始化表单值
      const forms: Record<string, Record<string, string | number | boolean>> = {};
      skills.forEach((s: SkillConfigItem) => {
        forms[s.name] = { ...s.user_config };
      });
      setSkillFormValues((prev) => ({ ...prev, ...forms }));
      setErrorMsg('');
    };

    const onSkillConfigSet = (data: Record<string, unknown>) => {
      setSkillSaving((prev) => ({ ...prev, [data.name as string]: false }));
      if (data.success === false && data.message) {
        setErrorMsg(data.message as string);
      }
    };

    wsClient.on('skills:list', onSkillsList);
    wsClient.on('skills:toggle', onSkillsToggle);
    wsClient.on('skills:start', onSkillsStart);
    wsClient.on('skills:stop', onSkillsStop);
    wsClient.on('skills:changed', onSkillsChanged);
    wsClient.on('skill:config:list', onSkillConfigList);
    wsClient.on('skill:config:set', onSkillConfigSet);

    return () => {
      wsClient.off('skills:list', onSkillsList);
      wsClient.off('skills:toggle', onSkillsToggle);
      wsClient.off('skills:start', onSkillsStart);
      wsClient.off('skills:stop', onSkillsStop);
      wsClient.off('skills:changed', onSkillsChanged);
      wsClient.off('skill:config:list', onSkillConfigList);
      wsClient.off('skill:config:set', onSkillConfigSet);
    };
  }, [fetchCategories, fetchSkillConfigs]);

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

  // ===== Skill 配置相关函数 =====

  const handleSkillFieldChange = useCallback(
    (skillName: string, fieldName: string, value: string | number | boolean) => {
      setSkillFormValues((prev) => ({
        ...prev,
        [skillName]: {
          ...(prev[skillName] || {}),
          [fieldName]: value,
        },
      }));
    },
    []
  );

  const handleSkillSave = useCallback(
    (skill: SkillConfigItem) => {
      setErrorMsg('');
      setSkillSaving((prev) => ({ ...prev, [skill.name]: true }));
      wsClient.send('skill:config:set', {
        name: skill.name,
        config: skillFormValues[skill.name] || {},
      });
    },
    [skillFormValues]
  );

  const renderSkillConfigField = (
    skillName: string,
    fieldName: string,
    fieldSchema: ConfigSchemaField,
    value: string | number | boolean | undefined
  ) => {
    const label = fieldSchema.label || fieldName;
    const desc = fieldSchema.description;

    switch (fieldSchema.type) {
      case 'boolean':
        return (
          <label key={fieldName} className="skill-config-field" style={{ display: 'flex', alignItems: 'center', gap: 8, marginTop: 4 }}>
            <input
              type="checkbox"
              checked={!!value}
              onChange={(e) => handleSkillFieldChange(skillName, fieldName, e.target.checked)}
            />
            <span style={{ fontSize: 12, color: '#ccc' }}>{label}</span>
            {desc && <span style={{ fontSize: 11, color: '#888' }}>({desc})</span>}
          </label>
        );

      case 'integer':
      case 'number':
        return (
          <div key={fieldName} className="skill-config-field" style={{ display: 'flex', flexDirection: 'column', gap: 2, marginTop: 6 }}>
            <label style={{ fontSize: 12, color: '#ccc' }}>
              {label}
              {fieldSchema.required && <span style={{ color: '#e06c75', marginLeft: 4 }}>*</span>}
            </label>
            <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <input
                type="number"
                className="port-input"
                value={value as number || 0}
                onChange={(e) => handleSkillFieldChange(skillName, fieldName, parseInt(e.target.value) || 0)}
                min={fieldSchema.min}
                max={fieldSchema.max}
                style={{ width: 100 }}
              />
              {desc && <span style={{ fontSize: 11, color: '#888' }}>{desc}</span>}
            </div>
          </div>
        );

      default: // string / secret
        const isSecret = fieldSchema.secret;
        return (
          <div key={fieldName} className="skill-config-field" style={{ display: 'flex', flexDirection: 'column', gap: 2, marginTop: 6 }}>
            <label style={{ fontSize: 12, color: '#ccc' }}>
              {label}
              {fieldSchema.required && <span style={{ color: '#e06c75', marginLeft: 4 }}>*</span>}
            </label>
            <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <input
                type={isSecret ? 'password' : 'text'}
                className="settings-input"
                value={typeof value === 'string' ? value : ''}
                onChange={(e) => handleSkillFieldChange(skillName, fieldName, e.target.value)}
                placeholder={fieldSchema.default as string || ''}
                style={{ width: 200, flex: 1 }}
              />
              {isSecret && <span style={{ fontSize: 11, color: '#e5c07b' }}>🔒</span>}
              {desc && <span style={{ fontSize: 11, color: '#888' }}>{desc}</span>}
            </div>
          </div>
        );
    }
  };

  const hasConfigSkills = skillConfigs.length > 0;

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

        {/* ===== Skill 级别配置区域 ===== */}
        {hasConfigSkills && (
          <div className="settings-section" style={{ marginBottom: 16 }}>
            <div className="settings-item" style={{ flexDirection: 'column', alignItems: 'stretch' }}>
              <div style={{ fontSize: 13, color: '#ccc', fontWeight: 500, marginBottom: 8, paddingBottom: 6, borderBottom: '1px solid #333' }}>
                技能配置
              </div>

              {skillConfigs.map((skill) => {
                const formValues = skillFormValues[skill.name] || {};
                const fields = Object.entries(skill.config);

                return (
                  <div key={skill.name} style={{ marginBottom: 12, padding: '8px 0', borderBottom: '1px solid #2a2a2a' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 4 }}>
                      <div>
                        <span style={{ fontWeight: 500, fontSize: 13 }}>{skill.name}</span>
                        <span style={{ color: '#888', fontSize: 11, marginLeft: 6 }}>
                          ({skill.category})
                        </span>
                      </div>
                      <button
                        className={`toggle-btn ${skillSaving[skill.name] ? '' : 'active'}`}
                        style={{ fontSize: 11, padding: '2px 10px', minWidth: 50 }}
                        onClick={() => handleSkillSave(skill)}
                        disabled={skillSaving[skill.name]}
                      >
                        {skillSaving[skill.name] ? '保存中...' : '保存'}
                      </button>
                    </div>

                    {skill.description && (
                      <div style={{ fontSize: 11, color: '#999', marginBottom: 4 }}>{skill.description}</div>
                    )}

                    {fields.map(([fieldName, fieldSchema]) =>
                      renderSkillConfigField(
                        skill.name,
                        fieldName,
                        fieldSchema as ConfigSchemaField,
                        formValues[fieldName]
                      )
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {errorMsg && <div className="settings-error">{errorMsg}</div>}
      </div>
    </div>
  );
}