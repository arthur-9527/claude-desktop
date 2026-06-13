/**
 * 日志系统
 *
 * 提供控制台 + 文件双写日志。
 */

import * as fs from 'fs';
import * as path from 'path';
import { app } from 'electron';

let logStream: fs.WriteStream | null = null;

export function getLogDir(): string {
  const logDir = path.join(app.getPath('userData'), 'logs');
  if (!fs.existsSync(logDir)) {
    fs.mkdirSync(logDir, { recursive: true });
  }
  return logDir;
}

export function log(level: string, message: string, ...args: any[]): void {
  const ts = new Date().toISOString();
  const line = `[${ts}] [${level}] ${message}${args.length > 0 ? ' ' + args.map(a => typeof a === 'object' ? JSON.stringify(a) : String(a)).join(' ') : ''}`;

  if (level === 'ERROR') {
    console.error(line);
  } else {
    console.log(line);
  }

  if (logStream) {
    logStream.write(line + '\n');
  }
}

export function initLogging(): void {
  const logDir = getLogDir();
  const logFile = path.join(logDir, 'electron.log');
  logStream = fs.createWriteStream(logFile, { flags: 'a', encoding: 'utf-8' });

  log('INFO', '========== Electron 启动 ==========');
  log('INFO', `日志目录: ${logDir}`);
  log('INFO', `日志文件: ${logFile}`);
  log('INFO', `isPackaged: ${app.isPackaged}`);
  log('INFO', `resourcesPath: ${process.resourcesPath}`);
  log('INFO', `userData: ${app.getPath('userData')}`);
  log('INFO', `cwd: ${process.cwd()}`);
  log('INFO', `process.argv: ${JSON.stringify(process.argv)}`);
}
