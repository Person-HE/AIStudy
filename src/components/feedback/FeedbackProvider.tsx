import React, { createContext, useContext, useState, useEffect, useCallback, useRef } from 'react';
import { FeedbackToast } from './FeedbackToast';
import { FeedbackModal } from './FeedbackModal';
import { FeedbackData, FeedbackFactory } from './FeedbackFactory';
import { UserService } from '../../services/UserService';
import { FeedbackService } from '../../services/FeedbackService';
import { UserProfile } from '../../types';
import { AnimatePresence } from 'motion/react';

import { useGamification } from './GamificationProvider';

interface FeedbackContextType {
  trackBehavior: (action: string, metadata?: any) => void;
  trackMilestone: (action: string, metadata?: any) => void;
  showFeedback: (type: FeedbackData['type'], message: string, actions?: FeedbackData['actions'], variant?: FeedbackData['variant']) => void;
  onAction: (action: FeedbackData['actions'][0]) => void;
  setActionHandler: (handler: (action: FeedbackData['actions'][0]) => void) => void;
  triggerDebugFeedback: (type: 'IDLE' | 'STRUGGLE' | 'RUSH' | 'STREAK') => void;
}

const FeedbackContext = createContext<FeedbackContextType>({
  trackBehavior: () => {},
  trackMilestone: () => {},
  showFeedback: () => {},
  onAction: () => {},
  setActionHandler: () => {},
  triggerDebugFeedback: () => {}
});

export const useFeedback = () => useContext(FeedbackContext);

export const FeedbackProvider: React.FC<{children: React.ReactNode}> = ({ children }) => {
  const [behaviors, setBehaviors] = useState<any[]>([]);
  const [currentFeedback, setCurrentFeedback] = useState<FeedbackData | null>(null);
  const [currentIntervention, setCurrentIntervention] = useState<FeedbackData | null>(null);
  const [userProfile, setUserProfile] = useState<UserProfile | null>(null);
  const { addPoints } = useGamification();

  const idleTimerRef = useRef<NodeJS.Timeout | null>(null);
  const analysisTimerRef = useRef<NodeJS.Timeout | null>(null);
  const lastActivityRef = useRef<number>(Date.now());
  const lastActionTimeRef = useRef<number>(Date.now());
  const actionHandlerRef = useRef<(action: FeedbackData['actions'][0]) => void>(() => {});

  useEffect(() => {
    UserService.getUserProfile().then(profile => {
      if (profile && profile.name) {
        setUserProfile(profile);
      }
    });
  }, []);

  const showFeedback = useCallback((type: FeedbackData['type'], message: string, actions?: FeedbackData['actions'], variant: FeedbackData['variant'] = 'default') => {
    const feedback = FeedbackFactory.createFeedback(type, message, actions, variant);
    if (type === 'intervention' || type === 'warning' || type === 'suggestion') {
      setCurrentIntervention(feedback);
    } else {
      setCurrentFeedback(feedback);
    }
  }, []);

  // trackBehavior: only for behavioral analysis, NO points awarded
  const trackBehavior = useCallback((action: string, metadata?: any) => {
    const now = Date.now();
    const duration = Math.floor((now - lastActionTimeRef.current) / 1000);

    const newBehavior = {
      action,
      metadata,
      timestamp: now,
      duration: duration > 0 ? duration : undefined
    };

    setBehaviors(prev => [...prev.slice(-29), newBehavior]);
    lastActivityRef.current = now;
    lastActionTimeRef.current = now;
  }, []);

  // trackMilestone: ONLY fires for important learning events that deserve points
  const trackMilestone = useCallback((action: string, metadata?: any) => {
    const milestonePoints: Record<string, number> = {
      'complete_goal': 20,
      'correct_answer': 10,
      'save_note': 5,
    };

    const points = milestonePoints[action];
    if (points !== undefined) {
      const reasonMap: Record<string, string> = {
        'complete_goal': '达成目标',
        'correct_answer': '回答正确',
        'save_note': '记录笔记',
      };
      addPoints(points, reasonMap[action]);
    }

    // Also record as behavior for analysis
    trackBehavior(action, metadata);
  }, [addPoints, trackBehavior]);

  const handleAction = useCallback((action: FeedbackData['actions'][0]) => {
    if (action.actionType === 'DISMISS') {
      if (currentIntervention) {
        trackBehavior('skip_challenge');
      }
      setCurrentFeedback(null);
      setCurrentIntervention(null);
      return;
    }

    if (action.actionType === 'CUSTOM' && action.payload === 'CHALLENGE') {
      setCurrentIntervention(null);
      showFeedback('encouragement', '限时挑战已开始，加油！', undefined, 'default');
      return;
    }

    if (['PLAY_GAME', 'START_REST', 'QUICK_CHECK', 'SHOW_PROGRESS', 'MOTIVATION'].includes(action.actionType)) {
      trackBehavior('feedback_action_internal', { type: action.actionType });
      return;
    }

    actionHandlerRef.current(action);
    setCurrentFeedback(null);
    setCurrentIntervention(null);
  }, [trackBehavior, showFeedback, currentIntervention]);

  const setActionHandler = useCallback((handler: (action: FeedbackData['actions'][0]) => void) => {
    actionHandlerRef.current = handler;
  }, []);

  const triggerDebugFeedback = useCallback(async (type: 'IDLE' | 'STRUGGLE' | 'RUSH' | 'STREAK') => {
    let mockBehaviors: any[] = [];
    const now = Date.now();
    if (type === 'IDLE') mockBehaviors = [{ action: 'idle_long', timestamp: now }];
    if (type === 'STRUGGLE') mockBehaviors = [{ action: 'wrong_answer', timestamp: now }, { action: 'wrong_answer', timestamp: now }];
    if (type === 'RUSH') mockBehaviors = [{ action: 'complete_goal', duration: 1, timestamp: now }, { action: 'complete_goal', duration: 1, timestamp: now }];
    if (type === 'STREAK') mockBehaviors = [{ action: 'complete_goal', timestamp: now }, { action: 'complete_goal', timestamp: now }, { action: 'complete_goal', timestamp: now }];

    const feedback = await FeedbackService.analyzeBehavior(mockBehaviors, userProfile);
    if (feedback) {
      if (feedback.type === 'intervention' || feedback.type === 'warning' || feedback.type === 'suggestion') {
        setCurrentIntervention(feedback);
      } else {
        setCurrentFeedback(feedback);
      }
    }
  }, [userProfile]);

  // Periodic Intelligent Analysis (every 60 seconds, only if enough behaviors)
  useEffect(() => {
    analysisTimerRef.current = setInterval(async () => {
      if (behaviors.length >= 3) {
        const feedback = await FeedbackService.analyzeBehavior(behaviors, userProfile);
        if (feedback && !currentIntervention && !currentFeedback) {
          if (feedback.type === 'warning' && feedback.message.includes('完成得非常快')) {
            trackBehavior('rushing_detected');
          }

          if (feedback.type === 'intervention' || feedback.type === 'warning' || feedback.type === 'suggestion') {
            setCurrentIntervention(feedback);
          } else {
            setCurrentFeedback(feedback);
          }
        }
      }
    }, 60000); // Analyze every 60 seconds

    return () => {
      if (analysisTimerRef.current) clearInterval(analysisTimerRef.current);
    };
  }, [behaviors, userProfile, currentIntervention, currentFeedback, trackBehavior]);

  // Idle tracking (5 minutes threshold, check every 60 seconds)
  useEffect(() => {
    const resetIdle = () => {
      lastActivityRef.current = Date.now();
    };

    window.addEventListener('mousemove', resetIdle);
    window.addEventListener('keydown', resetIdle);
    window.addEventListener('click', resetIdle);

    idleTimerRef.current = setInterval(() => {
      if (Date.now() - lastActivityRef.current > 300000) { // 5 minutes idle
        trackBehavior('idle_long');
        lastActivityRef.current = Date.now(); // Reset to avoid spam
      }
    }, 60000); // Check every 60 seconds

    return () => {
      window.removeEventListener('mousemove', resetIdle);
      window.removeEventListener('keydown', resetIdle);
      window.removeEventListener('click', resetIdle);
      if (idleTimerRef.current) clearInterval(idleTimerRef.current);
    };
  }, [trackBehavior]);

  return (
    <FeedbackContext.Provider value={{ trackBehavior, trackMilestone, showFeedback, onAction: handleAction, setActionHandler, triggerDebugFeedback }}>
      {children}

      <AnimatePresence>
        {currentFeedback && (
          <FeedbackToast
            feedback={currentFeedback}
            onClose={() => setCurrentFeedback(null)}
            onAction={handleAction}
          />
        )}
      </AnimatePresence>

      <AnimatePresence>
        {currentIntervention && (
          <FeedbackModal
            feedback={currentIntervention}
            onClose={() => setCurrentIntervention(null)}
            onAction={handleAction}
          />
        )}
      </AnimatePresence>
    </FeedbackContext.Provider>
  );
};
