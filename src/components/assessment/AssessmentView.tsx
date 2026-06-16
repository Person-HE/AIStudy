import React, { useState, useEffect } from 'react';
import { Loader2 } from 'lucide-react';
import { useFeedback } from '../feedback/FeedbackProvider';
import { useGuide } from '../../contexts/GuideContext';
import { AssessmentService, QuizSession, QuizReport, ChatReport, DifficultyLevel } from '../../services/AssessmentService';
import { AssessmentModeSelect, AssessmentMode } from './AssessmentModeSelect';
import { AssessmentDocSelect } from './AssessmentDocSelect';
import { QuizView } from './QuizView';
import { ChatView } from './ChatView';
import { AssessmentReport } from './AssessmentReport';

type Phase = 'SELECT_MODE' | 'SELECT_DOCS' | 'QUIZ' | 'CHAT' | 'REPORT';

export const AssessmentView: React.FC = () => {
  const [phase, setPhase] = useState<Phase>('SELECT_MODE');
  const [mode, setMode] = useState<AssessmentMode>('quiz');
  
  const [quizSession, setQuizSession] = useState<QuizSession | null>(null);
  const [quizReport, setQuizReport] = useState<QuizReport | null>(null);
  const [isLoading, setIsLoading] = useState(false);

  const [chatSessionId, setChatSessionId] = useState('');
  const [chatInitialMessage, setChatInitialMessage] = useState('');
  const [chatTimeLimit, setChatTimeLimit] = useState(60);
  const [chatReport, setChatReport] = useState<ChatReport | null>(null);

  const { trackBehavior } = useFeedback();
  const { consumePendingData } = useGuide();

  // Check if AI already provided assessment data
  useEffect(() => {
    const aiData = consumePendingData();
    if (aiData?.result) {
      const result = aiData.result as any;
      const endpoint = aiData.apiCall.endpoint;

      if (endpoint.includes('/quiz/generate') && result.sessionId) {
        // AI generated quiz — skip directly to QUIZ phase
        setQuizSession(result);
        setPhase('QUIZ');
      } else if (endpoint.includes('/chat/start') && result.sessionId) {
        // AI started chat — skip directly to CHAT phase
        setChatSessionId(result.sessionId);
        setChatInitialMessage(result.initialMessage || '');
        setChatTimeLimit(result.timeLimitPerTurn || 60);
        const chatMode = aiData.apiCall.body?.mode || 'feynman';
        setMode(chatMode as AssessmentMode);
        setPhase('CHAT');
      }
    }
  }, []);

  const handleModeSelect = (selectedMode: AssessmentMode) => {
    setMode(selectedMode);
    setPhase('SELECT_DOCS');
    trackBehavior('mode_select', { mode: selectedMode });
  };

  const handleStartAssessment = async (docIds: string[], difficulty: DifficultyLevel) => {
    setIsLoading(true);
    try {
      if (mode === 'quiz') {
        const session = await AssessmentService.generateQuiz(docIds, difficulty);
        setQuizSession(session);
        setPhase('QUIZ');
      } else {
        const res = await AssessmentService.startChat(mode, docIds, difficulty);
        setChatSessionId(res.sessionId);
        setChatInitialMessage(res.initialMessage);
        setChatTimeLimit(res.timeLimitPerTurn);
        setPhase('CHAT');
      }
    } catch (e) {
      console.error(e);
    } finally {
      setIsLoading(false);
    }
  };

  const handleQuizFinish = async (answers: Record<string, { userAnswer: string[], isCorrect: boolean }>) => {
    if (!quizSession) return;
    setIsLoading(true);
    try {
      const formattedAnswers = Object.entries(answers).map(([k, v]) => ({ 
        questionId: k, 
        userAnswer: v.userAnswer,
        isCorrect: v.isCorrect
      }));
      const report = await AssessmentService.submitQuiz(quizSession.sessionId, formattedAnswers);
      setQuizReport(report);
      setPhase('REPORT');
      trackBehavior('assessment_complete', { score: report.score });
    } catch (e) {
      console.error(e);
    } finally {
      setIsLoading(false);
    }
  };

  const handleChatFinish = async () => {
    setIsLoading(true);
    try {
      const report = await AssessmentService.endChatAndGetReport(chatSessionId);
      setChatReport(report);
      setPhase('REPORT');
      trackBehavior('assessment_complete', { score: report.score });
    } catch (e) {
      console.error(e);
    } finally {
      setIsLoading(false);
    }
  };

  if (isLoading && phase !== 'REPORT') {
    return (
      <div className="h-full flex items-center justify-center bg-canvas">
        <Loader2 size={40} className="animate-spin text-bright-pink" />
      </div>
    );
  }

  return (
    <>
      {phase === 'SELECT_MODE' && (
        <AssessmentModeSelect onSelectMode={handleModeSelect} />
      )}
      {phase === 'SELECT_DOCS' && (
        <AssessmentDocSelect 
          onStart={handleStartAssessment} 
          onBack={() => setPhase('SELECT_MODE')} 
        />
      )}
      {phase === 'QUIZ' && quizSession && (
        <QuizView 
          session={quizSession} 
          onFinish={handleQuizFinish} 
        />
      )}
      {phase === 'CHAT' && (
        <ChatView 
          mode={mode as 'FEYNMAN' | 'INTERVIEW'} 
          sessionId={chatSessionId} 
          initialMessage={chatInitialMessage} 
          timeLimitPerTurn={chatTimeLimit}
          onFinish={handleChatFinish} 
        />
      )}
      {phase === 'REPORT' && (
        <AssessmentReport 
          mode={mode} 
          quizReport={quizReport} 
          chatReport={chatReport} 
          onHome={() => setPhase('SELECT_MODE')} 
        />
      )}
    </>
  );
};
