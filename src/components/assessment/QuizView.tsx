import React, { useState, useEffect } from 'react';
import { Clock, CheckCircle2, XCircle, ChevronRight, Loader2 } from 'lucide-react';
import { HandCard, HandButton } from '../shared';
import { QuizSession, AssessmentService, QuizVerifyResponse } from '../../services/AssessmentService';
import { useFeedback } from '../feedback/FeedbackProvider';
import { motion, AnimatePresence } from 'motion/react';

interface Props {
  session: QuizSession;
  onFinish: (answers: Record<string, { userAnswer: string[], isCorrect: boolean }>) => void;
}

export const QuizView: React.FC<Props> = ({ session, onFinish }) => {
  const [currentQuestionIdx, setCurrentQuestionIdx] = useState(0);
  const [quizAnswers, setQuizAnswers] = useState<Record<string, { userAnswer: string[], isCorrect: boolean }>>({});
  const [currentSelection, setCurrentSelection] = useState<string[]>([]);
  const [isAutoNext, setIsAutoNext] = useState(false);
  const [showExplanation, setShowExplanation] = useState(false);
  const [verifyResult, setVerifyResult] = useState<QuizVerifyResponse | null>(null);
  const [isVerifying, setIsVerifying] = useState(false);
  
  const [timeLeft, setTimeLeft] = useState(session.questions[0].timeLimit);
  const [totalTimeLeft, setTotalTimeLeft] = useState(session.totalTimeLimit);

  const { trackBehavior, trackMilestone } = useFeedback();
  const currentQuestion = session.questions[currentQuestionIdx];

  // Reset selection when question changes
  useEffect(() => {
    if (!currentQuestion) return;
    setCurrentSelection([]);
    setShowExplanation(false);
    setVerifyResult(null);
    setTimeLeft(currentQuestion.timeLimit);
  }, [currentQuestionIdx, currentQuestion]);

  // Timer effect
  useEffect(() => {
    if (showExplanation || isVerifying || !currentQuestion) return;
    
    const timer = setInterval(() => {
      setTimeLeft(prev => {
        if (prev === 5) trackBehavior('struggle_quiz', { questionId: currentQuestion.id });
        return prev - 1;
      });
      setTotalTimeLeft(prev => Math.max(0, prev - 1));
    }, 1000);
    
    return () => clearInterval(timer);
  }, [showExplanation, isVerifying, currentQuestion]);

  // Timeout effect - trigger submit when time is up
  useEffect(() => {
    if (timeLeft <= 0 && !showExplanation && !isVerifying && currentQuestion) {
      handleQuizSubmit();
    }
  }, [timeLeft, showExplanation, isVerifying, currentQuestion]);

  if (!currentQuestion) return null;

  const handleOptionToggle = (opt: string) => {
    if (showExplanation || isVerifying) return;
    
    if (currentQuestion.type === 'single_choice') {
      setCurrentSelection([opt]);
    } else if (currentQuestion.type === 'multiple_choice') {
      if (currentSelection.includes(opt)) {
        setCurrentSelection(currentSelection.filter(a => a !== opt));
      } else {
        setCurrentSelection([...currentSelection, opt]);
      }
    }
  };

  const handleFillBlankChange = (val: string) => {
    if (showExplanation || isVerifying) return;
    setCurrentSelection([val]);
  };

  const handleQuizSubmit = async () => {
    if (isVerifying || showExplanation) return;
    setIsVerifying(true);
    
    try {
      const result = await AssessmentService.verifyQuizAnswer(session.sessionId, currentQuestion.id, currentSelection);
      setVerifyResult(result);
      setShowExplanation(true);
      
      // Save answer
      setQuizAnswers(prev => ({
        ...prev,
        [currentQuestion.id]: { userAnswer: currentSelection, isCorrect: result.isCorrect }
      }));

      if (result.isCorrect) trackMilestone('correct_answer');
      else trackBehavior('wrong_answer');

      if (isAutoNext) {
        setTimeout(() => {
          handleNextQuestion();
        }, 3000);
      }
    } catch (e) {
      console.error(e);
    } finally {
      setIsVerifying(false);
    }
  };

  const handleNextQuestion = () => {
    if (currentQuestionIdx < session.questions.length - 1) {
      setCurrentQuestionIdx(prev => prev + 1);
    } else {
      onFinish(quizAnswers);
    }
  };

  const formatTime = (seconds: number) => {
    const m = Math.floor(seconds / 60);
    const s = seconds % 60;
    return `${m}:${s.toString().padStart(2, '0')}`;
  };

  return (
    <div className="h-full flex flex-col bg-canvas p-8">
      <div className="flex items-center justify-between mb-6">
        <div className="flex items-center gap-4">
          <div className="px-4 py-2 bg-white border-2 border-ink shadow-[2px_2px_0px_0px_rgba(0,0,0,1)] font-bold rounded-lg">
            题目 {currentQuestionIdx + 1} / {session.questions.length}
          </div>
          <div className="flex items-center gap-2 text-sm font-bold">
            <span className="px-2 py-1 bg-vibrant-orange/20 text-vibrant-orange rounded border border-vibrant-orange/50">难度: {currentQuestion.difficulty}</span>
            <span className="px-2 py-1 bg-bright-pink/20 text-bright-pink rounded border border-bright-pink/50">易错: {currentQuestion.errorProneLevel}</span>
            <span className="px-2 py-1 bg-deep-blue/20 text-deep-blue rounded border border-deep-blue/50">重点: {currentQuestion.importanceLevel}</span>
          </div>
        </div>
        <div className="flex items-center gap-6">
          <label className="flex items-center gap-2 cursor-pointer font-bold text-sm">
            <input type="checkbox" checked={isAutoNext} onChange={e => setIsAutoNext(e.target.checked)} className="w-4 h-4 accent-bright-pink" />
            自动下一题
          </label>
          <div className="flex items-center gap-4 font-mono font-bold text-lg">
            <div className={`flex items-center gap-1 ${timeLeft < 10 ? 'text-bright-pink animate-pulse' : 'text-ink'}`}>
              <Clock size={20} /> {formatTime(timeLeft)}
            </div>
            <div className="text-ink/50 text-sm flex items-center gap-1">
              总计: {formatTime(totalTimeLeft)}
            </div>
          </div>
        </div>
      </div>

      <HandCard className="flex-1 flex flex-col bg-white max-w-4xl mx-auto w-full overflow-hidden relative">
        {isVerifying && (
          <div className="absolute inset-0 bg-white/50 backdrop-blur-sm z-10 flex items-center justify-center">
            <Loader2 className="animate-spin text-bright-pink" size={40} />
          </div>
        )}
        <div className="p-8 overflow-y-auto custom-scrollbar flex-1">
          <div className="flex items-center gap-2 mb-4 text-sm font-bold text-ink/60">
            <span className="px-2 py-0.5 bg-ink/10 rounded uppercase">
              {currentQuestion.type === 'single_choice' ? '单选题' : currentQuestion.type === 'multiple_choice' ? '多选题' : '填空题'}
            </span>
          </div>
          <h3 className="text-2xl font-bold mb-8 leading-relaxed">{currentQuestion.content}</h3>
          
          <div className="space-y-4">
            {currentQuestion.type === 'fill_in_blank' ? (
              <div className="relative z-10">
                <input 
                  key={currentQuestion.id}
                  type="text" 
                  defaultValue=""
                  onChange={e => handleFillBlankChange(e.target.value)}
                  disabled={showExplanation || isVerifying}
                  placeholder="请输入答案..."
                  autoComplete="off"
                  autoFocus
                  className="w-full border-b-2 border-ink text-xl p-3 outline-none focus:border-bright-pink bg-white/80 rounded-t-lg pointer-events-auto"
                  style={{ caretColor: '#FF8C42' }}
                />
              </div>
            ) : (
              currentQuestion.options?.map((opt, idx) => {
                const isSelected = currentSelection.includes(opt);
                const isAnsCorrect = verifyResult?.correctAnswer.includes(opt);
                
                let optClass = "border-ink hover:bg-bright-yellow/20";
                if (showExplanation && verifyResult) {
                  if (isAnsCorrect) optClass = "border-grass-green bg-grass-green/10 text-grass-green";
                  else if (isSelected && !isAnsCorrect) optClass = "border-bright-pink bg-bright-pink/10 text-bright-pink";
                  else optClass = "border-ink/20 text-ink/40";
                } else if (isSelected) {
                  optClass = "border-ink bg-ink text-white";
                }

                return (
                  <div key={idx} 
                    onClick={() => handleOptionToggle(opt)}
                    className={`flex items-center gap-4 p-4 border-2 rounded-lg cursor-pointer transition-all ${optClass}`}
                  >
                    <div className={`w-8 h-8 rounded-full border-2 flex items-center justify-center font-bold ${isSelected && !showExplanation ? 'border-white' : 'border-current'}`}>
                      {String.fromCharCode(65 + idx)}
                    </div>
                    <span className="font-bold text-lg">{opt}</span>
                  </div>
                );
              })
            )}
          </div>

          <AnimatePresence>
            {showExplanation && verifyResult && (
              <motion.div 
                initial={{ opacity: 0, height: 0 }}
                animate={{ opacity: 1, height: 'auto' }}
                className="mt-8 p-6 bg-canvas/50 border-2 border-ink rounded-lg"
              >
                <div className="flex items-center gap-2 mb-4">
                  {verifyResult.isCorrect ? <CheckCircle2 className="text-grass-green" size={24} /> : <XCircle className="text-bright-pink" size={24} />}
                  <span className={`font-black text-xl ${verifyResult.isCorrect ? 'text-grass-green' : 'text-bright-pink'}`}>
                    {verifyResult.isCorrect ? '回答正确！' : '回答错误'}
                  </span>
                </div>
                <div className="font-bold text-ink/70 mb-2">正确答案：{verifyResult.correctAnswer.join(', ')}</div>
                <div className="text-ink leading-relaxed">
                  <span className="font-bold">大白话解析：</span>{verifyResult.explanation}
                </div>
              </motion.div>
            )}
          </AnimatePresence>
        </div>

        <div className="p-4 border-t-2 border-ink bg-canvas/30 flex items-center justify-end shrink-0">
          {!showExplanation ? (
            <HandButton variant="primary" onClick={handleQuizSubmit} disabled={currentSelection.length === 0 || isVerifying}>
              提交答案
            </HandButton>
          ) : (
            <HandButton variant="accent" onClick={handleNextQuestion}>
              {currentQuestionIdx < session.questions.length - 1 ? '下一题' : '完成闯关'} <ChevronRight size={18} className="inline" />
            </HandButton>
          )}
        </div>
      </HandCard>
    </div>
  );
};
