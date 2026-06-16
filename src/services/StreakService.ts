/**
 * 学习连续性服务
 * 对接后端 /api/streak 接口
 */
import { httpClient } from './httpClient';

export interface StreakData {
  currentStreak: number;
  longestStreak: number;
  totalStudyDays: number;
  weeklyGoal: number;
  weeklyProgress: number;
  lastStudyDate: string | null;
}

export const StreakService = {
  /** 获取连续学习数据 */
  async getStreak(): Promise<StreakData> {
    return httpClient('/api/streak');
  },
};
