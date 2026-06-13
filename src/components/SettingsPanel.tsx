import React, { useState, useEffect, useCallback } from 'react';
import { IconSettings, IconX } from '@tabler/icons-react';
import { useApp } from '../context/AppContext';
import { wsClient } from '../ws-client';
import { SkillCategoryCard, CategoryItem, SkillConfigItem } from './SkillCategoryCard';

interface SkillsListData { skills: CategoryItem[]; }
interface SkillConfigListData { skills: SkillConfigItem[]; }

export function SettingsPanel() {
  const { setShowSettings } = useApp();

  const [categories, setCategories] = useState<CategoryItem[]>([]);
  const [loading, setLoading] = useState<Record<string, boolean>>({});
  const [errorMsg, setErrorMsg] = useState('');
  const [portValues, setPortValues] = useState<Record<string, number>>({});
  const [skillConfigs, setSkillConfigs] = useState<SkillConfigItem[]>([]);
  const [skillFormValues, setSkillFormValues] = useState<Record<string, Record<string, string | number | boolean>>>({});
  const [skillSaving, setSkillSaving] = useState<Record<string, boolean>>({});

  const fetchCategories = useCallback(() => wsClient.send('skills:list', {}), []);
  const fetchSkillConfigs = useCallback(() => wsClient.send('skill:config:list', {}), []);

  useEffect(() => {
    fetchCategories();
    fetchSkillConfigs();

    const onSkillsList = (data: Record<string, unknown>) => {
      const cats = (data as unknown as SkillsListData).skills || [];
      setCategories(cats);
      const ports: Record<string, number> = {};
      cats.forEach((c) => { if (c.is_service) ports[c.name] = (c.config?.port || c.service_status?.port || 0) as number; });
      setPortValues(ports);
      setErrorMsg('');
    };

    const onSkillsChanged = () => fetchCategories();
    const makeToggleHandler = (pendingKey: string) => (data: Record<string, unknown>) => {
      setLoading((prev) => ({ ...prev, [data.name as string]: false }));
      if (data.success === null) { setLoading((prev) => ({ ...prev, [data.name as string]: true })); return; }
      if (data.success === false && data.message) setErrorMsg(data.message as string);
      fetchCategories();
    };

    const onSkillConfigList = (data: Record<string, unknown>) => {
      const skills = (data as unknown as SkillConfigListData).skills || [];
      setSkillConfigs(skills);
      const forms: Record<string, Record<string, string | number | boolean>> = {};
      skills.forEach((s) => { forms[s.name] = { ...s.user_config }; });
      setSkillFormValues((prev) => ({ ...prev, ...forms }));
      setErrorMsg('');
    };

    const onSkillConfigSet = (data: Record<string, unknown>) => {
      setSkillSaving((prev) => ({ ...prev, [data.name as string]: false }));
      if (data.success === false && data.message) setErrorMsg(data.message as string);
    };

    wsClient.on('skills:list', onSkillsList);
    wsClient.on('skills:toggle', makeToggleHandler('toggle'));
    wsClient.on('skills:start', makeToggleHandler('start'));
    wsClient.on('skills:stop', makeToggleHandler('stop'));
    wsClient.on('skills:changed', onSkillsChanged);
    wsClient.on('skill:config:list', onSkillConfigList);
    wsClient.on('skill:config:set', onSkillConfigSet);

    return () => {
      wsClient.off('skills:list', onSkillsList);
      wsClient.off('skills:toggle', onSkillsList);
      wsClient.off('skills:start', onSkillsList);
      wsClient.off('skills:stop', onSkillsList);
      wsClient.off('skills:changed', onSkillsChanged);
      wsClient.off('skill:config:list', onSkillConfigList);
      wsClient.off('skill:config:set', onSkillConfigSet);
    };
  }, [fetchCategories, fetchSkillConfigs]);

  const handleToggle = useCallback((cat: CategoryItem) => {
    setErrorMsg('');
    setLoading((prev) => ({ ...prev, [cat.name]: true }));
    if (cat.is_service) {
      if (cat.service_status?.running) {
        wsClient.send('skills:stop', { name: cat.name });
      } else {
        wsClient.send('skills:start', { name: cat.name, config: { port: portValues[cat.name] || 8889 } });
      }
    } else {
      wsClient.send('skills:toggle', { name: cat.name, enabled: !cat.enabled });
    }
  }, [portValues]);

  const handlePortChange = useCallback((catName: string, value: number) => {
    setPortValues((prev) => ({ ...prev, [catName]: value }));
  }, []);

  const handleSkillFieldChange = useCallback((skillName: string, fieldName: string, value: string | number | boolean) => {
    setSkillFormValues((prev) => ({ ...prev, [skillName]: { ...(prev[skillName] || {}), [fieldName]: value } }));
  }, []);

  const handleSkillSave = useCallback((skill: SkillConfigItem) => {
    setErrorMsg('');
    setSkillSaving((prev) => ({ ...prev, [skill.name]: true }));
    wsClient.send('skill:config:set', { name: skill.name, config: skillFormValues[skill.name] || {} });
  }, [skillFormValues]);

  const getSkillsForCategory = useCallback(
    (catName: string) => skillConfigs.filter((s) => s.category === catName),
    [skillConfigs]
  );

  return (
    <div className="settings-panel open">
      <div className="settings-header">
        <h2><IconSettings size={16} stroke={1.5} /><span> Skills 设置</span></h2>
        <button className="header-btn" onClick={() => setShowSettings(false)}>
          <IconX size={14} stroke={1.5} />
        </button>
      </div>
      <div className="settings-content">
        {categories.length === 0 && (
          <div className="settings-empty">
            <div className="settings-empty-icon"><IconSettings size={48} stroke={1.5} /></div>
            <div>暂无 Skills</div>
          </div>
        )}
        {categories.map((cat) => (
          <SkillCategoryCard
            key={cat.name}
            cat={cat}
            catSkills={getSkillsForCategory(cat.name)}
            portValue={portValues[cat.name]}
            loading={!!loading[cat.name]}
            skillFormValues={skillFormValues}
            skillSaving={skillSaving}
            onToggle={handleToggle}
            onPortChange={handlePortChange}
            onSkillFieldChange={handleSkillFieldChange}
            onSkillSave={handleSkillSave}
          />
        ))}
        {errorMsg && <div className="settings-error">{errorMsg}</div>}
      </div>
    </div>
  );
}
