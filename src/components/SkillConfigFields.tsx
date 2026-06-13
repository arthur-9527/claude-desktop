import React from 'react';

export interface ConfigSchemaField {
  type: string;
  label?: string;
  description?: string;
  default?: string | number | boolean;
  required?: boolean;
  secret?: boolean;
  min?: number;
  max?: number;
}

interface Props {
  skillName: string;
  fieldName: string;
  fieldSchema: ConfigSchemaField;
  value: string | number | boolean | undefined;
  onChange: (skillName: string, fieldName: string, value: string | number | boolean) => void;
}

export function SkillConfigField({ skillName, fieldName, fieldSchema, value, onChange }: Props) {
  const label = fieldSchema.label || fieldName;
  const desc = fieldSchema.description;

  switch (fieldSchema.type) {
    case 'boolean':
      return (
        <label className="skill-config-field" style={{ display: 'flex', alignItems: 'center', gap: 8, marginTop: 4 }}>
          <input
            type="checkbox"
            checked={!!value}
            onChange={(e) => onChange(skillName, fieldName, e.target.checked)}
          />
          <span style={{ fontSize: 12, color: '#ccc' }}>{label}</span>
          {desc && <span style={{ fontSize: 11, color: '#888' }}>({desc})</span>}
        </label>
      );

    case 'integer':
    case 'number':
      return (
        <div className="skill-config-field" style={{ display: 'flex', flexDirection: 'column', gap: 2, marginTop: 6 }}>
          <label style={{ fontSize: 12, color: '#ccc' }}>
            {label}
            {fieldSchema.required && <span style={{ color: '#e06c75', marginLeft: 4 }}>*</span>}
          </label>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <input
              type="number"
              className="port-input"
              value={value as number || 0}
              onChange={(e) => onChange(skillName, fieldName, parseInt(e.target.value) || 0)}
              min={fieldSchema.min}
              max={fieldSchema.max}
              style={{ width: 100 }}
            />
            {desc && <span style={{ fontSize: 11, color: '#888' }}>{desc}</span>}
          </div>
        </div>
      );

    default: {
      const isSecret = fieldSchema.secret;
      return (
        <div className="skill-config-field" style={{ display: 'flex', flexDirection: 'column', gap: 2, marginTop: 6 }}>
          <label style={{ fontSize: 12, color: '#ccc' }}>
            {label}
            {fieldSchema.required && <span style={{ color: '#e06c75', marginLeft: 4 }}>*</span>}
          </label>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <input
              type={isSecret ? 'password' : 'text'}
              className="settings-input"
              value={typeof value === 'string' ? value : ''}
              onChange={(e) => onChange(skillName, fieldName, e.target.value)}
              placeholder={fieldSchema.default as string || ''}
              style={{ width: 200, flex: 1 }}
            />
            {isSecret && <span style={{ fontSize: 11, color: '#e5c07b' }}>🔒</span>}
            {desc && <span style={{ fontSize: 11, color: '#888' }}>{desc}</span>}
          </div>
        </div>
      );
    }
  }
}
