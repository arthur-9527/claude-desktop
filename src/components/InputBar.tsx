import React, { useState, useRef, useCallback } from 'react';
import { IconArrowUp, IconPhoto, IconPlayerStop } from '@tabler/icons-react';
import { useApp } from '../context/AppContext';
import { generateImageId, compressImage, generateThumbnail } from '../utils/image';
import type { ImageAttachment } from '../types';

export function InputBar() {
  const {
    sendMessage, currentModel, availableModels,
    selectModel, isExecuting, interruptTask,
  } = useApp();

  const [text, setText] = useState('');
  const [uploadedImages, setUploadedImages] = useState<ImageAttachment[]>([]);
  const [isProcessing, setIsProcessing] = useState(false);
  const [modelDropdownOpen, setModelDropdownOpen] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const handleSend = useCallback(async () => {
    if (isProcessing || isExecuting) return;
    if (!text.trim() && uploadedImages.length === 0) return;
    setIsProcessing(true);
    await sendMessage(text.trim(), uploadedImages, []);
    setText('');
    setUploadedImages([]);
    setIsProcessing(false);
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
    }
  }, [text, uploadedImages, isProcessing, isExecuting, sendMessage]);

  const handleKeyDown = useCallback((e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  }, [handleSend]);

  const handleAutoResize = useCallback((e: React.ChangeEvent<HTMLTextAreaElement>) => {
    setText(e.target.value);
    e.target.style.height = 'auto';
    e.target.style.height = Math.min(e.target.scrollHeight, 120) + 'px';
  }, []);

  const handleFileSelect = useCallback(async (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files || []);
    await processFiles(files);
    e.target.value = '';
  }, []);

  const processFiles = useCallback(async (files: File[]) => {
    for (const file of files) {
      if (file.type.startsWith('image/')) {
        try {
          const compressed = await compressImage(file);
          const thumbnail = await generateThumbnail(compressed.base64);
          const imageId = generateImageId();
          setUploadedImages(prev => [...prev, {
            imageId, thumbnail,
            base64: compressed.base64,
            width: compressed.width,
            height: compressed.height,
            format: compressed.format,
          }]);
        } catch {
          // ignore invalid images
        }
      }
    }
  }, []);

  const removeImage = useCallback((index: number) => {
    setUploadedImages(prev => prev.filter((_, i) => i !== index));
  }, []);

  const handleSelectModel = useCallback((model: string) => {
    selectModel(model);
    setModelDropdownOpen(false);
  }, [selectModel]);

  return (
    <div className="input-area">
      {/* Upload previews */}
      {uploadedImages.length > 0 && (
        <div className="upload-files">
          {uploadedImages.map((img, i) => (
            <div key={i} className="upload-file upload-image-preview">
              <span className="upload-thumb" style={{ backgroundImage: `url(data:image/${img.format};base64,${img.thumbnail})` }} />
              <span className="upload-image-size">{`${img.width}×${img.height}`}</span>
              <span className="remove-file" onClick={() => removeImage(i)}>✕</span>
            </div>
          ))}
        </div>
      )}

      {/* Input */}
      <div className="input-wrapper">
        <textarea
          id="message-input"
          ref={textareaRef}
          placeholder={isExecuting ? 'AI 正在执行...' : '输入消息...'}
          rows={1}
          value={text}
          onChange={handleAutoResize}
          onKeyDown={handleKeyDown}
          disabled={isExecuting}
          style={isExecuting ? { opacity: 0.5 } : undefined}
        />
        <div className="input-actions">
          <button className="input-btn" title="上传图片" onClick={() => fileInputRef.current?.click()} disabled={isExecuting}>
            <IconPhoto size={15} stroke={1.5} />
          </button>
          {isExecuting ? (
            <button className="input-btn stop" title="打断" onClick={interruptTask}>
              <IconPlayerStop size={15} stroke={1.5} color="#FF6B6B" />
            </button>
          ) : (
            <button className="input-btn send" title="发送" onClick={handleSend} disabled={isProcessing}>
              <IconArrowUp size={15} stroke={1.5} color="#E8E6FA" />
            </button>
          )}
        </div>
      </div>

      {/* Model selector — 纯局部 UI 状态 */}
      <div className="model-selector">
        <span className="model-current" onClick={() => setModelDropdownOpen(prev => !prev)}>
          {currentModel || '加载中...'}
        </span>
        <div className={`model-dropdown ${modelDropdownOpen ? 'open' : ''}`}>
          {availableModels.map(m => (
            <div
              key={m}
              className={`model-option ${m === currentModel ? 'active' : ''}`}
              onClick={() => handleSelectModel(m)}
            >
              {m}
            </div>
          ))}
        </div>
      </div>

      <input
        ref={fileInputRef}
        type="file"
        id="file-input"
        accept="image/*"
        multiple
        style={{ display: 'none' }}
        onChange={handleFileSelect}
      />
    </div>
  );
}
