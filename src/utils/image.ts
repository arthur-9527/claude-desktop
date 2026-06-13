/**
 * 图片工具函数
 *
 * 提供图片压缩、缩略图生成等前端图片处理能力。
 */

/**
 * 生成唯一图片 ID
 */
export function generateImageId(): string {
  const arr = new Uint8Array(12);
  crypto.getRandomValues(arr);
  return 'img_' + Array.from(arr).map(b => b.toString(16).padStart(2, '0')).join('');
}

/**
 * 压缩图片（限制分辨率 + 转 JPEG）
 */
export function compressImage(
  file: File,
  maxWidth = 1280,
  maxHeight = 720,
  quality = 0.8,
): Promise<{ base64: string; width: number; height: number; format: string }> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    const url = URL.createObjectURL(file);
    img.onload = () => {
      URL.revokeObjectURL(url);
      let { width, height } = img;
      if (width > maxWidth || height > maxHeight) {
        const ratio = Math.min(maxWidth / width, maxHeight / height);
        width = Math.round(width * ratio);
        height = Math.round(height * ratio);
      }
      const canvas = document.createElement('canvas');
      canvas.width = width;
      canvas.height = height;
      const ctx = canvas.getContext('2d')!;
      ctx.drawImage(img, 0, 0, width, height);
      const base64 = canvas.toDataURL('image/jpeg', quality);
      resolve({ base64: base64.split(',')[1], width, height, format: 'jpeg' });
    };
    img.onerror = () => { URL.revokeObjectURL(url); reject(new Error('图片加载失败')); };
    img.src = url;
  });
}

/**
 * 生成缩略图（限制 240px 宽度）
 */
export function generateThumbnail(base64Data: string, maxSize = 240, quality = 0.7): Promise<string> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => {
      let { width, height } = img;
      if (width > maxSize) {
        const ratio = maxSize / width;
        width = maxSize;
        height = Math.round(height * ratio);
      }
      const canvas = document.createElement('canvas');
      canvas.width = width;
      canvas.height = height;
      const ctx = canvas.getContext('2d')!;
      ctx.drawImage(img, 0, 0, width, height);
      resolve(canvas.toDataURL('image/jpeg', quality).split(',')[1]);
    };
    img.onerror = () => reject(new Error('缩略图生成失败'));
    img.src = `data:image/jpeg;base64,${base64Data}`;
  });
}

/**
 * 从 raw_message JSON 中解析图片列表
 */
export function parseImagesFromRaw(
  rawMessage?: string,
): Array<{
  imageId: string;
  thumbnail: string;
  width: number;
  height: number;
  format: string;
}> | undefined {
  if (!rawMessage) return undefined;
  try {
    const parsed = JSON.parse(rawMessage);
    if (parsed.images && Array.isArray(parsed.images) && parsed.images.length > 0) {
      return parsed.images.map((img: Record<string, unknown>) => ({
        imageId: (img.image_id as string) || '',
        thumbnail: (img.thumbnail as string) || '',
        width: (img.width as number) || 0,
        height: (img.height as number) || 0,
        format: (img.format as string) || 'webp',
      }));
    }
  } catch {}
  return undefined;
}