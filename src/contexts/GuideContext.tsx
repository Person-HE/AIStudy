import React, { createContext, useContext, useState, useCallback, useRef, useEffect } from 'react';
import { GuideService, GuideState, ApiCall } from '../services/GuideService';

// ── Shared state: AI results passed to pages ──
interface AiPendingData {
  apiCall: ApiCall;
  result: unknown;
  timestamp: number;
}

interface GuideContextValue {
  guideState: GuideState | null;
  isActive: boolean;
  isMinimized: boolean;
  loading: boolean;

  startGuide: (kbId?: string) => Promise<void>;
  advanceGuide: () => Promise<void>;
  confirmStep: (note?: string) => Promise<void>;
  skipStep: (reason?: string) => Promise<void>;
  toggleMinimize: () => void;

  // AI execution result — pages read from here
  pendingData: AiPendingData | null;
  consumePendingData: () => AiPendingData | null;
}

const GuideContext = createContext<GuideContextValue | null>(null);

export function useGuide(): GuideContextValue {
  const ctx = useContext(GuideContext);
  if (!ctx) throw new Error('useGuide must be used within GuideProvider');
  return ctx;
}

/**
 * Pages call this to check if AI already fetched data for them.
 * Returns the result and clears it (one-time read).
 */
export function useAiPendingData<T>(): T | null {
  const ctx = useContext(GuideContext);
  if (!ctx) return null;
  const data = ctx.consumePendingData();
  return (data?.result as T) || null;
}

export function GuideProvider({ children }: { children: React.ReactNode }) {
  const [guideState, setGuideState] = useState<GuideState | null>(null);
  const [isMinimized, setIsMinimized] = useState(false);
  const [loading, setLoading] = useState(false);
  const [pendingData, setPendingData] = useState<AiPendingData | null>(null);
  const consumedRef = useRef(false);

  const isActive = guideState !== null &&
    guideState.currentStep !== 'DONE' &&
    guideState.currentStep !== 'INIT';

  // ── Execute AI-decided API call ──
  const executeAiApiCall = useCallback(async (apiCall: ApiCall | null) => {
    if (!apiCall || apiCall.endpoint === 'NONE') return;
    try {
      const result = await GuideService.executeApiCall(apiCall);
      setPendingData({ apiCall, result, timestamp: Date.now() });
      consumedRef.current = false;
    } catch (err) {
      console.error('AI API call failed:', apiCall.endpoint, err);
    }
  }, []);

  const consumePendingData = useCallback((): AiPendingData | null => {
    if (consumedRef.current) return null;
    consumedRef.current = true;
    const data = pendingData;
    // Clear after a short delay so the page has time to read
    setTimeout(() => setPendingData(null), 100);
    return data;
  }, [pendingData]);

  // ── Guide session ──
  const processState = useCallback(async (state: GuideState) => {
    setGuideState(state);
    // Auto-execute AI API call
    if (state.apiCall) {
      await executeAiApiCall(state.apiCall);
    }
  }, [executeAiApiCall]);

  const startGuide = useCallback(async (kbId?: string) => {
    setLoading(true);
    try {
      const state = await GuideService.start(kbId);
      await processState(state);
    } catch (err) {
      console.error('Failed to start guide:', err);
    } finally {
      setLoading(false);
    }
  }, [processState]);

  const advanceGuide = useCallback(async () => {
    setLoading(true);
    try {
      const state = await GuideService.advance();
      await processState(state);
    } catch (err) {
      console.error('Failed to advance:', err);
    } finally {
      setLoading(false);
    }
  }, [processState]);

  const confirmStep = useCallback(async (note?: string) => {
    setLoading(true);
    try {
      const state = await GuideService.confirm(note);
      await processState(state);
    } catch (err) {
      console.error('Failed to confirm:', err);
    } finally {
      setLoading(false);
    }
  }, [processState]);

  const skipStep = useCallback(async (reason?: string) => {
    setLoading(true);
    try {
      const state = await GuideService.skip(reason);
      await processState(state);
    } catch (err) {
      console.error('Failed to skip:', err);
    } finally {
      setLoading(false);
    }
  }, [processState]);

  const toggleMinimize = useCallback(() => setIsMinimized(p => !p), []);

  // ── Navigate when AI says to ──
  useEffect(() => {
    if (!guideState?.targetPage || guideState.targetPage === 'NONE') return;
    const moduleMap: Record<string, string> = {
      '/today': 'TODAY', '/kb': 'KB', '/kb/graph': 'KB',
      '/learning': 'LEARN', '/assessment': 'EXAM',
      '/my-learning': 'MY_LEARNING', '/onboarding': 'ONBOARDING',
    };
    const target = guideState.targetPage.startsWith('/learning/')
      ? 'LEARN'
      : moduleMap[guideState.targetPage] || null;
    if (target) {
      window.dispatchEvent(new CustomEvent('guide:navigate', { detail: { module: target } }));
    }
  }, [guideState?.targetPage]);

  // ── Heartbeat ──
  const heartbeatRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const pageStart = useRef(Date.now());

  useEffect(() => {
    if (!isActive) {
      if (heartbeatRef.current) clearInterval(heartbeatRef.current);
      return;
    }
    heartbeatRef.current = setInterval(async () => {
      try {
        await GuideService.heartbeat({
          currentPath: window.location.pathname,
          timeOnPage: Math.floor((Date.now() - pageStart.current) / 1000),
          scrollPercent: Math.min(100, Math.max(0,
            (window.scrollY / (document.documentElement.scrollHeight - window.innerHeight || 1)) * 100
          )),
        });
      } catch {}
    }, 15000);
    return () => { if (heartbeatRef.current) clearInterval(heartbeatRef.current); };
  }, [isActive]);

  return (
    <GuideContext.Provider value={{
      guideState, isActive, isMinimized, loading,
      startGuide, advanceGuide, confirmStep, skipStep, toggleMinimize,
      pendingData, consumePendingData,
    }}>
      {children}
    </GuideContext.Provider>
  );
}
