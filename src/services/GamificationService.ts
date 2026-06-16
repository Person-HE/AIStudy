import { httpClient } from './httpClient';

export interface UserRank {
  id: string;
  name: string;
  points: number;
  level: number;
  avatar?: string;
  isCurrentUser?: boolean;
}

/**
 * GamificationService - 全部对接后端，删除 mock
 */
export const GamificationService = {
  /** 从后端获取积分数据 */
  async fetchGamificationState(): Promise<{ points: number; level: number; comboCount: number }> {
    try {
      // 通过 behavior API 获取最新积分
      const data = await httpClient<any>('/api/behavior/state');
      return {
        points: data.points || 0,
        level: data.level || 1,
        comboCount: data.comboCount || 0,
      };
    } catch {
      return { points: 0, level: 1, comboCount: 0 };
    }
  },

  /** 记录行为并获取积分 */
  async logAction(actionType: string, metadata?: any): Promise<{ points: number; level: number } | null> {
    try {
      const data = await httpClient<any>('/api/behavior/log', {
        method: 'POST',
        body: { actionType, metadata },
      });
      return { points: data.points || 0, level: data.level || 1 };
    } catch {
      return null;
    }
  },

  /** 获取排行榜（从后端） */
  async getLeaderboard(limit: number = 10): Promise<UserRank[]> {
    try {
      const data = await httpClient<any>(`/api/behavior/leaderboard?limit=${limit}`);
      return data.leaderboard || [];
    } catch {
      return [];
    }
  },

  calculateLevel: (points: number) => {
    if (points <= 0) return 1;
    return Math.floor(Math.sqrt(points / 100)) + 1;
  },

  getPointValue: (action: string): number => {
    const values: Record<string, number> = {
      'complete_goal': 50,
      'correct_answer': 20,
      'save_note': 10,
      'view_node': 5,
      'finish_rest': 15,
      'win_game': 30,
      'wrong_answer': -5,
      'idle_long': -10,
      'skip_challenge': -15,
      'rushing_detected': -20,
      'struggle_quiz': -2,
    };
    return values[action] || 0;
  },
};
