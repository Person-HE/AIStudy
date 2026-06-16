import React, { useState, useEffect } from 'react';
import { motion } from 'motion/react';
import {
  Trophy, Target, Zap, Calendar, Award,
  CheckCircle2, ArrowLeft, Flame, BookOpen,
  RefreshCw, RotateCcw, ChevronRight, ChevronLeft,
  CalendarDays, BookMarked, Clock, TrendingUp,
  Brain, ListChecks,
} from 'lucide-react';
import { HandCard, HandButton } from '../shared';
import { useGamification } from '../feedback/GamificationProvider';
import { Leaderboard } from '../assessment/Leaderboard';
import { AIAgentService } from '../../services/AIAgentService';
import { KBService } from '../../services/KBService';
import { LearningPathService } from '../../services/LearningPathService';
import { GamificationService } from '../../services/GamificationService';
import {
  KBNode, StreakData, KBMasteryOverview, CalendarDay,
} from '../../types';

interface Props {
  kbData: KBNode[];
  onBack: () => void;
  onNavigate?: (module: 'KB' | 'LEARN' | 'EXAM' | 'TODAY') => void;
}

const STATUS_COLORS: Record<string, string> = {
  new: 'bg-gray-400', learning: 'bg-bright-yellow', mastered: 'bg-grass-green',
  review: 'bg-deep-blue', pending: 'bg-gray-300',
};
const STATUS_LABELS: Record<string, string> = {
  new: '未学习', learning: '学习中', mastered: '已掌握', review: '复习中', pending: '待学习',
};
const CALENDAR_STATUS_DOT: Record<string, string> = {
  completed: 'bg-grass-green', in_progress: 'bg-bright-yellow', missed: 'bg-bright-pink', partial: 'bg-vibrant-orange',
};

export const MyLearningView: React.FC<Props> = ({ kbData, onBack, onNavigate }) => {
  const { points: contextPoints, level: contextLevel } = useGamification();

  const [kbs, setKbs] = useState<any[]>([]);
  const [selectedKbId, setSelectedKbId] = useState<string>('');
  const [streakData, setStreakData] = useState<StreakData | null>(null);
  const [masteryOverview, setMasteryOverview] = useState<KBMasteryOverview | null>(null);
  const [backendPoints, setBackendPoints] = useState<number>(0);
  const [backendLevel, setBackendLevel] = useState<number>(1);
  const [dueReviews, setDueReviews] = useState<{ reviews: any[]; totalCount: number } | null>(null);
  const [loading, setLoading] = useState(true);
  
  const [learningPath, setLearningPath] = useState<any>(null);
  
  // 日历状态
  const [calendarYear, setCalendarYear] = useState(new Date().getFullYear());
  const [calendarMonth, setCalendarMonth] = useState(new Date().getMonth());
  const [selectedDate, setSelectedDate] = useState<string>(new Date().toISOString().split('T')[0]);
  const [calendarDays, setCalendarDays] = useState<CalendarDay[]>([]);
  const [dayCalData, setDayCalData] = useState<CalendarDay | null>(null);
  
  const [activeTab, setActiveTab] = useState<'plan' | 'mastery' | 'review'>('plan');

  const points = backendPoints || contextPoints;
  const level = backendPoints ? backendLevel : contextLevel;

  useEffect(() => {
    const init = async () => {
      try {
        const fetchedKbs = await KBService.getKnowledgeBases();
        setKbs(fetchedKbs);
        if (fetchedKbs.length > 0) setSelectedKbId(fetchedKbs[0].id);
      } catch {}
    };
    init();
  }, []);

  useEffect(() => {
    if (!selectedKbId) return;
    loadAllData(selectedKbId);
  }, [selectedKbId]);

  useEffect(() => {
    loadCalendarData();
  }, [calendarYear, calendarMonth]);

  useEffect(() => {
    const calDay = calendarDays.find(d => d.date === selectedDate);
    setDayCalData(calDay || null);
  }, [selectedDate, calendarDays]);

  const loadAllData = async (kbId: string) => {
    setLoading(true);
    try {
      const results = await Promise.allSettled([
        AIAgentService.getStreak(),
        AIAgentService.getKBMasteryOverview(kbId),
        GamificationService.fetchGamificationState(),
        AIAgentService.getDueReviews(kbId),
        LearningPathService.getActivePath(),
      ]);

      const [streakRes, masteryRes, gamRes, dueRes, pathRes] = results;
      if (streakRes.status === 'fulfilled') setStreakData(streakRes.value as StreakData);
      if (masteryRes.status === 'fulfilled') setMasteryOverview(masteryRes.value as KBMasteryOverview);
      if (gamRes.status === 'fulfilled') {
        setBackendPoints(gamRes.value.points);
        setBackendLevel(gamRes.value.level);
      }
      if (dueRes.status === 'fulfilled') setDueReviews(dueRes.value as { reviews: any[]; totalCount: number });
      if (pathRes.status === 'fulfilled' && pathRes.value) setLearningPath(pathRes.value);
    } catch (e) { console.error('Failed to load data:', e); }
    finally { setLoading(false); }
  };

  const loadCalendarData = async () => {
    try {
      const result = await AIAgentService.getCalendarData(calendarYear, calendarMonth + 1);
      const cal = result as { calendar: CalendarDay[] };
      setCalendarDays(cal?.calendar || []);
    } catch (e) { console.error('Failed to load calendar:', e); }
  };

  const handleDateClick = (dateStr: string) => {
    setSelectedDate(dateStr);
  };

  const handlePrevMonth = () => {
    if (calendarMonth === 0) { setCalendarMonth(11); setCalendarYear(calendarYear - 1); }
    else setCalendarMonth(calendarMonth - 1);
  };

  const handleNextMonth = () => {
    if (calendarMonth === 11) { setCalendarMonth(0); setCalendarYear(calendarYear + 1); }
    else setCalendarMonth(calendarMonth + 1);
  };

  const totalNodes = masteryOverview?.totalNodes || 0;
  const masteredNodes = masteryOverview ? Math.round(masteryOverview.masteredRate * totalNodes) : 0;
  const learningNodes = masteryOverview ? Math.round(masteryOverview.learningRate * totalNodes) : 0;
  const newNodes = totalNodes - masteredNodes - learningNodes;
  const masteredRate = masteryOverview ? Math.round(masteryOverview.masteredRate * 100) : 0;

  const selectedKbTitle = kbs.find(k => k.id === selectedKbId)?.title || '';

  const pathCompleted = learningPath?.documents?.filter((d: any) => d.isCompleted).length || 0;
  const pathTotal = learningPath?.documents?.length || 0;
  const pathProgress = pathTotal > 0 ? Math.round((pathCompleted / pathTotal) * 100) : 0;

  const now = new Date();
  const daysInMonth = new Date(calendarYear, calendarMonth + 1, 0).getDate();
  const firstDayOfWeek = new Date(calendarYear, calendarMonth, 1).getDay();
  const calendarMap = new Map<string, CalendarDay>();
  calendarDays.forEach(d => calendarMap.set(d.date, d));
  const monthLabel = `${calendarYear}年${calendarMonth + 1}月`;
  const weekDays = ['日', '一', '二', '三', '四', '五', '六'];

  const isToday = selectedDate === now.toISOString().split('T')[0];

  const stats = [
    { label: '总积分', value: points, icon: <Trophy className="text-bright-yellow" />, color: 'bg-bright-yellow/10' },
    { label: '等级', value: `LV.${level}`, icon: <Award className="text-vibrant-orange" />, color: 'bg-vibrant-orange/10' },
    { label: '已掌握', value: masteredNodes, icon: <CheckCircle2 className="text-grass-green" />, color: 'bg-grass-green/10' },
    { label: '连续天数', value: streakData?.currentStreak ?? 0, icon: <Flame className="text-bright-pink" />, color: 'bg-bright-pink/10' },
  ];

  if (loading) {
    return (
      <div className="flex items-center justify-center h-full">
        <motion.div animate={{ rotate: 360 }} transition={{ repeat: Infinity, duration: 1, ease: 'linear' }}>
          <RefreshCw className="w-10 h-10 text-ink" />
        </motion.div>
      </div>
    );
  }

  return (
    <div className="h-full flex flex-col bg-canvas overflow-y-auto custom-scrollbar p-8">
      <div className="flex items-center gap-4 mb-6">
        <button onClick={onBack} className="p-2 hover:bg-ink/5 rounded-full transition-colors">
          <ArrowLeft size={24} />
        </button>
        <h1 className="text-4xl font-black italic tracking-tight">我的学习看板</h1>
        <div className="ml-auto flex items-center gap-3">
          <select value={selectedKbId} onChange={e => setSelectedKbId(e.target.value)}
            className="px-3 py-2 border-2 border-ink rounded-lg text-sm font-bold bg-white outline-none focus:border-bright-pink">
            {kbs.map(kb => <option key={kb.id} value={kb.id}>{kb.title}</option>)}
          </select>
        </div>
      </div>

      {/* 统计 + 日历 + 选中日期状态 - 顶部全局区域 */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-6">
        <div className="lg:col-span-1 grid grid-cols-2 gap-4">
          {stats.map((stat, i) => (
            <motion.div key={i} initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.1 }}>
              <HandCard className={`p-3 flex flex-col items-center text-center ${stat.color} border-2 border-ink`}>
                <div className="mb-1">{stat.icon}</div>
                <div className="text-xl font-black">{stat.value}</div>
                <div className="text-[9px] font-bold uppercase opacity-60">{stat.label}</div>
              </HandCard>
            </motion.div>
          ))}
        </div>

        {/* 日历 */}
        <div className="lg:col-span-1">
          <HandCard className="p-4 bg-white border-4 border-ink shadow-[4px_4px_0px_0px_rgba(0,0,0,1)]">
            <div className="flex items-center justify-between mb-3">
              <button onClick={handlePrevMonth} className="p-1 hover:bg-ink/5 rounded"><ChevronLeft size={18} /></button>
              <h3 className="text-sm font-black">{monthLabel}</h3>
              <button onClick={handleNextMonth} className="p-1 hover:bg-ink/5 rounded"><ChevronRight size={18} /></button>
            </div>
            <div className="grid grid-cols-7 gap-0.5 mb-1">
              {weekDays.map(d => <div key={d} className="text-center text-[10px] font-bold opacity-40 py-0.5">{d}</div>)}
            </div>
            <div className="grid grid-cols-7 gap-0.5">
              {Array.from({ length: firstDayOfWeek }).map((_, i) => <div key={`empty-${i}`} className="h-7" />)}
              {Array.from({ length: daysInMonth }).map((_, i) => {
                const day = i + 1;
                const dateStr = `${calendarYear}-${String(calendarMonth + 1).padStart(2, '0')}-${String(day).padStart(2, '0')}`;
                const calDay = calendarMap.get(dateStr);
                const isTodayDay = dateStr === now.toISOString().split('T')[0];
                const isSelected = selectedDate === dateStr;
                const dotColor = calDay?.hasTask ? CALENDAR_STATUS_DOT[calDay.status || ''] || 'bg-gray-300' : null;
                return (
                  <button key={day} onClick={() => handleDateClick(dateStr)}
                    className={`h-7 flex flex-col items-center justify-center rounded text-xs font-bold relative transition-all cursor-pointer
                      ${isTodayDay ? 'bg-ink text-white' : isSelected ? 'bg-bright-pink/20 border-2 border-bright-pink' : 'hover:bg-ink/5'}
                      ${calDay?.hasTask ? '' : 'opacity-40'}`}>
                    {day}
                    {dotColor && <div className={`absolute bottom-0 w-1 h-1 rounded-full ${dotColor}`} />}
                  </button>
                );
              })}
            </div>
            <div className="flex items-center gap-2 mt-2 text-[9px] font-bold opacity-50">
              <span className="flex items-center gap-0.5"><div className="w-1.5 h-1.5 rounded-full bg-grass-green" />完成</span>
              <span className="flex items-center gap-0.5"><div className="w-1.5 h-1.5 rounded-full bg-bright-yellow" />进行</span>
              <span className="flex items-center gap-0.5"><div className="w-1.5 h-1.5 rounded-full bg-bright-pink" />未完</span>
            </div>
          </HandCard>
        </div>

        {/* 选中日期的学习状态 */}
        <div className="lg:col-span-1">
          <HandCard className="p-4 bg-white border-4 border-ink shadow-[4px_4px_0px_0px_rgba(0,0,0,1)]">
            <h3 className="text-sm font-black flex items-center gap-2 mb-3">
              <CalendarDays size={16} className="text-vibrant-orange" />
              {isToday ? '今日' : selectedDate} 学习情况
            </h3>
            <div className="space-y-3">
              <div className="grid grid-cols-2 gap-2">
                <div className="p-2 bg-canvas/30 rounded-lg">
                  <div className="text-[10px] font-bold text-ink/50">学习时长</div>
                  <div className="flex items-center gap-1">
                    <Clock size={12} className="text-deep-blue" />
                    <span className="text-lg font-black">{dayCalData ? (dayCalData.completedCount || 0) * 15 : 0}</span>
                    <span className="text-[10px] text-ink/50">分钟</span>
                  </div>
                </div>
                <div className="p-2 bg-canvas/30 rounded-lg">
                  <div className="text-[10px] font-bold text-ink/50">任务完成</div>
                  <div className="flex items-center gap-1">
                    <Target size={12} className="text-grass-green" />
                    <span className="text-lg font-black">{dayCalData?.completedCount || 0}</span>
                    <span className="text-[10px] text-ink/50">/ {dayCalData?.totalCount || 0}</span>
                  </div>
                </div>
              </div>
              {dayCalData && dayCalData.totalCount > 0 && (
                <div>
                  <div className="flex items-center justify-between text-[10px] font-bold mb-1">
                    <span className="text-ink/60">完成率</span>
                    <span>{Math.round((dayCalData.completedCount / dayCalData.totalCount) * 100)}%</span>
                  </div>
                  <div className="w-full h-1.5 bg-ink/10 rounded-full overflow-hidden">
                    <div className="h-full bg-grass-green rounded-full" style={{ width: `${(dayCalData.completedCount / dayCalData.totalCount) * 100}%` }} />
                  </div>
                </div>
              )}
              {!dayCalData?.hasTask && (
                <div className="text-center text-xs text-ink/40 py-2">当天无学习记录</div>
              )}
            </div>
          </HandCard>
        </div>
      </div>

      {/* Tab 切换 */}
      <div className="flex gap-2 mb-6">
        {[
          { key: 'plan', label: '学习计划', icon: <ListChecks size={16} /> },
          { key: 'mastery', label: '知识掌握', icon: <BookOpen size={16} /> },
          { key: 'review', label: '复习模块', icon: <RotateCcw size={16} /> },
        ].map(tab => (
          <button key={tab.key} onClick={() => setActiveTab(tab.key as any)}
            className={`px-4 py-2 font-bold text-sm border-2 border-ink transition-all flex items-center gap-2
              ${activeTab === tab.key ? 'bg-ink text-white shadow-[3px_3px_0px_0px_rgba(0,0,0,1)]' : 'bg-white text-ink shadow-[2px_2px_0px_0px_rgba(0,0,0,1)] hover:shadow-none hover:translate-x-0.5 hover:translate-y-0.5'}`}>
            {tab.icon}{tab.label}
          </button>
        ))}
      </div>

      {/* 学习计划 Tab - 展示整体计划时间表 */}
      {activeTab === 'plan' && (
        <div className="space-y-6">
          {learningPath ? (
            <>
              <HandCard className="p-6 bg-white border-4 border-ink shadow-[4px_4px_0px_0px_rgba(0,0,0,1)]">
                <div className="flex items-center justify-between mb-4">
                  <h3 className="text-xl font-black flex items-center gap-2">
                    <BookMarked size={20} className="text-vibrant-orange" /> {learningPath.title || '学习计划'}
                  </h3>
                  <HandButton variant="default" className="text-xs px-3 py-1.5" onClick={() => onNavigate?.('LEARN')}>
                    前往学习 <ChevronRight size={14} className="inline" />
                  </HandButton>
                </div>
                <div className="mb-4">
                  <div className="flex items-center justify-between text-sm font-bold mb-2">
                    <span>总进度</span>
                    <span>{pathCompleted}/{pathTotal} 大任务 · {pathProgress}%</span>
                  </div>
                  <div className="w-full h-4 bg-ink/10 rounded-full overflow-hidden">
                    <motion.div className="h-full bg-vibrant-orange rounded-full" initial={{ width: 0 }} animate={{ width: `${pathProgress}%` }} transition={{ duration: 0.8 }} />
                  </div>
                </div>
                <div className="grid grid-cols-4 gap-3">
                  <div className="text-center p-2 rounded-lg bg-vibrant-orange/10">
                    <div className="text-lg font-black text-vibrant-orange">{pathTotal}</div>
                    <div className="text-[10px] font-bold opacity-60">总任务</div>
                  </div>
                  <div className="text-center p-2 rounded-lg bg-grass-green/10">
                    <div className="text-lg font-black text-grass-green">{pathCompleted}</div>
                    <div className="text-[10px] font-bold opacity-60">已完成</div>
                  </div>
                  <div className="text-center p-2 rounded-lg bg-deep-blue/10">
                    <div className="text-lg font-black text-deep-blue">{dueReviews?.totalCount || 0}</div>
                    <div className="text-[10px] font-bold opacity-60">待复习</div>
                  </div>
                  <div className="text-center p-2 rounded-lg bg-bright-yellow/10">
                    <div className="text-lg font-black text-bright-yellow">{pathTotal - pathCompleted}</div>
                    <div className="text-[10px] font-bold opacity-60">待学习</div>
                  </div>
                </div>
              </HandCard>

              {/* 学习计划时间表 */}
              <HandCard className="p-6 bg-white border-4 border-ink shadow-[4px_4px_0px_0px_rgba(0,0,0,1)]">
                <h3 className="text-lg font-black flex items-center gap-2 mb-4">
                  <CalendarDays size={18} className="text-deep-blue" /> 学习计划时间表
                </h3>
                <div className="space-y-3">
                  {(() => {
                    // 生成每日计划时间表
                    const docs = learningPath.documents || [];
                    const today = new Date();
                    const docsPerDay = 2;
                    const totalDays = Math.ceil(docs.length / docsPerDay);
                    const timeline = [];
                    
                    for (let day = 0; day < Math.min(totalDays, 14); day++) {
                      const dayDate = new Date(today);
                      dayDate.setDate(dayDate.getDate() + day);
                      const startIdx = day * docsPerDay;
                      const endIdx = Math.min(startIdx + docsPerDay, docs.length);
                      const dayDocs = docs.slice(startIdx, endIdx);
                      const isToday = dayDate.toISOString().split('T')[0] === today.toISOString().split('T')[0];
                      
                      timeline.push(
                        <div key={day} className={`relative pl-8 pb-4 border-l-4 ${isToday ? 'border-grass-green' : 'border-ink/10'}`}>
                          <div className={`absolute left-[-9px] top-0 w-4 h-4 rounded-full border-2 border-ink ${isToday ? 'bg-grass-green' : 'bg-bright-yellow'}`} />
                          <div className="flex items-center gap-2 mb-2">
                            <span className={`px-2 py-0.5 text-xs font-bold rounded ${isToday ? 'bg-grass-green text-white' : 'bg-ink/10 text-ink/60'}`}>
                              第{day + 1}天
                            </span>
                            <span className="text-sm font-bold">{dayDate.toISOString().split('T')[0]}</span>
                            {isToday && <span className="text-xs font-bold text-grass-green">今天</span>}
                          </div>
                          <div className="space-y-1">
                            {dayDocs.map((doc: any, i: number) => (
                              <div key={i} className={`flex items-center gap-2 text-sm ${doc.isCompleted ? 'text-grass-green' : 'text-ink/80'}`}>
                                <span className={`w-4 h-4 flex items-center justify-center text-[10px] border shrink-0 ${doc.isCompleted ? 'border-grass-green bg-grass-green text-white' : 'border-ink/30'}`}>
                                  {doc.isCompleted ? '✓' : '→'}
                                </span>
                                <span className={doc.isCompleted ? 'line-through' : ''}>{doc.title}</span>
                              </div>
                            ))}
                          </div>
                        </div>
                      );
                    }
                    return timeline;
                  })()}
                  {learningPath.documents.length > 28 && (
                    <div className="text-center text-xs text-ink/40 py-2">
                      ... 还有更多天的学习计划
                    </div>
                  )}
                </div>
              </HandCard>
            </>
          ) : (
            <HandCard className="p-8 text-center">
              <ListChecks size={48} className="mx-auto text-vibrant-orange mb-4" />
              <h3 className="text-xl font-black mb-2">还没有学习计划</h3>
              <p className="text-ink/60 mb-6">请先在「智能学习路径」页面生成学习计划</p>
              <HandButton variant="primary" onClick={() => onNavigate?.('LEARN')}>去生成学习计划</HandButton>
            </HandCard>
          )}
        </div>
      )}

      {/* 知识掌握 Tab - 展示整体掌握情况 */}
      {activeTab === 'mastery' && (
        <HandCard className="p-6 bg-white border-4 border-ink shadow-[4px_4px_0px_0px_rgba(0,0,0,1)]">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-xl font-black flex items-center gap-2">
              <BookOpen size={20} className="text-deep-blue" /> {selectedKbTitle} 整体掌握情况
            </h3>
            {masteryOverview && <span className="text-sm font-bold text-grass-green">掌握率 {masteredRate}%</span>}
          </div>
          {masteryOverview?.statusDistribution && Object.keys(masteryOverview.statusDistribution).length > 0 ? (
            <div className="space-y-4">
              <div className="w-full h-8 border-2 border-ink rounded-lg overflow-hidden flex">
                {Object.entries(masteryOverview.statusDistribution).map(([status, count]) => {
                  const numCount = Number(count);
                  const pct = totalNodes > 0 ? (numCount / totalNodes) * 100 : 0;
                  return (
                    <motion.div key={status} className={`${STATUS_COLORS[status] || 'bg-gray-300'} h-full`} initial={{ width: 0 }} animate={{ width: `${pct}%` }} transition={{ duration: 0.6 }} title={`${STATUS_LABELS[status] || status}: ${count}`} />
                  );
                })}
              </div>
              <div className="grid grid-cols-3 gap-3">
                <div className="text-center p-4 rounded-lg bg-grass-green/10 border border-grass-green/20">
                  <div className="text-2xl font-black text-grass-green">{masteredNodes}</div>
                  <div className="text-xs font-bold opacity-60">已掌握</div>
                </div>
                <div className="text-center p-4 rounded-lg bg-bright-yellow/10 border border-bright-yellow/20">
                  <div className="text-2xl font-black text-bright-yellow">{learningNodes}</div>
                  <div className="text-xs font-bold opacity-60">学习中</div>
                </div>
                <div className="text-center p-4 rounded-lg bg-ink/5 border border-ink/10">
                  <div className="text-2xl font-black text-ink/60">{newNodes}</div>
                  <div className="text-xs font-bold opacity-60">待学习</div>
                </div>
              </div>
            </div>
          ) : (
            <div className="text-center py-8 text-sm opacity-40">暂无掌握度数据</div>
          )}
        </HandCard>
      )}

      {/* 复习模块 Tab - 基于遗忘曲线的复习计划 */}
      {activeTab === 'review' && (
        <HandCard className="p-6 bg-white border-4 border-ink shadow-[4px_4px_0px_0px_rgba(0,0,0,1)]">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-xl font-black flex items-center gap-2">
              <RotateCcw size={20} className="text-deep-blue" /> 复习计划（遗忘曲线）
            </h3>
            {dueReviews && dueReviews.totalCount > 0 && (
              <span className="text-xs font-bold bg-deep-blue/20 text-deep-blue px-2 py-1 rounded">
                {dueReviews.totalCount} 项待复习
              </span>
            )}
          </div>
          {dueReviews && dueReviews.totalCount > 0 ? (
            <div className="space-y-4">
              {/* 复习优先级分布 */}
              <div className="grid grid-cols-3 gap-3 mb-4">
                <div className="text-center p-3 rounded-lg bg-bright-pink/10 border border-bright-pink/20">
                  <div className="text-lg font-black text-bright-pink">
                    {(dueReviews.reviews || []).filter((r: any) => (r.retentionRate || 0) < 0.3).length}
                  </div>
                  <div className="text-[10px] font-bold opacity-60">急需复习</div>
                  <div className="text-[9px] text-bright-pink">记忆率 &lt;30%</div>
                </div>
                <div className="text-center p-3 rounded-lg bg-vibrant-orange/10 border border-vibrant-orange/20">
                  <div className="text-lg font-black text-vibrant-orange">
                    {(dueReviews.reviews || []).filter((r: any) => (r.retentionRate || 0) >= 0.3 && (r.retentionRate || 0) < 0.7).length}
                  </div>
                  <div className="text-[10px] font-bold opacity-60">建议复习</div>
                  <div className="text-[9px] text-vibrant-orange">记忆率 30-70%</div>
                </div>
                <div className="text-center p-3 rounded-lg bg-grass-green/10 border border-grass-green/20">
                  <div className="text-lg font-black text-grass-green">
                    {(dueReviews.reviews || []).filter((r: any) => (r.retentionRate || 0) >= 0.7).length}
                  </div>
                  <div className="text-[10px] font-bold opacity-60">尚可巩固</div>
                  <div className="text-[9px] text-grass-green">记忆率 ≥70%</div>
                </div>
              </div>

              {/* 复习计划列表 */}
              <div className="space-y-2 max-h-96 overflow-y-auto custom-scrollbar">
                {(dueReviews.reviews || [])
                  .sort((a: any, b: any) => (a.retentionRate || 0) - (b.retentionRate || 0))
                  .slice(0, 15)
                  .map((review: any, i: number) => {
                    const retention = Math.round((review.retentionRate || 0) * 100);
                    const barColor = retention < 30 ? 'bg-bright-pink' : retention < 70 ? 'bg-vibrant-orange' : 'bg-grass-green';
                    const priority = retention < 30 ? '紧急' : retention < 70 ? '建议' : '可延后';
                    const priorityColor = retention < 30 ? 'text-bright-pink' : retention < 70 ? 'text-vibrant-orange' : 'text-grass-green';
                    const nextReview = review.nextReview ? new Date(review.nextReview).toLocaleDateString('zh-CN') : '待定';
                    
                    return (
                      <div key={i} className="flex items-center gap-3 p-3 bg-canvas/30 rounded-lg">
                        <div className="flex-1 min-w-0">
                          <div className="flex items-center gap-2 mb-1">
                            <span className={`text-xs font-bold ${priorityColor}`}>[{priority}]</span>
                            <span className="text-xs font-bold truncate">知识点 {review.nodeId?.slice(0, 8)}...</span>
                          </div>
                          <div className="w-full h-2 bg-ink/10 rounded-full overflow-hidden">
                            <div className={`h-full ${barColor} rounded-full transition-all`} style={{ width: `${retention}%` }} />
                          </div>
                          <div className="flex items-center justify-between mt-1 text-[10px] text-ink/50">
                            <span>记忆率 {retention}% · 第{review.repetition || 0}次复习</span>
                            <span>下次复习: {nextReview}</span>
                          </div>
                        </div>
                      </div>
                    );
                  })}
              </div>

              {/* 复习建议 */}
              <div className="p-4 bg-deep-blue/5 rounded-lg border-2 border-deep-blue/20">
                <div className="flex items-center gap-2 mb-2">
                  <Brain size={16} className="text-deep-blue" />
                  <span className="font-bold text-sm text-deep-blue">遗忘曲线复习建议</span>
                </div>
                <div className="text-xs text-ink/60 space-y-1">
                  <p>• 记忆率低于30%的知识点需要立即复习，否则很快会遗忘</p>
                  <p>• 记忆率30-70%的知识点建议在今天内复习一次</p>
                  <p>• 记忆率70%以上的知识点可以适当延后复习</p>
                  <p>• 每次复习后，系统会根据遗忘曲线自动调整下次复习时间</p>
                </div>
              </div>
            </div>
          ) : (
            <div className="text-center py-6">
              <CheckCircle2 size={40} className="mx-auto text-grass-green mb-2" />
              <p className="font-bold text-grass-green">暂无需要复习的内容</p>
              <p className="text-xs text-ink/50 mt-1">完成学习后，系统会根据遗忘曲线自动安排复习</p>
            </div>
          )}
        </HandCard>
      )}
    </div>
  );
};
