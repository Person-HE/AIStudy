import React, { useState, useEffect, useCallback } from 'react';
import { motion, AnimatePresence } from 'motion/react';
import { 
  X, Gamepad2, Coffee, Brain, Sparkles, 
  CheckCircle2, Target, Trophy, Quote, 
  Zap, AlertTriangle, Heart, ArrowRight,
  RefreshCw, Award
} from 'lucide-react';
import { FeedbackData, FeedbackAction } from './FeedbackFactory';
import { HandButton, HandCard } from '../shared';
import { useFeedback } from './FeedbackProvider';
import { useGamification } from './GamificationProvider';

interface Props {
  feedback: FeedbackData;
  onClose: () => void;
  onAction: (action: FeedbackAction) => void;
}

type ModalView = 'INFO' | 'GAME' | 'REST' | 'QUICK_CHECK' | 'PROGRESS' | 'MOTIVATION' | 'CHALLENGE';

export const FeedbackModal: React.FC<Props> = ({ feedback, onClose, onAction }) => {
  const [activeView, setActiveView] = useState<ModalView>('INFO');
  const { trackBehavior, trackMilestone } = useFeedback();
  const { points, level } = useGamification();

  // Mini-game state
  const [gameScore, setGameScore] = useState(0);
  const [targetColor, setTargetColor] = useState('');
  const [colors, setColors] = useState<string[]>([]);

  // Quick check state
  const [checkResult, setCheckResult] = useState<'IDLE' | 'CORRECT' | 'WRONG'>('IDLE');

  const initGame = useCallback(() => {
    const colorPalette = ['bg-bright-pink', 'bg-bright-yellow', 'bg-grass-green', 'bg-vibrant-orange', 'bg-deep-blue'];
    const target = colorPalette[Math.floor(Math.random() * colorPalette.length)];
    setTargetColor(target);
    const newColors = [...Array(16)].map(() => colorPalette[Math.floor(Math.random() * colorPalette.length)]);
    setColors(newColors);
  }, []);

  useEffect(() => {
    if (activeView === 'GAME') initGame();
  }, [activeView, initGame]);

  const handleColorClick = (color: string) => {
    if (color === targetColor) {
      setGameScore(prev => prev + 1);
      initGame();
      if (gameScore >= 4) {
        trackBehavior('win_game');
        setActiveView('INFO');
      }
    } else {
      setGameScore(prev => Math.max(0, prev - 1));
    }
  };

  const handleActionClick = (action: FeedbackAction) => {
    switch (action.actionType) {
      case 'PLAY_GAME': setActiveView('GAME'); break;
      case 'START_REST': setActiveView('REST'); break;
      case 'QUICK_CHECK': setActiveView('QUICK_CHECK'); break;
      case 'SHOW_PROGRESS': setActiveView('PROGRESS'); break;
      case 'MOTIVATION': setActiveView('MOTIVATION'); break;
      case 'CUSTOM': 
        if (action.payload === 'CHALLENGE') setActiveView('CHALLENGE');
        else onAction(action);
        break;
      default: onAction(action);
    }
  };

  const handleRestFinish = () => {
    trackBehavior('finish_rest');
    setActiveView('INFO');
  };

  const handleQuickCheck = (isCorrect: boolean) => {
    if (isCorrect) {
      setCheckResult('CORRECT');
      trackMilestone('correct_answer');
      setTimeout(() => setActiveView('INFO'), 1500);
    } else {
      setCheckResult('WRONG');
      trackBehavior('wrong_answer');
      // Don't auto-reset to IDLE immediately, let the user see the error
      setTimeout(() => setCheckResult('IDLE'), 1500);
    }
  };

  const getVariantStyles = () => {
    switch (feedback.variant) {
      case 'urgent': return { 
        icon: <AlertTriangle size={48} />, 
        color: 'bg-bright-pink', 
        bg: 'bg-bright-pink/5',
        text: 'text-bright-pink', 
        border: 'border-bright-pink',
        shadow: '!shadow-[12px_12px_0px_0px_#F72585]'
      };
      case 'celebration': return { 
        icon: <Trophy size={48} />, 
        color: 'bg-bright-yellow', 
        bg: 'bg-bright-yellow/5',
        text: 'text-vibrant-orange', 
        border: 'border-vibrant-orange',
        shadow: '!shadow-[12px_12px_0px_0px_#FFD700]'
      };
      case 'calm': return { 
        icon: <Coffee size={48} />, 
        color: 'bg-grass-green', 
        bg: 'bg-grass-green/5',
        text: 'text-grass-green', 
        border: 'border-grass-green',
        shadow: '!shadow-[12px_12px_0px_0px_#5F7A3C]'
      };
      default: return { 
        icon: <Brain size={48} />, 
        color: 'bg-bright-yellow', 
        bg: 'bg-white',
        text: 'text-ink', 
        border: 'border-ink',
        shadow: '!shadow-[12px_12px_0px_0px_rgba(0,0,0,1)]'
      };
    }
  };

  const styles = getVariantStyles();

  const quotes = [
    "学习不是为了填满一个桶，而是为了点燃一团火。",
    "每一个不曾起舞的日子，都是对生命的辜负。",
    "路虽远，行则将至；事虽难，做则必成。",
    "种一棵树最好的时间是十年前，其次是现在。",
    "你的努力，终将破土而出，惊艳时光。",
    "不要等待机会，而要创造机会。",
    "成功不是终点，失败也不是终结，唯有前进的勇气才是永恒。",
    "如果你觉得累，说明你正在走上坡路。"
  ];

  return (
    <div className="fixed inset-0 z-[10000] flex items-center justify-center p-4 md:p-8">
      <motion.div 
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        exit={{ opacity: 0 }}
        className="absolute inset-0 bg-ink/80 backdrop-blur-md"
        onClick={onClose}
      />
      
      <motion.div
        initial={{ scale: 0.9, opacity: 0, y: 20 }}
        animate={{ scale: 1, opacity: 1, y: 0 }}
        exit={{ scale: 0.9, opacity: 0, y: 20 }}
        className="relative w-full max-w-2xl z-10"
      >
        <HandCard className={`p-8 overflow-hidden relative border-4 ${styles.bg} ${styles.border} ${styles.shadow}`}>
          <button 
            onClick={onClose}
            className="absolute top-4 right-4 p-2 hover:bg-ink/5 rounded-full transition-colors z-20"
          >
            <X size={24} className="text-ink" />
          </button>

          <AnimatePresence mode="wait">
            {activeView === 'INFO' && (
              <motion.div 
                key="info"
                initial={{ opacity: 0, x: -20 }}
                animate={{ opacity: 1, x: 0 }}
                exit={{ opacity: 0, x: 20 }}
                className="flex flex-col items-center text-center"
              >
                <div className={`w-20 h-20 ${styles.color} rounded-3xl border-4 border-ink shadow-[4px_4px_0px_0px_rgba(0,0,0,1)] flex items-center justify-center mb-6 animate-bounce`}>
                  {styles.icon}
                </div>
                
                <h2 className={`text-4xl font-black italic mb-4 tracking-tight ${styles.text}`}>{feedback.title}</h2>
                <p className="text-xl font-bold text-ink/70 mb-8 leading-relaxed max-w-lg">
                  {feedback.message}
                </p>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 w-full">
                  {feedback.actions.map((action, idx) => (
                    <HandButton 
                      key={idx}
                      variant={action.primary ? 'primary' : 'default'}
                      className="py-4 text-lg"
                      onClick={() => handleActionClick(action)}
                    >
                      {action.actionType === 'PLAY_GAME' && <Gamepad2 size={20} className="inline mr-2" />}
                      {action.actionType === 'START_REST' && <Coffee size={20} className="inline mr-2" />}
                      {action.actionType === 'QUICK_CHECK' && <Zap size={20} className="inline mr-2" />}
                      {action.actionType === 'SHOW_PROGRESS' && <Target size={20} className="inline mr-2" />}
                      {action.label}
                    </HandButton>
                  ))}
                </div>
              </motion.div>
            )}

            {activeView === 'GAME' && (
              <motion.div 
                key="game"
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -20 }}
                className="flex flex-col items-center"
              >
                <div className="w-full bg-ink-dark rounded-2xl border-4 border-ink relative overflow-hidden flex flex-col items-center justify-center p-8 text-white mb-6">
                  <div className="flex justify-between w-full mb-6">
                    <div className="flex items-center gap-2">
                      <Gamepad2 className="text-bright-pink" />
                      <span className="font-black uppercase">色彩消除挑战</span>
                    </div>
                    <div className="font-black text-bright-yellow">进度: {gameScore}/5</div>
                  </div>

                  <div className="mb-6 text-center">
                    <p className="text-sm opacity-60 mb-2 uppercase font-bold">点击下方所有</p>
                    <div className={`w-12 h-12 rounded-xl border-2 border-white mx-auto ${targetColor} shadow-[0_0_15px_rgba(255,255,255,0.3)]`} />
                  </div>
                  
                  <div className="grid grid-cols-4 gap-3">
                    {colors.map((color, i) => (
                      <motion.div 
                        key={i}
                        whileHover={{ scale: 1.1 }}
                        whileTap={{ scale: 0.9 }}
                        onClick={() => handleColorClick(color)}
                        className={`w-12 h-12 rounded-xl border-2 border-white/20 cursor-pointer shadow-md ${color}`}
                      />
                    ))}
                  </div>
                </div>
                
                <div className="flex gap-4 w-full">
                  <HandButton variant="default" className="flex-1" onClick={initGame}>
                    <RefreshCw size={18} className="inline mr-2" /> 换一批
                  </HandButton>
                  <HandButton variant="primary" className="flex-1" onClick={() => setActiveView('INFO')}>
                    返回学习
                  </HandButton>
                </div>
              </motion.div>
            )}

            {activeView === 'REST' && (
              <motion.div 
                key="rest"
                initial={{ opacity: 0, scale: 0.9 }}
                animate={{ opacity: 1, scale: 1 }}
                exit={{ opacity: 0, scale: 1.1 }}
                className="flex flex-col items-center text-center py-12"
              >
                <div className="relative mb-8">
                  <Coffee size={80} className="text-vibrant-orange animate-pulse" />
                  <motion.div 
                    animate={{ y: [-10, -30], opacity: [0, 1, 0] }}
                    transition={{ duration: 2, repeat: Infinity }}
                    className="absolute -top-4 left-1/2 -translate-x-1/2"
                  >
                    <Sparkles size={24} className="text-bright-yellow" />
                  </motion.div>
                </div>
                <h3 className="text-3xl font-black mb-4">深呼吸...</h3>
                <p className="text-lg font-bold text-ink/60 mb-8">休息 5 分钟，让大脑重新充电。</p>
                
                <div className="w-full bg-ink/5 h-4 rounded-full overflow-hidden border-2 border-ink mb-12">
                  <motion.div 
                    initial={{ width: 0 }}
                    animate={{ width: '100%' }}
                    transition={{ duration: 300, ease: 'linear' }}
                    className="h-full bg-grass-green"
                  />
                </div>

                <HandButton variant="default" onClick={handleRestFinish}>
                  提前结束休息
                </HandButton>
              </motion.div>
            )}

            {activeView === 'QUICK_CHECK' && (
              <motion.div 
                key="check"
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -20 }}
                className="flex flex-col items-center"
              >
                <div className="w-full p-8 bg-canvas border-4 border-ink rounded-2xl mb-6 relative overflow-hidden">
                  <div className="flex items-center gap-3 mb-6">
                    <Zap size={24} className="text-bright-yellow" />
                    <span className="font-black uppercase tracking-widest text-sm">快速抽测</span>
                  </div>
                  <h3 className="text-2xl font-bold mb-8">刚才学习的内容中，哪一个是核心概念？</h3>
                  <div className="space-y-3">
                    {[
                      { text: '组件化开发', correct: true },
                      { text: '样式美化', correct: false },
                      { text: '代码注释', correct: false },
                      { text: '文件命名', correct: false }
                    ].map((opt, i) => (
                      <button 
                        key={i} 
                        onClick={() => handleQuickCheck(opt.correct)}
                        className={`w-full p-4 text-left font-bold border-2 border-ink bg-white transition-all shadow-[4px_4px_0px_0px_rgba(0,0,0,1)] hover:translate-x-1 hover:translate-y-1 hover:shadow-none ${
                          checkResult === 'CORRECT' && opt.correct ? 'bg-grass-green text-white' : 
                          checkResult === 'WRONG' && !opt.correct ? 'bg-bright-pink text-white' : ''
                        }`}
                      >
                        {opt.text}
                      </button>
                    ))}
                  </div>

                  <AnimatePresence>
                    {checkResult === 'CORRECT' && (
                      <motion.div 
                        initial={{ opacity: 0, scale: 0.5 }}
                        animate={{ opacity: 1, scale: 1 }}
                        className="absolute inset-0 bg-grass-green/90 flex flex-col items-center justify-center text-white z-10"
                      >
                        <CheckCircle2 size={64} className="mb-4" />
                        <span className="text-3xl font-black italic">回答正确！+20 PTS</span>
                      </motion.div>
                    )}
                    {checkResult === 'WRONG' && (
                      <motion.div 
                        initial={{ opacity: 0, scale: 0.5 }}
                        animate={{ opacity: 1, scale: 1 }}
                        className="absolute inset-0 bg-bright-pink/90 flex flex-col items-center justify-center text-white z-10"
                      >
                        <AlertTriangle size={64} className="mb-4" />
                        <span className="text-3xl font-black italic">回答错误！-5 PTS</span>
                        <p className="mt-2 font-bold opacity-80">再试一次，或者查看解析</p>
                      </motion.div>
                    )}
                  </AnimatePresence>
                </div>
                <HandButton variant="default" className="w-full" onClick={() => setActiveView('INFO')}>
                  跳过测试
                </HandButton>
              </motion.div>
            )}

            {activeView === 'PROGRESS' && (
              <motion.div 
                key="progress"
                initial={{ opacity: 0, scale: 0.9 }}
                animate={{ opacity: 1, scale: 1 }}
                exit={{ opacity: 0, scale: 1.1 }}
                className="flex flex-col items-center"
              >
                <div className="w-full p-8 bg-ink-dark text-white rounded-2xl mb-6 border-4 border-ink shadow-[8px_8px_0px_0px_rgba(0,0,0,1)]">
                  <h3 className="text-2xl font-black mb-6 flex items-center gap-3">
                    <Target size={28} className="text-bright-yellow" /> 今日成就看板
                  </h3>
                  <div className="space-y-8">
                    <div>
                      <div className="flex justify-between mb-3 font-black text-sm uppercase tracking-widest opacity-60">
                        <span>当前等级进度</span>
                        <span>LV.{level} ({(points % 100)}%)</span>
                      </div>
                      <div className="w-full h-6 bg-white/10 rounded-full overflow-hidden border-2 border-white/20 p-1">
                        <motion.div 
                          initial={{ width: 0 }}
                          animate={{ width: `${(points % 100)}%` }}
                          className="h-full bg-gradient-to-r from-bright-pink to-vibrant-orange rounded-full" 
                        />
                      </div>
                    </div>
                    
                    <div className="grid grid-cols-2 gap-4">
                      <div className="p-5 bg-white/5 rounded-2xl border border-white/10 flex flex-col items-center">
                        <Award size={24} className="text-bright-yellow mb-2" />
                        <div className="text-3xl font-black text-white">{points}</div>
                        <div className="text-[10px] opacity-40 font-black uppercase tracking-tighter">当前总积分</div>
                      </div>
                      <div className="p-5 bg-white/5 rounded-2xl border border-white/10 flex flex-col items-center">
                        <Zap size={24} className="text-vibrant-orange mb-2" />
                        <div className="text-3xl font-black text-white">12</div>
                        <div className="text-[10px] opacity-40 font-black uppercase tracking-tighter">今日攻克点</div>
                      </div>
                    </div>

                    <div className="p-4 bg-grass-green/20 border border-grass-green/30 rounded-xl flex items-center gap-4">
                      <div className="w-10 h-10 bg-grass-green rounded-full flex items-center justify-center shrink-0">
                        <CheckCircle2 size={20} />
                      </div>
                      <p className="text-sm font-bold opacity-80">你已经连续学习了 45 分钟，超过了 80% 的同学！</p>
                    </div>
                  </div>
                </div>
                <HandButton variant="primary" className="w-full py-4" onClick={() => setActiveView('INFO')}>
                  继续保持 <ArrowRight size={20} className="inline ml-2" />
                </HandButton>
              </motion.div>
            )}

            {activeView === 'MOTIVATION' && (
              <motion.div 
                key="motivation"
                initial={{ opacity: 0, rotate: -2 }}
                animate={{ opacity: 1, rotate: 0 }}
                exit={{ opacity: 0, rotate: 2 }}
                className="flex flex-col items-center py-12"
              >
                <div className="relative p-12 bg-bright-yellow border-4 border-ink shadow-[12px_12px_0px_0px_rgba(0,0,0,1)] max-w-md">
                  <Quote size={48} className="absolute -top-6 -left-6 text-ink fill-white" />
                  <p className="text-2xl font-black italic leading-tight mb-6">
                    "{quotes[Math.floor(Math.random() * quotes.length)]}"
                  </p>
                  <div className="flex items-center gap-2 font-bold text-ink/60">
                    <Heart size={16} className="text-bright-pink fill-bright-pink" />
                    <span>保持热爱，奔赴山海</span>
                  </div>
                </div>
                <HandButton variant="primary" className="mt-12 w-full" onClick={() => setActiveView('INFO')}>
                  收到，充满动力！
                </HandButton>
              </motion.div>
            )}

            {activeView === 'CHALLENGE' && (
              <motion.div 
                key="challenge"
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -20 }}
                className="flex flex-col items-center"
              >
                <div className="w-full p-8 bg-bright-pink text-white border-4 border-ink rounded-2xl mb-6 shadow-[8px_8px_0px_0px_rgba(0,0,0,1)]">
                  <div className="flex items-center gap-3 mb-6">
                    <Trophy size={32} className="text-bright-yellow" />
                    <span className="font-black uppercase tracking-widest">限时挑战模式</span>
                  </div>
                  <h3 className="text-3xl font-black mb-4">开启双倍积分！</h3>
                  <p className="font-bold opacity-80 mb-8">在接下来的 5 分钟内，完成任何学习目标都将获得双倍积分奖励。准备好了吗？</p>
                  <div className="flex items-center gap-4">
                    <div className="flex-1 h-2 bg-white/20 rounded-full overflow-hidden">
                      <motion.div 
                        initial={{ width: 0 }}
                        animate={{ width: '100%' }}
                        transition={{ duration: 2, repeat: Infinity }}
                        className="h-full bg-bright-yellow" 
                      />
                    </div>
                  </div>
                </div>
                <HandButton variant="primary" className="w-full py-4 text-xl" onClick={() => {
                  handleActionClick({ label: '开启挑战', actionType: 'CUSTOM', payload: 'CHALLENGE' });
                }}>
                  立即开启挑战
                </HandButton>
              </motion.div>
            )}
          </AnimatePresence>
        </HandCard>
      </motion.div>
    </div>
  );
};

