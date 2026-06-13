/**
 * 桌面控制工具函数
 */

import { screen } from 'electron';

export function normalizeToPhysical(normX: number, normY: number): { x: number; y: number } {
  const { width, height } = screen.getPrimaryDisplay().size;
  const scaleFactor = screen.getPrimaryDisplay().scaleFactor;
  return {
    x: Math.round(width * scaleFactor * (normX / 1000)),
    y: Math.round(height * scaleFactor * (normY / 1000)),
  };
}
