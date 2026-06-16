import { ReactNode } from 'react';

export type FeedbackType = 'encouragement' | 'warning' | 'achievement' | 'suggestion' | 'intervention';

export interface FeedbackAction {
  label: string;
  actionType: 'NAVIGATE' | 'OPEN_MODAL' | 'DISMISS' | 'CUSTOM' | 'PLAY_GAME' | 'START_REST' | 'QUICK_CHECK' | 'SHOW_PROGRESS' | 'ADJUST_DIFFICULTY' | 'SWITCH_MODE' | 'MOTIVATION';
  payload?: any;
  primary?: boolean;
}

export interface FeedbackData {
  id: string;
  type: FeedbackType;
  title: string;
  message: string;
  actions: FeedbackAction[];
  content?: ReactNode; // For rich content like mini-games
  variant?: 'default' | 'urgent' | 'celebration' | 'calm';
}

export class FeedbackFactory {
  static createFeedback(type: FeedbackType, message: string, customActions?: FeedbackAction[], variant: FeedbackData['variant'] = 'default'): FeedbackData {
    const id = Date.now().toString() + Math.random().toString(36).substring(7);
    
    switch (type) {
      case 'intervention':
        return {
          id,
          type,
          title: '小智建议',
          message,
          actions: customActions || [
            { label: '放松一下 (小游戏)', actionType: 'PLAY_GAME', primary: true },
            { label: '开启限时挑战', actionType: 'CUSTOM', payload: 'CHALLENGE' },
            { label: '继续学习', actionType: 'NAVIGATE', payload: 'CONTINUE' } // Changed from DISMISS to avoid penalty
          ],
          variant
        };
      case 'encouragement':
        return {
          id,
          type,
          title: '加油！',
          message,
          actions: customActions || [
            { label: '继续保持', actionType: 'DISMISS', primary: true }
          ],
          variant
        };
      case 'warning':
        return {
          id,
          type,
          title: '注意',
          message,
          actions: customActions || [
            { label: '向 AI 提问', actionType: 'NAVIGATE', payload: 'LEARN', primary: true },
            { label: '我能搞定', actionType: 'DISMISS' }
          ],
          variant
        };
      case 'achievement':
        return {
          id,
          type,
          title: '太棒了！',
          message,
          actions: customActions || [
            { label: '查看进度', actionType: 'OPEN_MODAL', payload: 'MAP', primary: true },
            { label: '继续', actionType: 'DISMISS' }
          ],
          variant: 'celebration'
        };
      case 'suggestion':
        return {
          id,
          type,
          title: '学习灵感',
          message,
          actions: customActions || [
            { label: '去看看', actionType: 'NAVIGATE', payload: 'KB', primary: true },
            { label: '稍后再说', actionType: 'DISMISS' }
          ],
          variant
        };
      default:
        return {
          id,
          type: 'encouragement',
          title: '提示',
          message,
          actions: [{ label: '知道啦', actionType: 'DISMISS', primary: true }],
          variant
        };
    }
  }
}
