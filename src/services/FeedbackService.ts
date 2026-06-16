import { UserProfile } from '../types';
import { FeedbackData, FeedbackFactory } from '../components/feedback/FeedbackFactory';
import { AIAgentService } from './AIAgentService';

export interface BehaviorData {
  action: string;
  element?: string;
  duration?: number;
  timestamp: number;
  metadata?: any;
}

/**
 * FeedbackService - 对接后端自适应调整 API
 * 本地做快速状态检测，后端做深度分析和调整建议
 */
export const FeedbackService = {
  async analyzeBehavior(behaviors: BehaviorData[], userProfile: UserProfile | null): Promise<FeedbackData | null> {
    if (!behaviors || behaviors.length === 0) return null;

    // 1. 本地快速状态检测（低延迟）
    const localFeedback = FeedbackService._localAnalysis(behaviors, userProfile);
    
    // 2. 异步发送行为上下文到后端获取深度调整建议
    try {
      const recentActions = behaviors.slice(-5).map(b => b.action);
      const wrongCount = recentActions.filter(a => a === 'wrong_answer' || a === 'struggle_quiz').length;
      const fastCompletes = behaviors.filter(b => b.action === 'complete_goal' && b.duration && b.duration < 10).length;
      const idleMinutes = behaviors.some(b => b.action === 'idle_long') ? 5 : 0;
      
      const context = {
        consecutive_wrong: wrongCount,
        idle_minutes: idleMinutes,
        speed_ratio: fastCompletes > 0 ? 0.2 : 1.0,
        recent_actions: recentActions,
      };

      const result = await AIAgentService.getAdaptiveFeedback(context);
      if (result.hasAdjustment && result.actions.length > 0) {
        const action = result.actions[0];
        return FeedbackFactory.createFeedback(
          'intervention',
          FeedbackService._actionToMessage(action),
          FeedbackService._actionToButtons(action),
          action.rule === 'score_drop' ? 'urgent' : 'calm',
        );
      }
    } catch (e) {
      // 后端调用失败，使用本地反馈
    }

    return localFeedback;
  },

  /** 本地快速分析（低延迟，作为后端调用的补充） */
  _localAnalysis(behaviors: BehaviorData[], userProfile: UserProfile | null): FeedbackData | null {
    const recentActions = behaviors.map(b => b.action);
    const last5Actions = recentActions.slice(-5);

    // 挂机检测
    if (recentActions.includes('idle_long')) {
      return FeedbackFactory.createFeedback(
        'intervention',
        `你好像离开学习状态有一会儿了。是累了吗？我们可以放松一下，或者开启一个"限时挑战"来找回状态？`,
        [
          { label: '深度放松', actionType: 'START_REST', primary: true },
          { label: '玩个小游戏', actionType: 'PLAY_GAME' },
          { label: '继续学习', actionType: 'NAVIGATE', payload: 'CONTINUE' }
        ],
        'calm'
      );
    }

    // 挣扎检测
    const wrongCount = last5Actions.filter(a => a === 'wrong_answer' || a === 'struggle_quiz').length;
    if (wrongCount >= 2) {
      return FeedbackFactory.createFeedback(
        'intervention',
        '看起来这部分内容有点挑战性。要不要换个学习方式？',
        [
          { label: '快速抽测', actionType: 'QUICK_CHECK', primary: true },
          { label: '查看学习进度', actionType: 'SHOW_PROGRESS' },
          { label: '我自己再试试', actionType: 'NAVIGATE', payload: 'CONTINUE' }
        ],
        'urgent'
      );
    }

    // 连续成就
    if (recentActions.filter(a => a === 'complete_goal').length >= 3) {
      return FeedbackFactory.createFeedback(
        'achievement',
        '势如破竹！你已经连续攻克了多个难点。',
        [
          { label: '开启限时挑战', actionType: 'CUSTOM', payload: 'CHALLENGE', primary: true },
          { label: '查看我的排名', actionType: 'SHOW_PROGRESS' },
          { label: '保持节奏', actionType: 'NAVIGATE', payload: 'CONTINUE' }
        ],
        'celebration'
      );
    }

    // 偶尔鼓励
    if (Math.random() > 0.9) {
      const messages = [
        '保持专注，你正在变得更强！',
        '学习就像马拉松，稳扎稳打最重要。',
        '你今天的进步已经超过了 80% 的学习者！'
      ];
      return FeedbackFactory.createFeedback(
        'encouragement',
        messages[Math.floor(Math.random() * messages.length)]
      );
    }

    return null;
  },

  _actionToMessage(action: any): string {
    const messages: Record<string, string> = {
      'struggle_detected': '看起来这部分内容有点挑战性，我们先回顾一下基础吧。',
      'rush_detected': '你完成得非常快！来个深度检测确保真正掌握了？',
      'idle_detected': '离开了一会儿？来个快速小测验热热身？',
      'score_drop': '最近的成绩有所下降，今日计划已调整：优先巩固薄弱点。',
      'mastery_jump': '你掌握得很好！今日额外解锁新知识点。',
      'review_backlog': '你有待复习的知识点，今日优先巩固。',
    };
    return messages[action.rule] || 'AI 建议调整学习策略。';
  },

  _actionToButtons(action: any): any[] {
    const buttonsMap: Record<string, any[]> = {
      'struggle_detected': [
        { label: '回顾基础', actionType: 'QUICK_CHECK', primary: true },
        { label: '继续学习', actionType: 'NAVIGATE', payload: 'CONTINUE' },
      ],
      'rush_detected': [
        { label: '深度检测', actionType: 'QUICK_CHECK', primary: true },
        { label: '继续', actionType: 'NAVIGATE', payload: 'CONTINUE' },
      ],
      'idle_detected': [
        { label: '快速测验', actionType: 'QUICK_CHECK', primary: true },
        { label: '休息一下', actionType: 'START_REST' },
      ],
      'score_drop': [
        { label: '开始复习', actionType: 'NAVIGATE', payload: 'LEARN', primary: true },
      ],
      'mastery_jump': [
        { label: '继续学习', actionType: 'NAVIGATE', payload: 'CONTINUE', primary: true },
      ],
      'review_backlog': [
        { label: '开始复习', actionType: 'NAVIGATE', payload: 'LEARN', primary: true },
      ],
    };
    return buttonsMap[action.rule] || [
      { label: '好的', actionType: 'NAVIGATE', payload: 'CONTINUE', primary: true },
    ];
  },
};
