import { httpClient } from './httpClient';

// ===== 类型定义 =====

export interface PathDocument {
  id: string;
  nodeId: string;
  title: string;
  sortOrder: number;
  isCompleted: boolean;
}

export interface LearningPath {
  id: string;
  kbId: string;
  title: string;
  status: string;
  documents: PathDocument[];
}

export interface MicroGoal {
  id: string;
  documentId: string;
  title: string;
  content: string;
  isCompleted: boolean;
  sortOrder: number;
}

export type CardType = 'original' | 'ppt' | 'animation' | 'summary';

export interface KnowledgeCard {
  id: string;
  goalId: string;
  cardType: CardType;
  title: string;
  html: string;
  sortOrder: number;
}

export interface GoalCards {
  original: KnowledgeCard[];
  ppt: KnowledgeCard[];
  animation: KnowledgeCard[];
  summary: KnowledgeCard[];
}

// ===== 学习计划类型 =====

export interface DailyPlanItem {
  nodeId: string;
  nodeTitle: string;
  type: 'learn' | 'review';
  estimatedMinutes: number;
  description: string;
}

export interface DailyPlan {
  date: string;
  dayNumber: number;
  totalMinutes: number;
  items: DailyPlanItem[];
  summary: string;
}

export interface StudyPlan {
  id: string;
  kbId: string;
  title: string;
  totalDays: number;
  dailyMinutes: number;
  startDate: string;
  endDate: string;
  overallGoal: string;
  phases: { name: string; days: string; description: string }[];
  dailyPlans: DailyPlan[];
  status: string;
}

// ===== 卡片类型配置 =====

export const CARD_TYPE_CONFIG: Record<CardType, { label: string; icon: string; color: string }> = {
  original: { label: '原文', icon: '📄', color: 'bg-blue-500' },
  ppt: { label: '通透讲解', icon: '🎓', color: 'bg-indigo-500' },
  animation: { label: '动画演示', icon: '🎬', color: 'bg-purple-500' },
  summary: { label: '总结', icon: '📝', color: 'bg-green-500' },
};

export const CARD_TYPE_ORDER: CardType[] = ['original', 'ppt', 'animation', 'summary'];

/**
 * 智能学习路径服务
 * 对接后端 /api/learning-path 接口
 */
export const LearningPathService = {
  /**
   * 获取用户当前活跃的学习路径
   * @api {get} /api/learning-path/active
   */
  async getActivePath(): Promise<LearningPath | null> {
    try {
      const result = await httpClient<LearningPath>('/api/learning-path/active');
      return result && result.id ? result : null;
    } catch {
      return null;
    }
  },

  /**
   * 生成知识库级别的整体学习路径（一次性生成路径+大任务+小任务）
   * @api {post} /api/learning-path/generate
   */
  async generateKBPath(kbId: string): Promise<LearningPath> {
    return httpClient<LearningPath>('/api/learning-path/generate', {
      method: 'POST',
      body: { kbId },
    });
  },

  /**
   * 获取已有学习路径
   * @api {get} /api/learning-path/path/:pathId
   */
  async getPath(pathId: string): Promise<LearningPath> {
    return httpClient<LearningPath>(`/api/learning-path/path/${pathId}`);
  },

  /**
   * 获取大任务下的小任务列表（已持久化）
   * @api {get} /api/learning-path/documents/:documentId/goals
   */
  async getDocumentGoals(documentId: string): Promise<MicroGoal[]> {
    return httpClient<MicroGoal[]>(`/api/learning-path/documents/${documentId}/goals`);
  },

  /**
   * 获取小任务的4类知识卡片（按类分组）
   * @api {get} /api/learning-path/goals/:goalId/cards
   */
  async getGoalCards(goalId: string): Promise<GoalCards> {
    return httpClient<GoalCards>(`/api/learning-path/goals/${goalId}/cards`);
  },

  /**
   * 标记小任务完成
   * @api {post} /api/learning-path/goals/:goalId/complete
   */
  async completeGoal(goalId: string): Promise<{ success: boolean; documentCompleted: boolean }> {
    return httpClient<{ success: boolean; documentCompleted: boolean }>(`/api/learning-path/goals/${goalId}/complete`, {
      method: 'POST',
    });
  },

  /**
   * 针对小任务的 AI 答疑
   * @api {post} /api/learning-path/goals/:goalId/qa
   */
  async askQuestion(goalId: string, message: string, history: any[]): Promise<{ reply: string }> {
    return httpClient<{ reply: string }>(`/api/learning-path/goals/${goalId}/qa`, {
      method: 'POST',
      body: { message, history },
    });
  },

  /**
   * 保存学习笔记
   * @api {post} /api/learning-path/goals/:goalId/notes
   */
  async saveNote(goalId: string, content: string): Promise<{ success: boolean; noteNodeId: string; message: string }> {
    return httpClient<{ success: boolean; noteNodeId: string; message: string }>(`/api/learning-path/goals/${goalId}/notes`, {
      method: 'POST',
      body: { content },
    });
  },

  /**
   * 生成学习计划
   * @api {post} /api/learning-path/plan/generate
   */
  async generateStudyPlan(kbId: string, dailyMinutes: number = 30, preferredTime: string = 'morning'): Promise<StudyPlan> {
    return httpClient<StudyPlan>('/api/learning-path/plan/generate', {
      method: 'POST',
      body: { kbId, dailyMinutes, preferredTime },
    });
  },

  /**
   * 获取学习计划
   * @api {get} /api/learning-path/plan/:kbId
   */
  async getStudyPlan(kbId: string): Promise<StudyPlan> {
    return httpClient<StudyPlan>(`/api/learning-path/plan/${kbId}`);
  },

  /**
   * 删除学习路径
   * @api {delete} /api/learning-path/path/:pathId
   */
  async deletePath(pathId: string): Promise<{ success: boolean; message: string }> {
    return httpClient<{ success: boolean; message: string }>(`/api/learning-path/path/${pathId}`, {
      method: 'DELETE',
    });
  },
};
