import React, { useState, useEffect } from 'react';
import { motion } from 'motion/react';
import {
  BookOpen, Clock, Flame, Target, RefreshCw,
  Calendar, GraduationCap, Zap,
  CheckCircle2, RotateCcw, Play, ArrowRight,
} from 'lucide-react';
import { HandCard, HandButton } from '../shared';
import { AIAgentService } from '../../services/AIAgentService';
import { KBService } from '../../services/KBService';
import { LearningPathService } from '../../services/LearningPathService';
import { useGuide } from '../../contexts/GuideContext';
import type {
  DailyTask, StreakData, ReviewSchedule, StudyPlan, KBMasteryOverview,
} from '../../types';

interface TodayViewProps {
  onNavigate: (module: 'KB' | 'LEARN' | 'EXAM' | 'MY_LEARNING') => void;
}

export const TodayView: React.FC<TodayViewProps> = ({ onNavigate }) => {
  const [todayTask, setTodayTask] = useState<DailyTask | null>(null);
  const [streak, setStreak] = useState<StreakData | null>(null);
  const [dueReviews, setDueReviews] = useState<ReviewSchedule[]>([]);
  const [activePlan, setActivePlan] = useState<StudyPlan | null>(null);
  const [masteryOverview, setMasteryOverview] = useState<KBMasteryOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [kbs, setKbs] = useState<any[]>([]);
  const [selectedKbId, setSelectedKbId] = useState<string>('');
  const [generating, setGenerating] = useState(false);
  const [learningPath, setLearningPath] = useState<any>(null);

  const { consumePendingData } = useGuide();

  useEffect(() => {
    const aiData = consumePendingData();
    if (aiData?.result) {
      const result = aiData.result as any;
      const endpoint = aiData.apiCall.endpoint;
      if (endpoint.includes('/daily-task/generate') && result.taskId) setTodayTask(result);
      else if (endpoint.includes('/plan/create') && result.planId) setActivePlan(result);
    }
  }, []);

  useEffect(() => {
    const init = async () => {
      setLoading(true);
      try {
        const fetchedKbs = await KBService.getKnowledgeBases();
        setKbs(fetchedKbs);
        if (fetchedKbs.length > 0) setSelectedKbId(fetchedKbs[0].id);
      } catch {} finally { setLoading(false); }
    };
    init();
  }, []);

  useEffect(() => {
    if (!selectedKbId) return;
    loadTodayData(selectedKbId);
    
    // 每30秒自动刷新一次
    const interval = setInterval(() => {
      loadTodayData(selectedKbId);
    }, 30000);
    
    return () => clearInterval(interval);
  }, [selectedKbId]);

  const loadTodayData = async (kbId: string) => {
    setLoading(true);
    try {
      const [task, streakData, reviews, plan, path, mastery] = await Promise.allSettled([
        AIAgentService.getTodayTask(),
        AIAgentService.getStreak(),
        AIAgentService.getDueReviews(kbId),
        AIAgentService.getActivePlan(kbId),
        LearningPathService.getActivePath(),
        AIAgentService.getKBMasteryOverview(kbId),
      ]);
      if (task.status === 'fulfilled' && task.value) setTodayTask(task.value);
      if (streakData.status === 'fulfilled' && streakData.value) setStreak(streakData.value);
      if (reviews.status === 'fulfilled' && reviews.value) setDueReviews(reviews.value.reviews || []);
      if (plan.status === 'fulfilled' && plan.value) setActivePlan(plan.value);
      if (path.status === 'fulfilled' && path.value) setLearningPath(path.value);
      if (mastery.status === 'fulfilled' && mastery.value) setMasteryOverview(mastery.value as KBMasteryOverview);
    } catch (e) { console.error('Failed to load today data:', e); }
    finally { setLoading(false); }
  };

  const generateTask = async () => {
    if (!selectedKbId) return;
    setGenerating(true);
    try {
      const task = await AIAgentService.generateDailyTask();
      setTodayTask(task);
      if (!activePlan) {
        try { await AIAgentService.createStudyPlan(selectedKbId, '学习计划'); } catch {}
      }
    } catch (e) { console.error('Failed to generate task:', e); }
    finally { setGenerating(false); }
  };

  const startTask = async () => {
    if (todayTask) {
      try { await AIAgentService.startDailyTask(todayTask.taskId); } catch {}
    }
    onNavigate('LEARN');
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-full">
        <motion.div animate={{ rotate: 360 }} transition={{ repeat: Infinity, duration: 1, ease: 'linear' }}>
          <RefreshCw className="w-10 h-10 text-ink" />
        </motion.div>
      </div>
    );
  }

  if (kbs.length === 0) {
    return (
      <div className="h-full flex flex-col items-center justify-center gap-6 p-8">
        <BookOpen size={64} className="text-ink/20" />
        <h2 className="text-2xl font-black">还没有知识库</h2>
        <p className="text-ink/60 text-center max-w-md">请先去知识库页面创建一个知识库。</p>
        <HandButton variant="primary" onClick={() => onNavigate('KB')}>去创建知识库</HandButton>
      </div>
    );
  }

  const hasTask = !!todayTask && todayTask.nodeIds?.length > 0;
  const hasPlan = !!activePlan;
  const hasLearningPath = !!learningPath;
  const completedCount = todayTask?.completedNodeIds?.length || 0;
  const totalCount = todayTask?.nodeIds?.length || 0;
  const progressPercent = totalCount > 0 ? Math.round((completedCount / totalCount) * 100) : 0;

  // 获取今日要学习的实际文档标题
  const todayLearnDocs = todayTask?.nodeIds?.map(nodeId => {
    const doc = learningPath?.documents?.find((d: any) => d.nodeId === nodeId || d.id === nodeId);
    return { nodeId, title: doc?.title || `知识点`, isCompleted: todayTask.completedNodeIds?.includes(nodeId) };
  }) || [];

  // 今日复习
  const sortedReviews = [...dueReviews].sort((a, b) => a.retentionRate - b.retentionRate);

  const today = new Date();
  const dateStr = today.toLocaleDateString('zh-CN', { year: 'numeric', month: 'long', day: 'numeric', weekday: 'long' });
  const selectedKbTitle = kbs.find(k => k.id === selectedKbId)?.title || '';

  return (
    <div className="h-full overflow-y-auto custom-scrollbar">
      <div className="max-w-5xl mx-auto p-8 space-y-6">
        {/* 头部 */}
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-3xl font-black italic flex items-center gap-3">
              <Calendar className="text-vibrant-orange" /> 今日学习
            </h1>
            <p className="text-ink/60 mt-1 font-bold">{dateStr}</p>
          </div>
          <div className="flex items-center gap-3">
            <select value={selectedKbId} onChange={e => setSelectedKbId(e.target.value)}
              className="px-3 py-2 border-2 border-ink rounded-lg text-sm font-bold bg-white outline-none focus:border-bright-pink">
              {kbs.map(kb => <option key={kb.id} value={kb.id}>{kb.title}</option>)}
            </select>
            <button onClick={() => loadTodayData(selectedKbId)} className="p-2 border-2 border-ink rounded-lg hover:bg-ink/5 transition-colors">
              <RefreshCw size={18} />
            </button>
          </div>
        </div>

        {/* 无学习路径提示 */}
        {!hasLearningPath && (
          <HandCard className="p-8 text-center">
            <GraduationCap size={48} className="mx-auto text-vibrant-orange mb-4" />
            <h3 className="text-xl font-black mb-2">还没有学习计划</h3>
            <p className="text-ink/60 mb-6">请先在「智能学习路径」页面选择知识库生成学习计划。</p>
            <HandButton variant="primary" onClick={() => onNavigate('LEARN')}>去生成学习计划</HandButton>
          </HandCard>
        )}

        {/* 有学习路径但无今日任务 */}
        {hasLearningPath && !hasTask && (
          <HandCard className="p-8 text-center">
            <Target size={48} className="mx-auto text-deep-blue mb-4" />
            <h3 className="text-xl font-black mb-2">今日任务还未生成</h3>
            <p className="text-ink/60 mb-6">点击下方按钮生成今日学习任务。</p>
            <HandButton variant="primary" onClick={generateTask} disabled={generating}>
              {generating ? 'AI正在生成...' : '生成今日任务'}
            </HandButton>
          </HandCard>
        )}

        {/* 今日计划 - 核心区域 */}
        {hasLearningPath && hasTask && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* 今日新学 - 显示实际要学的内容 */}
            <HandCard className="p-6 bg-white border-4 border-ink shadow-[4px_4px_0px_0px_rgba(0,0,0,1)]">
              <div className="flex items-center justify-between mb-4">
                <h3 className="text-lg font-black flex items-center gap-2">
                  <BookOpen className="text-grass-green" /> 今日新学
                </h3>
                <span className="text-xs font-bold bg-grass-green/20 text-grass-green px-2 py-1 rounded">
                  {completedCount}/{totalCount} 已完成
                </span>
              </div>

              <div className="w-full h-3 bg-ink/10 rounded-full overflow-hidden mb-4">
                <motion.div className="h-full bg-grass-green rounded-full" initial={{ width: 0 }} animate={{ width: `${progressPercent}%` }} transition={{ duration: 0.5 }} />
              </div>

              {/* 今日要学习的实际内容 */}
              <div className="space-y-2 mb-4">
                {todayLearnDocs.map((doc, i) => (
                  <div key={i} className={`flex items-center gap-3 p-3 rounded-lg border-2 ${
                    doc.isCompleted ? 'border-grass-green/50 bg-grass-green/10' : 'border-ink/10 bg-canvas/50'
                  }`}>
                    <span className={`w-6 h-6 flex items-center justify-center font-black text-xs border-2 border-ink shrink-0 ${
                      doc.isCompleted ? 'bg-grass-green text-white' : 'bg-bright-yellow'
                    }`}>
                      {doc.isCompleted ? '✓' : i + 1}
                    </span>
                    <span className="font-bold text-sm">{doc.title}</span>
                    {doc.isCompleted && <CheckCircle2 size={14} className="text-grass-green ml-auto" />}
                  </div>
                ))}
              </div>

              <div className="flex items-center gap-3 text-sm font-bold text-ink/60 mb-4">
                <span>预计 {todayTask?.estimatedMinutes || 0} 分钟</span>
              </div>

              <HandButton variant="primary" onClick={startTask} className="w-full">
                <Play size={16} className="inline mr-1" /> 开始今日学习
              </HandButton>
            </HandCard>

            {/* 今日复习 - 基于遗忘曲线 */}
            <HandCard className="p-6 bg-white border-4 border-ink shadow-[4px_4px_0px_0px_rgba(0,0,0,1)]">
              <div className="flex items-center justify-between mb-4">
                <h3 className="text-lg font-black flex items-center gap-2">
                  <RotateCcw className="text-deep-blue" /> 今日复习
                </h3>
                <span className={`text-xs font-bold px-2 py-1 rounded ${dueReviews.length > 0 ? 'bg-deep-blue/20 text-deep-blue' : 'bg-grass-green/20 text-grass-green'}`}>
                  {dueReviews.length > 0 ? `${dueReviews.length} 项待复习` : '无需复习'}
                </span>
              </div>

              {dueReviews.length > 0 ? (
                <div className="space-y-3">
                  <div className="grid grid-cols-3 gap-2 mb-4">
                    <div className="text-center p-3 rounded-lg bg-bright-pink/10">
                      <div className="text-lg font-black text-bright-pink">
                        {sortedReviews.filter(r => r.retentionRate < 0.3).length}
                      </div>
                      <div className="text-[10px] font-bold opacity-60">急需复习</div>
                    </div>
                    <div className="text-center p-3 rounded-lg bg-vibrant-orange/10">
                      <div className="text-lg font-black text-vibrant-orange">
                        {sortedReviews.filter(r => r.retentionRate >= 0.3 && r.retentionRate < 0.7).length}
                      </div>
                      <div className="text-[10px] font-bold opacity-60">建议复习</div>
                    </div>
                    <div className="text-center p-3 rounded-lg bg-grass-green/10">
                      <div className="text-lg font-black text-grass-green">
                        {sortedReviews.filter(r => r.retentionRate >= 0.7).length}
                      </div>
                      <div className="text-[10px] font-bold opacity-60">尚可巩固</div>
                    </div>
                  </div>

                  <div className="space-y-2 max-h-64 overflow-y-auto custom-scrollbar">
                    {sortedReviews.slice(0, 6).map((review, i) => {
                      const retention = Math.round(review.retentionRate * 100);
                      const barColor = retention < 30 ? 'bg-bright-pink' : retention < 70 ? 'bg-vibrant-orange' : 'bg-grass-green';
                      return (
                        <div key={i} className="flex items-center gap-3 p-3 bg-canvas/30 rounded-lg">
                          <div className="flex-1 min-w-0">
                            <div className="text-xs font-bold truncate">知识点 {review.nodeId.slice(0, 8)}...</div>
                            <div className="text-[10px] text-ink/50">第{review.repetition}次复习 · 间隔{review.interval}天</div>
                            <div className="w-full h-1.5 bg-ink/10 rounded-full mt-1 overflow-hidden">
                              <div className={`h-full ${barColor} rounded-full`} style={{ width: `${retention}%` }} />
                            </div>
                          </div>
                          <span className="text-sm font-black shrink-0">{retention}%</span>
                        </div>
                      );
                    })}
                  </div>

                  <HandButton variant="default" onClick={() => onNavigate('MY_LEARNING')} className="w-full">
                    查看全部复习项
                  </HandButton>
                </div>
              ) : (
                <div className="text-center py-6">
                  <CheckCircle2 size={40} className="mx-auto text-grass-green mb-2" />
                  <p className="font-bold text-grass-green">暂无需要复习的内容</p>
                </div>
              )}
            </HandCard>
          </div>
        )}
      </div>
    </div>
  );
};
