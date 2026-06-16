/**
 * 掌握度服务
 * 对接后端 /api/mastery 接口
 */
import { httpClient } from './httpClient';

export interface MasteryResult {
  nodeId: string;
  overall: number;
  dimensions: {
    memory: number;
    understanding: number;
    application: number;
    retention: number;
  };
  level: string;
  nextAction: {
    action: string;
    reason: string;
  };
}

export interface KBMasteryOverview {
  kbId: string;
  totalNodes: number;
  statusDistribution: Record<string, number>;
  masteredRate: number;
  learningRate: number;
}

export const MasteryService = {
  /** 获取节点掌握度 */
  async getMastery(nodeId: string): Promise<MasteryResult> {
    return httpClient(`/api/mastery/${nodeId}`);
  },

  /** 获取知识库掌握度总览 */
  async getKBMasteryOverview(kbId: string): Promise<KBMasteryOverview> {
    return httpClient(`/api/mastery/kb/${kbId}/overview`);
  },
};
