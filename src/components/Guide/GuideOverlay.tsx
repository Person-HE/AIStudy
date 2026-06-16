import React, { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'motion/react';
import {
  Sparkles, ChevronRight, Minimize2,
  CheckCircle, Clock, ArrowRight, Zap, Loader2,
} from 'lucide-react';
import { useGuide } from '../../contexts/GuideContext';

const STEP_LABELS: Record<string, string> = {
  INIT: '初始化', PROFILE_SETUP: '个人画像', KB_CREATION: '创建知识库',
  KB_REVIEW: '浏览知识体系', PATH_GENERATION: '规划学习路径',
  FIRST_GOAL_STUDY: '学习知识点', FIRST_ASSESSMENT: '首次考核',
  CONTINUE_OR_GAP: '继续学习', DEEP_ASSESSMENT: '综合考核',
  NOTE_CREATION: '记录笔记', NOTE_REVIEW: '笔记评审',
  DAILY_SCHEDULE: '安排计划', DONE: '完成',
};

export const GuideOverlay: React.FC = () => {
  const {
    guideState, isActive, isMinimized, loading,
    advanceGuide, confirmStep, skipStep, toggleMinimize, pendingData,
  } = useGuide();

  const [displayedMsg, setDisplayedMsg] = useState('');
  const [typing, setTyping] = useState(false);

  if (!isActive || !guideState) return null;

  // Typing effect
  const msg = guideState.guideMessage || '思考中...';
  useEffect(() => {
    if (msg === displayedMsg) return;
    setTyping(true);
    setDisplayedMsg('');
    let i = 0;
    const t = setInterval(() => {
      if (i < msg.length) { setDisplayedMsg(msg.slice(0, i + 1)); i++; }
      else { clearInterval(t); setTyping(false); }
    }, 20);
    return () => clearInterval(t);
  }, [msg]);

  const step = guideState.currentStep;
  const label = STEP_LABELS[step] || step;
  const progress = guideState.totalSteps > 0
    ? (guideState.completedSteps / guideState.totalSteps) * 100 : 0;
  const action = guideState.actionHint;
  const apiCall = guideState.apiCall;
  const hasResult = pendingData && pendingData.timestamp > Date.now() - 5000;

  return (
    <>
      {/* Bottom AI Panel */}
      <AnimatePresence>
        {!isMinimized && (
          <motion.div
            initial={{ y: 80, opacity: 0 }}
            animate={{ y: 0, opacity: 1 }}
            exit={{ y: 80, opacity: 0 }}
            className="fixed bottom-4 left-24 right-4 z-30 max-w-3xl ml-auto pointer-events-auto"
          >
            <div className="bg-white border-2 border-ink rounded-2xl shadow-[4px_4px_0px_0px_rgba(0,0,0,1)] overflow-hidden">

              {/* Header */}
              <div className="flex items-center justify-between px-4 py-2 bg-bright-yellow/30 border-b border-ink/10">
                <div className="flex items-center gap-2">
                  <div className="w-7 h-7 rounded-full bg-vibrant-orange flex items-center justify-center">
                    <Zap size={14} className="text-white fill-white" />
                  </div>
                  <span className="text-xs font-black text-ink">AI导师 小莫</span>
                  <div className="flex items-center gap-1.5 ml-3">
                    <div className="w-20 h-1.5 bg-ink/10 rounded-full overflow-hidden">
                      <div className="h-full bg-bright-yellow rounded-full transition-all duration-500"
                        style={{ width: `${progress}%` }} />
                    </div>
                    <span className="text-[10px] text-ink/40">
                      {guideState.completedSteps}/{guideState.totalSteps}
                    </span>
                  </div>
                  <span className="text-[10px] font-black text-vibrant-orange px-1.5 py-0.5 bg-vibrant-orange/10 rounded">
                    {label}
                  </span>
                </div>
                <button onClick={toggleMinimize} className="p-1 hover:bg-ink/5 rounded transition-colors" title="最小化">
                  <Minimize2 size={12} />
                </button>
              </div>

              {/* AI Message */}
              <div className="px-4 py-3">
                <p className="text-sm leading-relaxed text-ink/80"
                  dangerouslySetInnerHTML={{ __html: formatMsg(displayedMsg) }} />
                {typing && <span className="inline-block w-1 h-3 bg-vibrant-orange animate-pulse ml-0.5 align-middle" />}
              </div>

              {/* API call status */}
              {apiCall && apiCall.endpoint !== 'NONE' && (
                <div className="mx-4 mb-2 px-3 py-1.5 bg-deep-blue/5 border border-deep-blue/10 rounded text-[10px] text-deep-blue flex items-center gap-1.5">
                  {loading ? (
                    <><Loader2 size={10} className="animate-spin" /> AI正在执行: {apiCall.method} {apiCall.endpoint}</>
                  ) : hasResult ? (
                    <><CheckCircle size={10} /> API调用完成</>
                  ) : (
                    <><ArrowRight size={10} /> 即将执行: {apiCall.method} {apiCall.endpoint}</>
                  )}
                </div>
              )}

              {/* Action hint */}
              {action && (
                <div className="mx-4 mb-2 px-3 py-1.5 bg-bright-yellow/50 border border-ink/10 rounded text-xs text-ink/60 flex items-center gap-1.5">
                  <ArrowRight size={10} /> {action.message}
                </div>
              )}

              {/* Deadline */}
              {guideState.deadline && (
                <div className="mx-4 mb-2 flex items-center gap-1.5 text-[10px] text-ink/40">
                  <Clock size={10} />
                  <span>预计 {guideState.estimatedDuration} 分钟</span>
                </div>
              )}

              {/* Buttons */}
              <div className="px-4 py-2 bg-ink/5 flex items-center gap-2">
                {guideState.stepStatus === 'in_progress' && (
                  <Btn icon={<CheckCircle size={12} />} label="完成这一步"
                    onClick={() => confirmStep()} disabled={loading || typing} primary />
                )}
                <Btn icon={<ChevronRight size={12} />} label="继续"
                  onClick={advanceGuide} disabled={loading || typing} />
                <Btn label="跳过" onClick={() => skipStep('用户跳过')} disabled={loading || typing} ghost />

                <div className="flex-1" />
                <div className="flex items-center gap-1.5 text-[10px] text-ink/40">
                  <span>完成度</span>
                  <div className="w-16 h-1.5 bg-ink/10 rounded-full overflow-hidden">
                    <div className="h-full bg-vibrant-orange rounded-full transition-all duration-500"
                      style={{ width: `${Math.min(100, guideState.completionScore * 100)}%` }} />
                  </div>
                  <span>{Math.round(guideState.completionScore * 100)}%</span>
                </div>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Minimized FAB */}
      {isMinimized && (
        <motion.button initial={{ scale: 0 }} animate={{ scale: 1 }}
          onClick={toggleMinimize}
          className="fixed bottom-6 right-6 z-40 w-12 h-12 bg-vibrant-orange rounded-full flex items-center justify-center shadow-[3px_3px_0px_0px_rgba(0,0,0,1)] hover:translate-x-0.5 hover:translate-y-0.5 hover:shadow-none transition-all pointer-events-auto">
          <Sparkles size={20} className="text-white" />
        </motion.button>
      )}
    </>
  );
};

function Btn({ icon, label, onClick, disabled, primary, ghost }: {
  icon?: React.ReactNode; label: string; onClick: () => void;
  disabled?: boolean; primary?: boolean; ghost?: boolean;
}) {
  return (
    <button onClick={onClick} disabled={disabled}
      className={`flex items-center gap-1 px-3 py-1.5 text-xs font-black rounded transition-all disabled:opacity-50 ${
        primary ? 'bg-grass-green text-white hover:brightness-110'
        : ghost ? 'text-ink/40 hover:text-ink/70'
        : 'bg-ink/5 text-ink hover:bg-ink/10 border border-ink/10'
      }`}>
      {icon} {label}
    </button>
  );
}

function formatMsg(msg: string): string {
  return msg.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>').replace(/\n/g, '<br/>');
}
