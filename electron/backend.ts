/**
 * 后端进程管理
 *
 * Python 后端检测、启动、停止。
 */

import * as path from 'path';
import * as fs from 'fs';
import { spawn, ChildProcess } from 'child_process';
import http from 'http';
import { app } from 'electron';
import { log } from './logging';

// 后端配置
export const BACKEND_HOST = '127.0.0.1';
export const BACKEND_PORT = 8765;
export const BACKEND_HEALTH_URL = `http://${BACKEND_HOST}:${BACKEND_PORT}/health`;
export const BACKEND_WS_URL = `ws://${BACKEND_HOST}:${BACKEND_PORT}`;

let backendProcess: ChildProcess | null = null;

export function getBackendProcess(): ChildProcess | null {
  return backendProcess;
}

/**
 * 检测 Python 解释器
 * 优先级: resources/ai-backend/ai-backend.exe > .venv > venv > conda > 系统 python
 */
export function findPython(): { cmd: string; args: string[]; cwd: string } {
  if (app.isPackaged) {
    const packagedBackend = path.join(process.resourcesPath, 'ai-backend', 'ai-backend.exe');
    if (fs.existsSync(packagedBackend)) {
      log('INFO', `[Main] Using packaged backend: ${packagedBackend}`);
      return { cmd: packagedBackend, args: [], cwd: path.dirname(packagedBackend) };
    }
    log('WARN', `[Main] Packaged backend not found at: ${packagedBackend}`);
  }

  const projectDir = path.join(__dirname, '..');
  const backendDir = path.join(projectDir, 'backend');
  const moduleArgs = ['-m', 'backend.main'];

  // .venv (Windows)
  const venvPythonWin1 = path.join(backendDir, '.venv', 'Scripts', 'python.exe');
  if (process.platform === 'win32' && fs.existsSync(venvPythonWin1)) {
    log('INFO', `[Main] Using venv python: ${venvPythonWin1}`);
    return { cmd: venvPythonWin1, args: moduleArgs, cwd: projectDir };
  }

  // venv (Windows)
  const venvPythonWin2 = path.join(backendDir, 'venv', 'Scripts', 'python.exe');
  if (process.platform === 'win32' && fs.existsSync(venvPythonWin2)) {
    log('INFO', `[Main] Using venv python: ${venvPythonWin2}`);
    return { cmd: venvPythonWin2, args: moduleArgs, cwd: projectDir };
  }

  // .venv (Unix)
  const venvPythonUnix1 = path.join(backendDir, '.venv', 'bin', 'python');
  if (fs.existsSync(venvPythonUnix1)) {
    log('INFO', `[Main] Using venv python: ${venvPythonUnix1}`);
    return { cmd: venvPythonUnix1, args: moduleArgs, cwd: projectDir };
  }

  // venv (Unix)
  const venvPythonUnix2 = path.join(backendDir, 'venv', 'bin', 'python');
  if (fs.existsSync(venvPythonUnix2)) {
    log('INFO', `[Main] Using venv python: ${venvPythonUnix2}`);
    return { cmd: venvPythonUnix2, args: moduleArgs, cwd: projectDir };
  }

  // conda
  const condaPrefix = process.env.CONDA_PREFIX;
  if (condaPrefix && fs.existsSync(condaPrefix)) {
    const condaPythonWin = path.join(condaPrefix, 'python.exe');
    const condaPythonUnix = path.join(condaPrefix, 'bin', 'python');
    if (process.platform === 'win32' && fs.existsSync(condaPythonWin)) {
      log('INFO', `[Main] Using conda python: ${condaPythonWin}`);
      return { cmd: condaPythonWin, args: moduleArgs, cwd: projectDir };
    }
    if (fs.existsSync(condaPythonUnix)) {
      log('INFO', `[Main] Using conda python: ${condaPythonUnix}`);
      return { cmd: condaPythonUnix, args: moduleArgs, cwd: projectDir };
    }
  }

  // 系统 python
  const cmd = process.platform === 'win32' ? 'python' : 'python3';
  return { cmd, args: moduleArgs, cwd: projectDir };
}

export function startBackend(): Promise<void> {
  return new Promise((resolve, reject) => {
    const { cmd, args, cwd } = findPython();
    log('INFO', `[Main] Starting backend: ${cmd} ${args.join(' ')} (cwd=${cwd})`);

    const claudeConfigDir = app.isPackaged
      ? path.join(process.resourcesPath, '.claude')
      : path.join(cwd, 'backend', '.claude');

    log('INFO', `[Main] CLAUDE_CONFIG_DIR=${claudeConfigDir}`);
    log('INFO', `[Main] CLAUDE_CONFIG_DIR exists: ${fs.existsSync(claudeConfigDir)}`);

    backendProcess = spawn(cmd, args, {
      cwd,
      env: {
        ...process.env,
        CLAUDE_CONFIG_DIR: claudeConfigDir,
      },
      stdio: ['ignore', 'pipe', 'pipe'],
    });

    backendProcess.stdout?.on('data', (data) => {
      const text = data.toString().trim();
      log('INFO', `[Backend] ${text}`);
    });
    backendProcess.stderr?.on('data', (data) => {
      const text = data.toString().trim();
      log('ERROR', `[Backend ERR] ${text}`);
    });
    backendProcess.on('error', (err) => {
      log('ERROR', `[Main] Failed to start backend: ${err}`);
      reject(err);
    });
    backendProcess.on('exit', (code) => {
      log('INFO', `[Main] Backend exited with code ${code}`);
      backendProcess = null;
    });

    // 轮询健康检查
    const start = Date.now();
    const timeout = 30000;
    const poll = setInterval(() => {
      http.get(BACKEND_HEALTH_URL, (res) => {
        if (res.statusCode === 200) {
          clearInterval(poll);
          log('INFO', `[Main] Backend ready in ${Date.now() - start}ms`);
          resolve();
        }
      }).on('error', () => {
        if (Date.now() - start > timeout) {
          clearInterval(poll);
          reject(new Error('Backend startup timeout'));
        }
      });
    }, 500);
  });
}

export function stopBackend(): void {
  if (process.platform === 'win32') {
    if (backendProcess && !backendProcess.killed) {
      log('INFO', '[Main] Stopping backend gracefully...');
      try {
        backendProcess.kill('SIGTERM');
      } catch (e) {
        log('ERROR', `[Main] Failed to send SIGTERM to backend: ${e}`);
      }
    }

    // 等待最多 3 秒
    if (backendProcess && backendProcess.exitCode === null) {
      const startTime = Date.now();
      while (backendProcess && backendProcess.exitCode === null && Date.now() - startTime < 3000) {
        // busy-wait during shutdown
      }
    }

    // 强制终止
    try {
      log('INFO', '[Main] Force killing ai-backend.exe...');
      spawn('taskkill', ['/F', '/IM', 'ai-backend.exe'], { detached: true });
    } catch (e) {
      log('ERROR', `[Main] Failed to kill ai-backend.exe: ${e}`);
    }

    try {
      log('INFO', '[Main] Force killing llama-server.exe...');
      spawn('taskkill', ['/F', '/IM', 'llama-server.exe'], { detached: true });
    } catch (e) {
      log('ERROR', `[Main] Failed to kill llama-server.exe: ${e}`);
    }

    if (backendProcess) {
      const pid = backendProcess.pid;
      if (pid) {
        try {
          log('INFO', `[Main] Force killing process tree (PID: ${pid})...`);
          spawn('taskkill', ['/pid', String(pid), '/f', '/t'], { detached: true });
        } catch (e) {
          log('ERROR', `[Main] Failed to kill process tree: ${e}`);
        }
      }
    }

    backendProcess = null;
  } else {
    if (backendProcess && !backendProcess.killed) {
      log('INFO', '[Main] Stopping backend...');
      try {
        backendProcess.kill('SIGTERM');
      } catch (e) {
        log('ERROR', `[Main] Failed to kill backend: ${e}`);
      }
      backendProcess = null;
    }
  }
}
