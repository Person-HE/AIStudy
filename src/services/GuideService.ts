import { httpClient } from './httpClient';

export interface ApiCall {
  endpoint: string;
  method: string;
  params?: Record<string, string>;
  body?: Record<string, unknown>;
}

export interface GuideState {
  sessionId: string;
  currentStep: string;
  stepStatus: string;
  guideMessage: string;
  targetPage: string | null;
  actionHint: { selector: string; message: string } | null;
  estimatedDuration: number;
  completionScore: number;
  completedSteps: number;
  totalSteps: number;
  deadline: string | null;
  reminderCount: number;
  behaviorSignals: Record<string, unknown>;
  apiCall: ApiCall | null;
}

export interface TimelineEntry {
  step: string;
  status: string;
  index: number;
}

export const GuideService = {
  async start(kbId?: string): Promise<GuideState> {
    return httpClient<GuideState>('/api/guide/start', {
      method: 'POST',
      body: { kbId: kbId || null },
    });
  },

  async getState(): Promise<GuideState> {
    return httpClient<GuideState>('/api/guide/state');
  },

  async advance(): Promise<GuideState> {
    return httpClient<GuideState>('/api/guide/advance', { method: 'POST' });
  },

  async confirm(note?: string): Promise<GuideState> {
    return httpClient<GuideState>('/api/guide/confirm', {
      method: 'POST',
      body: { note: note || null },
    });
  },

  async skip(reason?: string): Promise<GuideState> {
    return httpClient<GuideState>('/api/guide/skip', {
      method: 'POST',
      body: { reason: reason || null },
    });
  },

  async heartbeat(data: {
    currentPath?: string;
    scrollPercent?: number;
    timeOnPage?: number;
    cardsViewed?: number;
    cardsTotal?: number;
    interactions?: number;
  }): Promise<{ success: boolean; completionScore: number }> {
    return httpClient('/api/guide/heartbeat', {
      method: 'POST',
      body: data,
    });
  },

  async action(actionType: string, data?: Record<string, unknown>): Promise<GuideState> {
    return httpClient<GuideState>('/api/guide/action', {
      method: 'POST',
      body: { actionType, data: data || {} },
    });
  },

  async remind(): Promise<GuideState> {
    return httpClient<GuideState>('/api/guide/remind', { method: 'POST' });
  },

  async getTimeline(): Promise<{ timeline: TimelineEntry[]; currentStepIndex: number }> {
    return httpClient('/api/guide/timeline');
  },

  /**
   * Execute an AI-decided API call and return the result.
   * This prevents pages from making duplicate API calls.
   */
  async executeApiCall(apiCall: ApiCall): Promise<unknown> {
    if (!apiCall || apiCall.endpoint === 'NONE') return null;
    const url = apiCall.endpoint;
    const options: Record<string, unknown> = {
      method: apiCall.method || 'GET',
    };
    if (apiCall.body && (apiCall.method === 'POST' || apiCall.method === 'PUT')) {
      options.body = apiCall.body;
    }
    return httpClient(url, options);
  },
};
