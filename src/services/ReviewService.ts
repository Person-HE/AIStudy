/**
 * SRS 间隔重复服务
 * 对接后端 /api/srs 接口
 */
import { httpClient } from './httpClient';

export interface ReviewItem {
  nodeId: string;
  nextReview: string | null;
  retentionRate: number;
  repetition: number;
  interval: number;
  status: string;
}

export interface ReviewSubmitResult {
  nextReviewDate: string;
  interval: number;
  easeFactor: number;
  masteryLevel: number;
  retentionRate: number;
  status: string;
}

export interface ForecastItem {
  date: string;
  reviewCount: number;
}

export const ReviewService = {
  /** 获取到期复习项 */
  async getDueReviews(kbId?: string): Promise<{ reviews: ReviewItem[]; totalCount: number }> {
    const query = kbId ? `?kbId=${kbId}` : '';
    return httpClient(`/api/srs/due-reviews${query}`);
  },

  /** 提交复习结果 */
  async submitReview(nodeId: string, quality: number, assessmentScore?: number, assessmentMode?: string): Promise<ReviewSubmitResult> {
    return httpClient('/api/srs/submit-review', {
      method: 'POST',
      body: { nodeId, quality, assessmentScore, assessmentMode },
    });
  },

  /** 获取复习预测 */
  async getForecast(days: number = 7): Promise<{ forecast: ForecastItem[] }> {
    return httpClient(`/api/srs/forecast?days=${days}`);
  },
};
