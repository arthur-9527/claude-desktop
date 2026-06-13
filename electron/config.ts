/**
 * 配置管理
 *
 * 持久化配置（openAtLogin, alwaysOnTop 等）和 settings.json 路径管理。
 */

import * as path from 'path';
import * as fs from 'fs';
import { app } from 'electron';

let configPath: string = '';

const defaultConfig = {
  openAtLogin: false,
  alwaysOnTop: false,
};

export function getConfigPath(): string {
  if (!configPath) {
    configPath = path.join(app.getPath('userData'), 'config.json');
  }
  return configPath;
}

/** 获取 settings.json 路径（兼容开发环境和打包后环境） */
export function getSettingsPath(): string {
  const projectRoot = app.isPackaged
    ? process.resourcesPath
    : path.join(__dirname, '..');
  return path.join(projectRoot, '.claude', 'settings.json');
}

export function loadConfig(): any {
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

export function saveConfig(config: any): void {
  try {
    fs.writeFileSync(getConfigPath(), JSON.stringify(config, null, 2));
  } catch (e) {
    console.error('保存配置失败:', e);
  }
}

export function setOpenAtLogin(enabled: boolean): void {
  app.setLoginItemSettings({
    openAtLogin: enabled,
    openAsHidden: true,
  });
}
