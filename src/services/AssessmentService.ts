import { httpClient } from './httpClient';

export interface QuizQuestionDTO {
  id: string;
  type: 'single_choice' | 'multiple_choice' | 'fill_in_blank';
  content: string;
  options?: string[];
  difficulty: number; // 1-5
  errorProneLevel: number; // 1-5
  importanceLevel: number; // 1-5
  timeLimit: number; // seconds
}

export interface QuizSession {
  sessionId: string;
  totalTimeLimit: number;
  questions: QuizQuestionDTO[];
}

export interface QuizVerifyResponse {
  isCorrect: boolean;
  correctAnswer: string[];
  explanation: string;
}

export interface QuizReport {
  score: number;
  summary: string;
  correctCount: number;
  totalCount: number;
}

export interface ChatReport {
  score: number;
  summary: string;
  strengths: string[];
  weaknesses: string[];
  detailedAnalysis: string;
  suggestedReviewNodes: string[];
}

export type DifficultyLevel = 'easy' | 'medium' | 'hard';

/**
 * 考察模块服务
 * 对接后端 /api/assessment 接口
 */
export const AssessmentService = {
  // ==========================================
  // 1. 题目闯关模式 (Quiz Mode)
  // ==========================================

  /**
   * 生成闯关题目
   * @api {post} /api/assessment/quiz/generate
   */
  async generateQuiz(documentIds: string[], difficultyLevel: DifficultyLevel = 'medium', questionCount: number = 5): Promise<QuizSession> {
    return httpClient<QuizSession>('/api/assessment/quiz/generate', {
      method: 'POST',
      body: { documentIds, difficultyLevel, questionCount },
    });
  },

  /**
   * 验证单道题目答案并获取解析
   * @api {post} /api/assessment/quiz/verify
   */
  async verifyQuizAnswer(sessionId: string, questionId: string, userAnswer: string[]): Promise<QuizVerifyResponse> {
    return httpClient<QuizVerifyResponse>('/api/assessment/quiz/verify', {
      method: 'POST',
      body: { questionId, userAnswer },
    });
  },

  /**
   * 提交最终答题结果
   * @api {post} /api/assessment/quiz/submit
   */
  async submitQuiz(sessionId: string, answers: any[]): Promise<QuizReport> {
    return httpClient<QuizReport>('/api/assessment/quiz/submit', {
      method: 'POST',
      body: { sessionId, answers },
    });
  },

  // ==========================================
  // 2. 费曼学习法 & 对话考官模式 (Feynman & Interview Modes)
  // ==========================================

  /**
   * 初始化对话会话
   * @api {post} /api/assessment/chat/start
   */
  async startChat(mode: 'feynman' | 'interview', documentIds: string[], difficultyLevel: DifficultyLevel = 'medium'): Promise<{ sessionId: string, initialMessage: string, timeLimitPerTurn: number }> {
    return httpClient<{ sessionId: string, initialMessage: string, timeLimitPerTurn: number }>('/api/assessment/chat/start', {
      method: 'POST',
      body: { mode, documentIds, difficultyLevel },
    });
  },

  /**
   * 发送对话消息
   * @api {post} /api/assessment/chat/message
   */
  async sendChatMessage(sessionId: string, message: string, isTimeout: boolean = false): Promise<{ reply: string, suggestEnd: boolean }> {
    return httpClient<{ reply: string, suggestEnd: boolean }>('/api/assessment/chat/message', {
      method: 'POST',
      body: { sessionId, message, isTimeout },
    });
  },

  /**
   * 结束对话并获取全面解析
   * @api {post} /api/assessment/chat/end
   */
  async endChatAndGetReport(sessionId: string): Promise<ChatReport> {
    return httpClient<ChatReport>('/api/assessment/chat/end', {
      method: 'POST',
      body: { sessionId },
    });
  }
};
