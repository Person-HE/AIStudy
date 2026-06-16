export type Module = 'KB' | 'LEARN' | 'EXAM' | 'ONBOARDING' | 'CONTRACT' | 'MY_LEARNING' | 'TODAY';

export interface UserProfile {
  id?: string;
  name: string;
  email?: string;
  avatar?: string;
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

export interface KnowledgeBase {
  id: string;
  userId: string;
  title: string;
  description: string;
  createdAt: string;
  updatedAt: string;
}

export interface KBNode {
  id: string;
  kbId?: string;
  title: string;
  content: string;
  importance: number;
  difficulty: number;
  status: 'new' | 'learning' | 'mastered' | 'review' | 'pending';
  tags: string[];
  type?: string;
  children?: KBNode[];
  parentId?: string;
}

export interface LearningPlan {
  id: string;
  kbId: string;
  nodes: { nodeId: string; plannedDate: string; status: string; order: number }[];
  currentStepIndex: number;
}

export type CompanionStatus =
  | 'PLANNING'
  | 'LEARNING'
  | 'ASSESSING'
  | 'GAP_FILLING'
  | 'SUMMARY'
  | 'NOTE_CREATION'
  | 'NOTE_REVIEW'
  | 'SETTLEMENT'
  | 'DONE';

export interface CompanionState {
  isEnabled: boolean;
  currentFocus: string;
  lastFeedback: string;
  disciplineScore: number;
  status: CompanionStatus;
  assessmentScore?: number;
  learningSummary?: string;
  noteReview?: { isAdequate: boolean; feedback: string };
  gapNodes?: any[];
  learningCards?: any[];
  masteryLevel?: number;
  nextReviewDate?: string;
}

// ===== 新增类型 =====

export interface ReviewSchedule {
  nodeId: string;
  nextReview: string | null;
  retentionRate: number;
  repetition: number;
  interval: number;
  status: 'new' | 'learning' | 'matured' | 'lapsed';
}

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

export interface StreakData {
  currentStreak: number;
  longestStreak: number;
  totalStudyDays: number;
  weeklyGoal: number;
  weeklyProgress: number;
  lastStudyDate: string | null;
}

export interface CalendarDay {
  date: string;
  hasTask: boolean;
  status: string | null;
  completedCount: number;
  totalCount: number;
}

export interface AdaptiveAction {
  rule: string;
  action: string;
  data: any;
  trigger_data: any;
}
