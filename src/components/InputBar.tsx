import React, { useState, useRef, useCallback } from 'react';
import { IconArrowUp, IconPaperclip, IconPhoto } from '@tabler/icons-react';
import { useApp, generateImageId, compressImage, generateThumbnail } from '../App';
import type { ImageAttachment } from '../App';

export function InputBar() {
  const {
    sendMessage, currentModel, availableModels,
    modelDropdownOpen, toggleModelDropdown, closeModelDropdown, selectModel,
  } = useApp();

  const [text, setText] = useState('');
  const [uploadedImages, setUploadedImages] = useState<ImageAttachment[]>([]);
  const [uploadedFiles, setUploadedFiles] = useState<File[]>([]);
  const [isProcessing, setIsProcessing] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const handleSend = useCallback(async () => {
    if (isProcessing) return;
    if (!text.trim() && uploadedImages.length === 0 && uploadedFiles.length === 0) return;
    setIsProcessing(true);
    await sendMessage(text.trim(), uploadedImages, uploadedFiles);
    setText('');
    setUploadedImages([]);
    setUploadedFiles([]);
    setIsProcessing(false);
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
    }
  }, [text, uploadedImages, uploadedFiles, isProcessing, sendMessage]);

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
          setUploadedFiles(prev => [...prev, file]);
        }
      } else {
        setUploadedFiles(prev => [...prev, file]);
      }
    }
  }, []);

  const removeImage = useCallback((index: number) => {
    setUploadedImages(prev => prev.filter((_, i) => i !== index));
  }, []);

  const removeFile = useCallback((index: number) => {
    setUploadedFiles(prev => prev.filter((_, i) => i !== index));
  }, []);

  return (
    <div className="input-area">
      {/* Upload previews */}
      {(uploadedImages.length > 0 || uploadedFiles.length > 0) && (
        <div className="upload-files">
          {uploadedImages.map((img, i) => (
            <div key={i} className="upload-file upload-image-preview">
              <span className="upload-thumb" style={{ backgroundImage: `url(data:image/${img.format};base64,${img.thumbnail})` }} />
              <span className="upload-image-size">{`${img.width}×${img.height}`}</span>
              <span className="remove-file" onClick={() => removeImage(i)}>✕</span>
            </div>
          ))}
          {uploadedFiles.map((file, i) => (
            <div key={i} className="upload-file">
              <span>📎</span>
              <span>{file.name}</span>
              <span className="remove-file" onClick={() => removeFile(i)}>✕</span>
            </div>
          ))}
        </div>
      )}

      {/* Input */}
      <div className="input-wrapper">
        <textarea
          id="message-input"
          ref={textareaRef}
          placeholder="输入消息..."
          rows={1}
          value={text}
          onChange={handleAutoResize}
          onKeyDown={handleKeyDown}
        />
        <div className="input-actions">
          <button className="input-btn" title="上传文件" onClick={() => fileInputRef.current?.click()}>
            <IconPaperclip size={15} stroke={1.5} />
          </button>
          <button className="input-btn" title="截图" onClick={() => {}}>
            <IconPhoto size={15} stroke={1.5} />
          </button>
          <button className="input-btn send" title="发送" onClick={handleSend} disabled={isProcessing}>
            <IconArrowUp size={15} stroke={1.5} color="#E8E6FA" />
          </button>
        </div>
      </div>

      {/* Model selector */}
      <div className="model-selector">
        <span className="model-current" onClick={toggleModelDropdown}>
          {currentModel || '加载中...'}
        </span>
        <div className={`model-dropdown ${modelDropdownOpen ? 'open' : ''}`}>
          {availableModels.map(m => (
            <div
              key={m}
              className={`model-option ${m === currentModel ? 'active' : ''}`}
              onClick={() => selectModel(m)}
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
        multiple
        style={{ display: 'none' }}
        onChange={handleFileSelect}
      />
    </div>
  );
}
