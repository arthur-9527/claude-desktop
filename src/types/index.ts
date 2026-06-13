// ===== 核心类型定义 =====

/** 图片附件（上传用） */
export interface ImageAttachment {
  imageId: string;
  thumbnail: string;
  base64: string;
  width: number;
  height: number;
  format: string;
}

/** 图片显示数据 */
export interface ImageInfo {
  imageId: string;
  thumbnail: string;
  width: number;
  height: number;
  format: string;
  source?: string;
}

/** 消息结构 */
export interface Message {
  id: string;
  role: 'user' | 'assistant';
  text: string;
  files?: string[];
  images?: Array<{
    imageId: string;
    thumbnail: string;
    width: number;
    height: number;
    format: string;
    source?: string;
  }>;
  panelHtml?: Record<string, unknown>;
  durationMs?: number;
}

/** 审批数据 */
export interface ApprovalData {
  id: string;
  title: string;
  content: string;
  toolName: string;
}

/** WebSocket 连接状态 */
export type WsStatus = 'connecting' | 'connected' | 'error';

/** App Context 类型 */
export interface AppContextType {
  wsStatus: WsStatus;
  messages: Message[];
  statusHistory: string[];
  approvalData: ApprovalData | null;
  clearApproval: () => void;
  currentSessionId: string | null;
  currentModel: string;
  availableModels: string[];
  modelDropdownOpen: boolean;
  toggleModelDropdown: () => void;
  closeModelDropdown: () => void;
  selectModel: (model: string) => void;
  sendMessage: (text: string, images: ImageAttachment[], files: File[]) => void;
  handleQuickCommand: (cmd: string) => void;
  newSession: () => void;
  capabilitiesReady: boolean;
  isExecuting: boolean;
  interruptTask: () => void;
  showSettings: boolean;
  setShowSettings: (v: boolean) => void;
  showHistory: boolean;
  setShowHistory: (v: boolean) => void;
  scrollToBottomRef: React.RefObject<HTMLDivElement | null>;
}