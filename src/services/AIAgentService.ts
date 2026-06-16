/**
 * AIAgentService - 统一入口，对接后端 API
 * 内部委托给各模块化服务
 */
import { ReviewService } from './ReviewService';
import { PlanService } from './PlanService';
import { DailyTaskService } from './DailyTaskService';
import { MasteryService } from './MasteryService';
import { StreakService } from './StreakService';
import { httpClient } from './httpClient';

export class AIAgentService {
  // ===== 伴学模式 =====
  static async startCompanion(kbId: string) {
    return httpClient<any>('/api/companion/start', { method: 'POST', body: { kbId } });
  }

  static async getCompanionState() {
    return httpClient<any>('/api/companion/state');
  }

  static async advanceCompanion(actionType?: string) {
    return httpClient<any>('/api/companion/advance', { method: 'POST', body: { actionType } });
  }

  static async companionAction(actionType: string, payload?: any) {
    return httpClient<{ success: boolean; state: any }>('/api/companion/action', { method: 'POST', body: { actionType, payload } });
  }

  static async settlement() {
    return httpClient<any>('/api/companion/settlement', { method: 'POST' });
  }

  // ===== 每日学习计划 =====
  static async generateDailyPlan(kbId: string) {
    return httpClient<{ message: string; nodesToLearn: string[]; estimatedMinutes: number }>('/api/companion/plan', { method: 'POST', body: { kbId } });
  }

  static async generateGapFillingContent(assessmentResults: any) {
    const data = await httpClient<{ gapNodes: any[] }>('/api/companion/gap-fill', { method: 'POST', body: { assessmentResults } });
    return data.gapNodes || [];
  }

  static async summarizeLearningJourney(kbId: string) {
    const data = await httpClient<{ summary: string }>('/api/companion/summarize', { method: 'POST', body: { kbId } });
    return data.summary;
  }

  static async reviewUserNote(noteContent: string, nodeId: string) {
    return httpClient<{ isAdequate: boolean; feedback: string }>('/api/companion/review-note', { method: 'POST', body: { nodeId, noteContent } });
  }

  static async generateKBSummary(kbId: string) {
    const data = await httpClient<{ summary: string }>('/api/companion/summarize', { method: 'POST', body: { kbId } });
    return data.summary;
  }

  static async generateDynamicFeedback(actionType: string, combo: number) {
    const data = await httpClient<{ success: boolean; state: any }>('/api/companion/action', { method: 'POST', body: { actionType, payload: { combo } } });
    return data.state?.lastFeedback || '';
  }

  // ===== SRS 间隔重复 =====
  static async getDueReviews(kbId?: string) {
    return ReviewService.getDueReviews(kbId);
  }

  static async submitReview(nodeId: string, quality: number, assessmentScore?: number, assessmentMode?: string) {
    return ReviewService.submitReview(nodeId, quality, assessmentScore, assessmentMode);
  }

  static async getForecast(days: number = 7) {
    return ReviewService.getForecast(days);
  }

  // ===== 学习计划 =====
  static async createStudyPlan(kbId: string, title: string, estimatedDays: number = 14) {
    return PlanService.createPlan(kbId, title, estimatedDays);
  }

  static async getActivePlan(kbId?: string) {
    return PlanService.getActivePlan(kbId);
  }

  static async pausePlan(planId: string) {
    return PlanService.pausePlan(planId);
  }

  static async resumePlan(planId: string) {
    return PlanService.resumePlan(planId);
  }

  // ===== 每日任务 =====
  static async getTodayTask() {
    return DailyTaskService.getTodayTask();
  }

  static async generateDailyTask() {
    return DailyTaskService.generateDailyTask();
  }

  static async startDailyTask(taskId: string) {
    return DailyTaskService.startTask(taskId);
  }

  static async completeTaskNode(taskId: string, nodeId: string, actualMinutes: number = 0) {
    return DailyTaskService.completeNode(taskId, nodeId, actualMinutes);
  }

  static async getCalendarData(year: number, month: number) {
    return DailyTaskService.getCalendarData(year, month);
  }

  // ===== 掌握度 =====
  static async getMastery(nodeId: string) {
    return MasteryService.getMastery(nodeId);
  }

  static async getKBMasteryOverview(kbId: string) {
    return MasteryService.getKBMasteryOverview(kbId);
  }

  // ===== 自适应调整 =====
  static async getAdaptiveFeedback(context: any) {
    return httpClient<{ actions: any[]; hasAdjustment: boolean }>('/api/adaptive/feedback', { method: 'POST', body: { context } });
  }

  static async acceptAdaptiveEvent(eventId: string, accepted: boolean, outcomeScore?: number) {
    return httpClient<any>(`/api/adaptive/events/${eventId}/accept`, { method: 'POST', body: { accepted, outcomeScore } });
  }

  // ===== 学习连续性 =====
  static async getStreak() {
    return StreakService.getStreak();
  }
}
