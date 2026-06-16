import React, { useState, useEffect, useCallback, useRef } from 'react';
import { motion, AnimatePresence } from 'motion/react';
import {
  Zap, ChevronRight, Sparkles, ArrowRight, RefreshCcw
} from 'lucide-react';
import { HandButton, HandCard } from '../shared';
import { CompanionStatus, CompanionState, UserProfile, KBNode, Module } from '../../types';
import { AIAgentService } from '../../services/AIAgentService';

interface AIGuideBarProps {
  profile: UserProfile;
  activeModule: Module;
  setActiveModule: (m: Module) => void;
  selectedNode: KBNode | null;
  setSelectedNode: (node: KBNode | null) => void;
  onRefreshKB?: () => void;
}

const STATUS_MESSAGES: Record<CompanionStatus, string> = {
  PLANNING: '选择一个知识点，我来帮你规划学习路线 ✨',
  LEARNING: '正在学习中，有问题随时问我 💡',
  ASSESSING: '学完了？来检验一下掌握程度吧 🎯',
  GAP_FILLING: '发现薄弱环节，补充学习让基础更扎实 🔧',
  SUMMARY: '学习总结已生成，看看你的收获 📝',
  NOTE_CREATION: '用你自己的话记录下来，记忆更深刻 ✍️',
  NOTE_REVIEW: '笔记审查中...',
  SETTLEMENT: '正在保存学习成果...',
  DONE: '本次学习完成！🎉',
};

const POLL_INTERVAL = 5000;

export const AIGuideBar: React.FC<AIGuideBarProps> = ({
  profile,
  activeModule,
  setActiveModule,
  selectedNode,
  setSelectedNode,
  onRefreshKB,
}) => {
  const [companionState, setCompanionState] = useState<CompanionState | null>(null);
  const [showGuide, setShowGuide] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const status: CompanionStatus = companionState?.status ?? 'PLANNING';
  const hasActiveSession = companionState?.isEnabled && status !== 'PLANNING' && status !== 'DONE';

  // Fetch companion state from backend
  const fetchState = useCallback(async () => {
    try {
      const data = await AIAgentService.getCompanionState();
      setCompanionState(data);
      setError(null);
    } catch {
      // Silently ignore poll errors — don't disrupt the UI
    }
  }, []);

  // On mount, check if there's an active companion session
  useEffect(() => {
    fetchState();
  }, [fetchState]);

  // Poll companion state when there's an active session
  useEffect(() => {
    if (hasActiveSession) {
      pollRef.current = setInterval(fetchState, POLL_INTERVAL);
    }
    return () => {
      if (pollRef.current) {
        clearInterval(pollRef.current);
        pollRef.current = null;
      }
    };
  }, [hasActiveSession, fetchState]);

  // Handle settlement when state reaches SETTLEMENT
  useEffect(() => {
    if (status === 'SETTLEMENT') {
      AIAgentService.settlement()
        .then(() => {
          return fetchState();
        })
        .then(() => {
          onRefreshKB?.();
        })
        .catch(() => {
          // Settlement failed — still try to refresh state
          fetchState();
        });
    }
  }, [status, fetchState, onRefreshKB]);

  // Reset to PLANNING after DONE
  useEffect(() => {
    if (status === 'DONE') {
      const timer = setTimeout(() => {
        setCompanionState(null);
      }, 4000);
      return () => clearTimeout(timer);
    }
  }, [status]);

  // Start companion session
  const handleStartCompanion = async () => {
    if (!selectedNode?.id) return;
    setLoading(true);
    setError(null);
    try {
      await AIAgentService.startCompanion(selectedNode.id);
      await fetchState();
    } catch {
      setError('启动学习会话失败，请稍后重试');
    } finally {
      setLoading(false);
    }
  };

  // Navigate to EXAM module when in ASSESSING state
  const handleGoToExam = () => {
    setActiveModule('EXAM');
  };

  // Restart / go back to KB
  const handleRestart = () => {
    setCompanionState(null);
    setSelectedNode(null);
    setActiveModule('KB');
  };

  // Determine the display message
  const getDisplayMessage = (): string => {
    if (error) return error;
    if (status === 'PLANNING' && selectedNode && !hasActiveSession) {
      return `想学习「${selectedNode.title}」吗？点击开始 ✨`;
    }
    return STATUS_MESSAGES[status] ?? STATUS_MESSAGES.PLANNING;
  };

  // Determine if we should show the "start" button
  const showStartButton = status === 'PLANNING' && !!selectedNode && !hasActiveSession && !loading;
  // Determine if we should show the "go to exam" button
  const showExamButton = status === 'ASSESSING';
  // Determine if we should show the restart button
  const showRestartButton = status === 'DONE';

  return (
    <div className="fixed bottom-8 left-1/2 -translate-x-1/2 z-[100] w-full max-w-4xl px-4 pointer-events-none">
      <AnimatePresence>
        {showGuide && (
          <motion.div
            initial={{ y: 100, opacity: 0 }}
            animate={{ y: 0, opacity: 1 }}
            exit={{ y: 100, opacity: 0 }}
            className="pointer-events-auto"
          >
            <HandCard className="bg-ink text-white p-4 border-4 border-bright-pink shadow-2xl flex items-center gap-6">
              {/* Avatar & identity */}
              <div className="flex items-center gap-3 shrink-0">
                <div className="w-12 h-12 bg-bright-pink rounded-full flex items-center justify-center hand-border animate-pulse">
                  <Zap size={24} className="text-white fill-white" />
                </div>
                <div>
                  <div className="text-[10px] font-black uppercase tracking-widest text-bright-pink">AI 伴学导师</div>
                  <div className="text-sm font-bold italic">{profile.name} · {hasActiveSession ? '学习中' : '待命中'}</div>
                </div>
              </div>

              {/* Status message area */}
              <div className="flex-1 flex flex-col justify-center px-4 bg-white/10 rounded-lg border border-white/20 min-h-[80px]">
                <div className="flex items-center justify-between mb-2">
                  <div className="flex items-center gap-2">
                    <span className="bg-bright-pink text-white text-[8px] font-black px-1.5 py-0.5 rounded uppercase">
                      {status}
                    </span>
                  </div>
                  {companionState?.masteryLevel != null && (
                    <span className="text-[10px] font-bold text-white/60">
                      掌握度 {companionState.masteryLevel}%
                    </span>
                  )}
                </div>

                <p className="text-sm font-bold italic leading-tight mb-1">
                  {getDisplayMessage()}
                </p>

                {companionState?.lastFeedback && status === 'LEARNING' && (
                  <div className="flex items-center gap-2">
                    <Sparkles size={12} className="text-bright-yellow animate-pulse" />
                    <p className="text-[10px] font-bold text-bright-yellow opacity-90">
                      {companionState.lastFeedback}
                    </p>
                  </div>
                )}

                {/* Action buttons */}
                <div className="flex items-center gap-2 mt-2">
                  {showStartButton && (
                    <HandButton
                      variant="primary"
                      className="text-[10px] py-1 px-3 flex items-center gap-1"
                      onClick={handleStartCompanion}
                      disabled={loading}
                    >
                      {loading ? '启动中...' : '开始学习'}
                      {!loading && <ArrowRight size={12} />}
                    </HandButton>
                  )}

                  {showExamButton && (
                    <HandButton
                      variant="primary"
                      className="text-[10px] py-1 px-3 flex items-center gap-1"
                      onClick={handleGoToExam}
                    >
                      去考察
                      <ArrowRight size={12} />
                    </HandButton>
                  )}

                  {showRestartButton && (
                    <HandButton
                      variant="accent"
                      className="text-[10px] py-1 px-3 flex items-center gap-1"
                      onClick={handleRestart}
                    >
                      返回知识库
                      <RefreshCcw size={12} />
                    </HandButton>
                  )}
                </div>
              </div>

              {/* Close button */}
              <div className="flex items-center gap-3">
                <button
                  onClick={() => setShowGuide(false)}
                  className="p-2 hover:bg-white/10 rounded-full transition-colors"
                >
                  <ChevronRight size={20} className="rotate-90" />
                </button>
              </div>
            </HandCard>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Reopen button when guide is hidden */}
      {!showGuide && (
        <button
          onClick={() => setShowGuide(true)}
          className="pointer-events-auto absolute bottom-0 right-8 w-12 h-12 bg-ink text-white rounded-full hand-border flex items-center justify-center hover:scale-110 transition-transform"
        >
          <Zap size={24} />
        </button>
      )}
    </div>
  );
};
