/**
 * 每日任务服务
 * 对接后端 /api/daily-task 接口
 */
import { httpClient } from './httpClient';

export interface DailyTask {
  taskId: string;
  taskDate: string;
  taskType: string;
  nodeIds: string[];
  priorityScores: number[];
  estimatedMinutes: number;
  status: string;
  completedNodeIds: string[];
  actualMinutes: number;
  progressPercent: number;
}

export interface CalendarDay {
  date: string;
  hasTask: boolean;
  status: string | null;
  completedCount: number;
  totalCount: number;
}

export const DailyTaskService = {
  /** 获取今日任务 */
  async getTodayTask(): Promise<DailyTask | null> {
    try {
      return await httpClient('/api/daily-task/today');
    } catch {
      return null;
    }
  },

  /** 生成今日任务 */
  async generateDailyTask(): Promise<DailyTask> {
    return httpClient('/api/daily-task/generate', { method: 'POST' });
  },

  /** 开始任务 */
  async startTask(taskId: string): Promise<{ success: boolean }> {
    return httpClient(`/api/daily-task/${taskId}/start`, { method: 'POST' });
  },

  /** 完成任务节点 */
  async completeNode(taskId: string, nodeId: string, actualMinutes: number = 0): Promise<DailyTask> {
    return httpClient(`/api/daily-task/${taskId}/complete`, {
      method: 'POST',
      body: { nodeId, actualMinutes },
    });
  },

  /** 获取日历数据 */
  async getCalendarData(year: number, month: number): Promise<{ calendar: CalendarDay[] }> {
    return httpClient(`/api/daily-task/calendar/${year}/${month}`);
  },
};
