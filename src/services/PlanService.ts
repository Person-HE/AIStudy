/**
 * 学习计划服务
 * 对接后端 /api/plan 接口
 */
import { httpClient } from './httpClient';

export interface StudyPlan {
  planId: string;
  kbId: string;
  title: string;
  totalNodes: number;
  completedNodes: number;
  masteredNodes: number;
  currentPhase: string;
  status: string;
  estimatedDays: number;
  startDate: string | null;
  targetEndDate: string | null;
  progressPercent: number;
}

export const PlanService = {
  /** 创建学习计划 */
  async createPlan(kbId: string, title: string, estimatedDays: number = 14): Promise<StudyPlan> {
    return httpClient('/api/plan/create', {
      method: 'POST',
      body: { kbId, title, estimatedDays },
    });
  },

  /** 获取活跃计划 */
  async getActivePlan(kbId?: string): Promise<StudyPlan | null> {
    const query = kbId ? `?kbId=${kbId}` : '';
    try {
      return await httpClient(`/api/plan/active${query}`);
    } catch {
      return null;
    }
  },

  /** 暂停计划 */
  async pausePlan(planId: string): Promise<{ success: boolean }> {
    return httpClient(`/api/plan/${planId}/pause`, { method: 'POST' });
  },

  /** 恢复计划 */
  async resumePlan(planId: string): Promise<{ success: boolean }> {
    return httpClient(`/api/plan/${planId}/resume`, { method: 'POST' });
  },
};
