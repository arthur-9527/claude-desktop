import React from 'react';
import { SkillConfigField, ConfigSchemaField } from './SkillConfigFields';

// 与 SettingsPanel 共享的类型
interface ServiceStatus {
  available: boolean;
  running: boolean;
  port: number;
  pid: number | null;
}

export interface CategoryItem {
  name: string;
  label: string;
  description: string;
  skill_count: number;
  enabled: boolean;
  is_service: boolean;
  config: Record<string, unknown>;
  service_status?: ServiceStatus;
}

export interface SkillConfigItem {
  name: string;
  description: string;
  category: string;
  config: Record<string, ConfigSchemaField>;
  user_config: Record<string, string | number | boolean>;
}

interface Props {
  cat: CategoryItem;
  catSkills: SkillConfigItem[];
  portValue: number;
  loading: boolean;
  skillFormValues: Record<string, Record<string, string | number | boolean>>;
  skillSaving: Record<string, boolean>;
  onToggle: (cat: CategoryItem) => void;
  onPortChange: (catName: string, value: number) => void;
  onSkillFieldChange: (skillName: string, fieldName: string, value: string | number | boolean) => void;
  onSkillSave: (skill: SkillConfigItem) => void;
}

export function SkillCategoryCard({
  cat, catSkills, portValue, loading,
  skillFormValues, skillSaving,
  onToggle, onPortChange, onSkillFieldChange, onSkillSave,
}: Props) {
  const isRunning = cat.service_status?.running;
  const isToggling = loading;

  return (
    <div className="settings-section" style={{ marginBottom: 16 }}>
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
            className={`toggle-btn ${cat.is_service ? (isRunning ? 'active' : '') : cat.enabled ? 'active' : ''}`}
            onClick={() => onToggle(cat)}
            disabled={isToggling}
          >
            {isToggling
              ? '...'
              : cat.is_service
                ? isRunning ? '停止' : '启动'
                : cat.enabled ? '已启用' : '已禁用'}
          </button>
        </div>

        {/* 描述 */}
        <div style={{ fontSize: 11, color: '#999', lineHeight: 1.5 }}>{cat.description}</div>

        {/* 服务型：端口配置 */}
        {cat.is_service && cat.config?.port !== undefined && (
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginTop: 8 }}>
            <span style={{ fontSize: 12, color: '#ccc' }}>端口:</span>
            <input
              type="number"
              className="port-input"
              value={portValue || (cat.config.port as number)}
              onChange={(e) => onPortChange(cat.name, parseInt(e.target.value) || 8080)}
              min={1024} max={65535}
              disabled={isRunning}
              style={{ width: 80 }}
            />
            {isRunning
              ? <span className="status-badge running">● 运行中</span>
              : <span className="status-badge stopped">○ 已停止</span>}
          </div>
        )}

        {/* 子 Skill 配置 */}
        {catSkills.length > 0 && (
          <div style={{ marginTop: 12, borderTop: '1px solid rgba(255,255,255,0.06)', paddingTop: 8 }}>
            {catSkills.map((skill) => {
              const formValues = skillFormValues[skill.name] || {};
              const fields = Object.entries(skill.config);
              return (
                <div key={skill.name} style={{ marginBottom: 8, padding: '8px 10px', background: 'rgba(255,255,255,0.02)', borderRadius: 8 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 4 }}>
                    <div>
                      <span style={{ fontWeight: 500, fontSize: 13 }}>{skill.name}</span>
                      {skill.description && (
                        <span style={{ color: '#999', fontSize: 11, marginLeft: 6 }}>{skill.description}</span>
                      )}
                    </div>
                    <button
                      className={`toggle-btn ${skillSaving[skill.name] ? '' : 'active'}`}
                      style={{ fontSize: 11, padding: '2px 10px', minWidth: 50 }}
                      onClick={() => onSkillSave(skill)}
                      disabled={skillSaving[skill.name]}
                    >
                      {skillSaving[skill.name] ? '保存中...' : '保存'}
                    </button>
                  </div>
                  {fields.map(([fieldName, fieldSchema]) => (
                    <SkillConfigField
                      key={fieldName}
                      skillName={skill.name}
                      fieldName={fieldName}
                      fieldSchema={fieldSchema as ConfigSchemaField}
                      value={formValues[fieldName]}
                      onChange={onSkillFieldChange}
                    />
                  ))}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
