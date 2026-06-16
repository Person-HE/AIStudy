import { httpClient } from './httpClient';

export interface UserProfile {
  id: string;
  name: string;
  email: string;
  avatar: string;
  learningStatus: {
    role: string;
    currentLevel: string;
    primaryGoal: string;
  };
  painPoints: string[];
  schedule: {
    availableDays: string[];
    dailyHours: number;
    preferredTime: string;
  };
  preferences: {
    learningStyle: string;
    difficultyPreference: string;
  };
}

/**
 * 用户服务
 * 对接后端 /api/user 接口
 */
export const UserService = {
  /**
   * 获取用户资料
   * @api {get} /api/user/profile
   */
  async getUserProfile(): Promise<UserProfile> {
    return httpClient<UserProfile>('/api/user/profile');
  },

  /**
   * 更新用户资料
   * @api {patch} /api/user/profile
   */
  async updateUserProfile(data: Partial<UserProfile>): Promise<{ success: boolean; profile: UserProfile }> {
    const profile = await httpClient<UserProfile>('/api/user/profile', {
      method: 'PATCH',
      body: data,
    });
    return { success: true, profile };
  }
};
