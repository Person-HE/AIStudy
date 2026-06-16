import React, { useState, useEffect, useRef, useCallback } from 'react';
import { Loader2 } from 'lucide-react';
import { LearningPathService, LearningPath, PathDocument, MicroGoal, GoalCards } from '../../services/LearningPathService';
import { LearningKbSelect } from './LearningKbSelect';
import { LearningSidebar } from './LearningSidebar';
import { LearningCards } from './LearningCards';
import { LearningQA } from './LearningQA';
import { LearningMapModal } from './LearningMapModal';
import { useFeedback } from '../feedback/FeedbackProvider';
import { useGuide } from '../../contexts/GuideContext';

export const LearningView: React.FC = () => {
  const [learningPath, setLearningPath] = useState<LearningPath | null>(null);
  const [currentDocumentId, setCurrentDocumentId] = useState<string | null>(null);
  
  const [microGoals, setMicroGoals] = useState<MicroGoal[]>([]);
  const [currentGoalId, setCurrentGoalId] = useState<string | null>(null);
  const [currentCards, setCurrentCards] = useState<GoalCards | null>(null);
  
  const [isGeneratingPath, setIsGeneratingPath] = useState(false);
  const [isLoadingGoals, setIsLoadingGoals] = useState(false);
  const [isLoadingCards, setIsLoadingCards] = useState(false);
  const [isLoadingPath, setIsLoadingPath] = useState(true);
  const [showMapModal, setShowMapModal] = useState(false);
  
  const abortRef = useRef<AbortController | null>(null);
  const goalAbortRef = useRef<AbortController | null>(null);
  
  const { trackMilestone } = useFeedback();
  const { consumePendingData } = useGuide();

  // Load existing learning path on mount
  useEffect(() => {
    const loadExistingPath = async () => {
      setIsLoadingPath(true);
      try {
        const aiData = consumePendingData();
        if (aiData?.result) {
          const result = aiData.result as any;
          const endpoint = aiData.apiCall.endpoint;
          if (endpoint.includes('/learning-path/generate') && result.id) {
            setLearningPath(result);
            setIsLoadingPath(false);
            return;
          }
        }

        const existingPath = await LearningPathService.getActivePath();
        if (existingPath) {
          setLearningPath(existingPath);
        }
      } catch (e) {
        console.error('Failed to load learning path:', e);
      } finally {
        setIsLoadingPath(false);
      }
    };
    loadExistingPath();
  }, []);

  const handleStartPath = async (kbId: string, kbTitle: string) => {
    setIsGeneratingPath(true);
    try {
      abortRef.current?.abort();
      abortRef.current = new AbortController();
      const newPath = await LearningPathService.generateKBPath(kbId);
      setLearningPath({ ...newPath, title: `${kbTitle} - 学习计划` });
    } catch (e) {
      if (e instanceof Error && e.name !== 'AbortError') {
        console.error(e);
      }
    } finally {
      setIsGeneratingPath(false);
    }
  };

  const handleSelectDocument = async (docId: string) => {
    if (docId === currentDocumentId) return;
    
    goalAbortRef.current?.abort();
    goalAbortRef.current = new AbortController();
    const signal = goalAbortRef.current.signal;
    
    setCurrentDocumentId(docId);
    setCurrentGoalId(null);
    setCurrentCards(null);
    setIsLoadingGoals(true);
    try {
      const goals = await LearningPathService.getDocumentGoals(docId);
      if (!signal.aborted) {
        setMicroGoals(goals);
      }
    } catch (e) {
      if (!(e instanceof Error && e.name === 'AbortError')) {
        console.error(e);
      }
    } finally {
      if (!signal.aborted) {
        setIsLoadingGoals(false);
      }
    }
  };

  const handleSelectGoal = async (goalId: string) => {
    if (goalId === currentGoalId) return;
    
    goalAbortRef.current?.abort();
    goalAbortRef.current = new AbortController();
    const signal = goalAbortRef.current.signal;
    
    setCurrentGoalId(goalId);
    setIsLoadingCards(true);
    try {
      const cards = await LearningPathService.getGoalCards(goalId);
      if (!signal.aborted) {
        setCurrentCards(cards);
      }
    } catch (e) {
      if (!(e instanceof Error && e.name === 'AbortError')) {
        console.error(e);
      }
    } finally {
      if (!signal.aborted) {
        setIsLoadingCards(false);
      }
    }
  };

  const handleCompleteGoal = async () => {
    if (!currentGoalId || !currentDocumentId || !learningPath) return;
    try {
      const result = await LearningPathService.completeGoal(currentGoalId);
      
      trackMilestone('complete_goal', { goalId: currentGoalId });
      
      const updatedGoals = microGoals.map(g => 
        g.id === currentGoalId ? { ...g, isCompleted: true } : g
      );
      setMicroGoals(updatedGoals);

      if (result.documentCompleted) {
        const updatedDocs = learningPath.documents.map(d => 
          d.id === currentDocumentId ? { ...d, isCompleted: true } : d
        );
        setLearningPath({ ...learningPath, documents: updatedDocs });
        setShowMapModal(true);
      } else {
        const nextGoal = updatedGoals.find(g => !g.isCompleted);
        if (nextGoal) {
          handleSelectGoal(nextGoal.id);
        }
      }
    } catch (e) {
      console.error(e);
    }
  };

  if (isLoadingPath) {
    return (
      <div className="h-full flex flex-col items-center justify-center bg-canvas">
        <Loader2 size={40} className="animate-spin text-bright-pink mb-4" />
        <p className="font-bold text-ink/70">正在加载学习路径...</p>
      </div>
    );
  }

  if (isGeneratingPath) {
    return (
      <div className="h-full flex flex-col items-center justify-center bg-canvas">
        <Loader2 size={40} className="animate-spin text-bright-pink mb-4" />
        <p className="font-bold text-ink/70">AI 正在为您规划专属学习路线，请稍候...</p>
        <p className="text-sm text-ink/50 mt-2">正在生成完整学习路径和任务拆解...</p>
      </div>
    );
  }

  if (!learningPath) {
    return <LearningKbSelect onStart={handleStartPath} />;
  }

  const currentDocument = learningPath.documents.find(d => d.id === currentDocumentId);

  // Document list view
  if (!currentDocumentId) {
    const completedCount = learningPath.documents.filter(d => d.isCompleted).length;
    const totalCount = learningPath.documents.length;
    const progress = totalCount > 0 ? Math.round((completedCount / totalCount) * 100) : 0;

    return (
      <div className="h-full w-full flex bg-canvas overflow-y-auto custom-scrollbar">
        <div className="flex-1 flex flex-col items-center p-8">
          <div className="w-full max-w-2xl">
            <div className="mb-6">
              <h2 className="text-2xl font-black italic mb-2 text-ink">{learningPath.title}</h2>
              <p className="text-sm text-ink/60 mb-3">选择一个大任务开始学习</p>
              <div className="flex items-center gap-3 mb-2">
                <span className="text-xs font-bold text-ink/60">{completedCount}/{totalCount} 已完成</span>
                <div className="flex-1 h-2 bg-ink/10 rounded-full overflow-hidden">
                  <div className="h-full bg-grass-green rounded-full transition-all" style={{ width: `${progress}%` }} />
                </div>
                <span className="text-xs font-bold text-grass-green">{progress}%</span>
              </div>
            </div>
            <div className="space-y-3">
              {learningPath.documents.map((doc, idx) => (
                <button
                  key={doc.id}
                  onClick={() => handleSelectDocument(doc.id)}
                  className={`w-full text-left p-4 border-4 border-ink bg-white shadow-[4px_4px_0px_0px_rgba(0,0,0,1)] hover:translate-x-0.5 hover:translate-y-0.5 hover:shadow-none transition-all flex items-center gap-4 ${doc.isCompleted ? 'opacity-60' : ''}`}
                >
                  <span className={`w-8 h-8 flex items-center justify-center font-black text-sm border-2 border-ink shrink-0 ${doc.isCompleted ? 'bg-grass-green text-white' : 'bg-bright-yellow'}`}>
                    {doc.isCompleted ? '✓' : idx + 1}
                  </span>
                  <div className="flex-1 min-w-0">
                    <span className="font-bold truncate block">{doc.title}</span>
                  </div>
                  {doc.isCompleted && <span className="text-xs font-bold text-grass-green shrink-0">已完成</span>}
                </button>
              ))}
            </div>
            <button
              onClick={() => setShowMapModal(true)}
              className="mt-6 px-4 py-2 text-sm font-bold text-ink/60 hover:text-ink transition-colors"
            >
              查看知识星盘
            </button>
          </div>
        </div>
        {showMapModal && (
          <LearningMapModal 
            path={learningPath}
            currentDocumentId={currentDocumentId}
            onClose={() => setShowMapModal(false)}
            onSelectDocument={handleSelectDocument}
          />
        )}
      </div>
    );
  }

  // Goal list view
  if (currentDocumentId && !currentGoalId && microGoals.length > 0) {
    const completedGoals = microGoals.filter(g => g.isCompleted).length;
    const totalGoals = microGoals.length;
    const goalProgress = totalGoals > 0 ? Math.round((completedGoals / totalGoals) * 100) : 0;

    return (
      <div className="h-full w-full flex bg-canvas overflow-hidden relative">
        <LearningSidebar 
          documentTitle={currentDocument?.title || '未选择文档'}
          goals={microGoals}
          currentGoalId={currentGoalId} 
          onSelectGoal={handleSelectGoal} 
          onOpenMap={() => setShowMapModal(true)}
        />
        <div className="flex-1 flex flex-col items-center justify-center p-8 overflow-y-auto custom-scrollbar">
          <div className="w-20 h-20 bg-bright-yellow rounded-full flex items-center justify-center mb-6 border-4 border-ink shadow-[4px_4px_0px_0px_rgba(0,0,0,1)]">
            <span className="text-3xl">🎯</span>
          </div>
          <h3 className="text-xl font-black mb-2">{currentDocument?.title}</h3>
          <p className="text-sm text-ink/60 mb-3">从左侧选择一个学习目标开始</p>
          <div className="flex items-center gap-3 mb-6 w-full max-w-lg">
            <span className="text-xs font-bold text-ink/60">{completedGoals}/{totalGoals} 已完成</span>
            <div className="flex-1 h-2 bg-ink/10 rounded-full overflow-hidden">
              <div className="h-full bg-grass-green rounded-full transition-all" style={{ width: `${goalProgress}%` }} />
            </div>
          </div>
          <div className="w-full max-w-lg space-y-2">
            {microGoals.map((goal, idx) => (
              <button
                key={goal.id}
                onClick={() => handleSelectGoal(goal.id)}
                className={`w-full text-left p-3 border-2 border-ink bg-white shadow-[2px_2px_0px_0px_rgba(0,0,0,1)] hover:shadow-none hover:translate-x-0.5 hover:translate-y-0.5 transition-all flex items-center gap-3 ${goal.isCompleted ? 'opacity-60' : ''}`}
              >
                <span className={`w-6 h-6 flex items-center justify-center font-black text-xs border-2 border-ink shrink-0 ${goal.isCompleted ? 'bg-grass-green text-white' : 'bg-bright-pink text-white'}`}>
                  {goal.isCompleted ? '✓' : idx + 1}
                </span>
                <span className="font-bold text-sm truncate">{goal.title}</span>
              </button>
            ))}
          </div>
        </div>
        {showMapModal && (
          <LearningMapModal 
            path={learningPath}
            currentDocumentId={currentDocumentId}
            onClose={() => setShowMapModal(false)}
            onSelectDocument={handleSelectDocument}
          />
        )}
      </div>
    );
  }

  // Card view
  return (
    <div className="h-full w-full flex bg-canvas overflow-hidden relative">
      <LearningSidebar 
        documentTitle={currentDocument?.title || '未选择文档'}
        goals={microGoals}
        currentGoalId={currentGoalId} 
        onSelectGoal={handleSelectGoal} 
        onOpenMap={() => setShowMapModal(true)}
      />
      
      <div className="flex-1 flex flex-col relative min-w-0 overflow-y-auto custom-scrollbar">
        {(isLoadingGoals || isLoadingCards) && (
          <div className="absolute inset-0 bg-canvas/50 backdrop-blur-sm z-10 flex items-center justify-center">
            <div className="text-center">
              <Loader2 className="animate-spin text-bright-pink mx-auto mb-3" size={40} />
              <p className="font-bold text-ink/70">
                {isLoadingGoals ? '正在加载学习目标...' : 'AI 正在生成学习卡片...'}
              </p>
            </div>
          </div>
        )}
        
        <LearningCards 
          cards={currentCards} 
          onComplete={handleCompleteGoal} 
        />
      </div>

      {currentGoalId && (
        <LearningQA goalId={currentGoalId} documentId={currentDocumentId || undefined} />
      )}

      {showMapModal && (
        <LearningMapModal 
          path={learningPath}
          currentDocumentId={currentDocumentId}
          onClose={() => setShowMapModal(false)}
          onSelectDocument={handleSelectDocument}
        />
      )}
    </div>
  );
};
