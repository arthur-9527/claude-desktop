/**
 * 统一 ID 生成
 *
 * 使用 crypto.getRandomValues 生成密码级随机 ID，避免碰撞。
 * 替代原来分散在 3 处的不同策略（Date.now、计数器、crypto）。
 */

export function generateId(prefix: string): string {
  const arr = new Uint8Array(6);
  crypto.getRandomValues(arr);
  return `${prefix}_${Array.from(arr).map(b => b.toString(16).padStart(2, '0')).join('')}`;
}
