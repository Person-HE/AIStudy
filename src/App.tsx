import React, { useState, useEffect, useCallback } from 'react';
import { 
  BookOpen, 
  GraduationCap, 
  ClipboardCheck, 
  Plus, 
  Settings,
  Zap,
  CalendarDays,
} from 'lucide-react';
import { motion, AnimatePresence } from 'motion/react';
import { Onboarding } from './components/user/Onboarding';
import { KBView } from './components/kb/KBView';
import { LearningView } from './components/learning/LearningView';
import { AssessmentView } from './components/assessment/AssessmentView';
import { MyLearningView } from './components/user/MyLearningView';
import { TodayView } from './components/learning/TodayView';
import { Module, UserProfile, KBNode } from './types';
import { HandCard, HandButton } from './components/shared';
import { KBService } from './services/KBService';
import { UserService } from './services/UserService';
import { isAuthenticated } from './services/httpClient';
import { AuthService } from './services/authService';

import { FeedbackProvider, useFeedback } from './components/feedback/FeedbackProvider';
import { GamificationProvider, useGamification } from './components/feedback/GamificationProvider';
import { GuideProvider } from './contexts/GuideContext';
import { GuideOverlay } from './components/Guide/GuideOverlay';
import { UserProfileModal } from './components/user/UserProfileModal';
import { Leaderboard } from './components/assessment/Leaderboard';
import { Trophy, Star, LayoutDashboard } from 'lucide-react';

function AppContent() {
  const [activeModule, setActiveModule] = useState<Module>('TODAY');
  const [kbData, setKbData] = useState<KBNode[]>([]);
  const [selectedNode, setSelectedNode] = useState<KBNode | null>(null);
  const [userProfile, setUserProfile] = useState<UserProfile | null>(null);
  const [isEditing, setIsEditing] = useState(false);
  const [showSettings, setShowSettings] = useState(false);
  const [showProfile, setShowProfile] = useState(false);
  const [showLeaderboard, setShowLeaderboard] = useState(false);
  const [kbRefreshKey, setKbRefreshKey] = useState(0);

  const { setActionHandler } = useFeedback();
  const { points, level } = useGamification();

  const refreshKB = useCallback(async () => {
    try {
      const kbs = await KBService.getKnowledgeBases();
      if (kbs.length > 0) {
        const nodes = await KBService.getKBNodesTree(kbs[0].id);
        setKbData(nodes);
      }
      setKbRefreshKey(prev => prev + 1);
    } catch {}
  }, []);

  useEffect(() => {
    const initAuth = async () => {
      if (!isAuthenticated()) {
        try {
          await AuthService.login('moji_user', 'moji2026');
        } catch {
          try {
            await AuthService.register('moji_user', 'moji@study.local', 'moji2026');
          } catch {
          }
        }
      }
    };

    const loadData = async () => {
      try {
        const profile = await UserService.getUserProfile();
        if (profile && profile.name) {
          setUserProfile(profile);
        }
      } catch {}

      await refreshKB();
    };

    initAuth().then(loadData);
  }, [refreshKB]);

  useEffect(() => {
    setActionHandler((action) => {
      if (action.actionType === 'NAVIGATE') {
        if (action.payload === 'LEARN') setActiveModule('LEARN');
        if (action.payload === 'KB') setActiveModule('KB');
        if (action.payload === 'EXAM') setActiveModule('EXAM');
      } else if (action.actionType === 'OPEN_MODAL') {
        if (action.payload === 'PROFILE') setShowProfile(true);
      }
    });
  }, [setActionHandler]);

  // Guide navigation listener
  useEffect(() => {
    const handleGuideNavigate = (e: Event) => {
      const detail = (e as CustomEvent).detail;
      if (detail?.module) {
        setActiveModule(detail.module as Module);
      }
    };
    window.addEventListener('guide:navigate', handleGuideNavigate);
    return () => window.removeEventListener('guide:navigate', handleGuideNavigate);
  }, []);

  return (
    <div className="flex h-screen w-screen overflow-x-auto overflow-y-hidden text-ink">
      <div className="w-20 shrink-0 bg-deep-blue border-r-4 border-ink flex flex-col items-center py-8 gap-8 z-50 transition-all">
        <div className="w-12 h-12 bg-bright-yellow rounded-xl hand-border flex items-center justify-center mb-4 animate-jitter"><Zap size={28} className="text-ink fill-ink" /></div>
        <nav className="flex flex-col gap-6">
          <button onClick={() => setActiveModule('TODAY')} className={`p-3 rounded-xl transition-all ${activeModule === 'TODAY' ? 'bg-bright-yellow text-ink hand-border scale-110' : 'text-white/60 hover:text-white'}`} title="今日学习"><CalendarDays size={24} /></button>
          <button onClick={() => setActiveModule('KB')} className={`p-3 rounded-xl transition-all ${activeModule === 'KB' ? 'bg-bright-yellow text-ink hand-border scale-110' : 'text-white/60 hover:text-white'}`} title="知识库"><BookOpen size={24} /></button>
          <button onClick={() => setActiveModule('LEARN')} className={`p-3 rounded-xl transition-all ${activeModule === 'LEARN' ? 'bg-bright-yellow text-ink hand-border scale-110' : 'text-white/60 hover:text-white'}`} title="学习路径"><GraduationCap size={24} /></button>
          <button onClick={() => setActiveModule('EXAM')} className={`p-3 rounded-xl transition-all ${activeModule === 'EXAM' ? 'bg-bright-yellow text-ink hand-border scale-110' : 'text-white/60 hover:text-white'}`} title="知识考察"><ClipboardCheck size={24} /></button>
          <button onClick={() => setActiveModule('MY_LEARNING')} className={`p-3 rounded-xl transition-all ${activeModule === 'MY_LEARNING' ? 'bg-bright-yellow text-ink hand-border scale-110' : 'text-white/60 hover:text-white'}`} title="我的学习"><LayoutDashboard size={24} /></button>
        </nav>
        <div className="mt-auto flex flex-col gap-4">
          <button onClick={() => setShowSettings(true)} className="p-3 text-white/40 hover:text-white transition-colors"><Settings size={24} /></button>
          <div className="w-10 h-10 rounded-full border-2 border-white/20 overflow-hidden cursor-pointer" onClick={() => setShowProfile(true)}>
            <img src={`https://api.dicebear.com/7.x/avataaars/svg?seed=${userProfile?.name || 'Felix'}`} alt="Avatar" referrerPolicy="no-referrer" />
          </div>
        </div>
      </div>

      <main className="flex-1 flex flex-col relative">
        <header className="h-16 border-b-4 border-ink bg-white flex items-center px-8 justify-between z-40">
          <div className="flex items-center gap-4">
            <span className="text-2xl font-black italic tracking-tighter uppercase">墨迹学习 <span className="text-bright-pink">MOJI</span></span>
            <div className="h-6 w-px bg-ink/20 mx-2"></div>
            <span className="text-sm font-bold opacity-60">
              {activeModule === 'TODAY' ? '今日学习' : activeModule === 'KB' ? '知识库管理' : activeModule === 'LEARN' ? '智能学习路径' : activeModule === 'EXAM' ? '多维知识考察' : '建立学习契约'}
            </span>
          </div>
          <div className="flex items-center gap-6">
            <button 
              onClick={() => setShowLeaderboard(true)}
              className="flex items-center gap-2 px-4 py-1.5 bg-bright-yellow border-2 border-ink shadow-[4px_4px_0px_0px_rgba(0,0,0,1)] hover:translate-x-0.5 hover:translate-y-0.5 hover:shadow-none transition-all"
            >
              <Trophy size={18} className="text-vibrant-orange" />
              <div className="flex flex-col items-start leading-none">
                <span className="text-[10px] font-black uppercase opacity-60">LV.{level}</span>
                <span className="text-sm font-black">{points} PTS</span>
              </div>
            </button>

            <div className="flex items-center gap-2">
              <div className="w-3 h-3 rounded-full animate-pulse bg-grass-green"></div>
              <span className="text-xs font-bold uppercase">AI 引擎已就绪</span>
            </div>
          </div>
        </header>

        <div className="flex-1 overflow-hidden">
          <AnimatePresence mode="wait">
            {showLeaderboard ? (
              <motion.div key="leaderboard" initial={{ opacity: 0, scale: 0.95 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 0.95 }} className="h-full">
                <Leaderboard onBack={() => setShowLeaderboard(false)} />
              </motion.div>
            ) : (
              <motion.div key={activeModule} initial={{ opacity: 0, x: 20 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -20 }} transition={{ duration: 0.2 }} className="h-full">
                {activeModule === 'ONBOARDING' && <Onboarding onComplete={(profile) => { setUserProfile(profile); setActiveModule('KB'); setShowProfile(false); }} />}
                {activeModule === 'TODAY' && <TodayView onNavigate={(m) => setActiveModule(m)} />}
                {activeModule === 'KB' && (
                  <KBView 
                    kbData={kbData}
                    selectedNode={selectedNode}
                    setSelectedNode={setSelectedNode}
                    isEditing={isEditing}
                    setIsEditing={setIsEditing}
                    userProfile={userProfile}
                    setShowProfile={setShowProfile}
                    setActiveModule={setActiveModule}
                    refreshKey={kbRefreshKey}
                  />
                )}
                {activeModule === 'LEARN' && (
                  <LearningView />
                )}
                {activeModule === 'EXAM' && <AssessmentView />}
                {activeModule === 'MY_LEARNING' && <MyLearningView kbData={kbData} onBack={() => setActiveModule('KB')} onNavigate={(m) => setActiveModule(m)} />}
              </motion.div>
            )}
          </AnimatePresence>
        </div>

        {/* Settings Modal */}
        <AnimatePresence>
          {showSettings && (
            <div className="fixed inset-0 bg-ink/80 backdrop-blur-sm z-[100] flex items-center justify-center p-8">
              <motion.div initial={{ scale: 0.9, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} exit={{ scale: 0.9, opacity: 0 }}>
                <HandCard className="p-10 bg-white max-w-md w-full relative">
                  <button onClick={() => setShowSettings(false)} className="absolute top-4 right-4 p-2 hover:bg-ink/5 rounded-full"><Plus size={24} className="rotate-45" /></button>
                  <h2 className="text-3xl font-black italic mb-8 flex items-center gap-3"><Settings className="text-vibrant-orange" /> 系统设置</h2>
                  <div className="space-y-6">
                    <div className="flex items-center justify-between p-4 hand-border">
                      <span className="font-bold">深色模式</span>
                      <div className="w-12 h-6 bg-ink/10 rounded-full relative cursor-pointer">
                        <div className="absolute left-1 top-1 w-4 h-4 bg-ink rounded-full"></div>
                      </div>
                    </div>
                    <div className="flex items-center justify-between p-4 hand-border">
                      <span className="font-bold">行为反馈强度</span>
                      <span className="text-bright-pink font-black">高</span>
                    </div>
                    <div className="flex items-center justify-between p-4 hand-border">
                      <span className="font-bold">AI 引擎版本</span>
                      <span className="opacity-40">v3.1-Flash</span>
                    </div>
                    <HandButton variant="primary" className="w-full" onClick={() => setShowSettings(false)}>保存并关闭</HandButton>
                  </div>
                </HandCard>
              </motion.div>
            </div>
          )}
        </AnimatePresence>

        {/* Profile Modal */}
        <UserProfileModal 
          show={showProfile} 
          onClose={() => setShowProfile(false)} 
          userProfile={userProfile} 
          onEdit={() => setActiveModule('ONBOARDING')} 
        />

        <GuideOverlay />
      </main>
    </div>
  );
}

export default function App() {
  return (
    <GamificationProvider>
      <FeedbackProvider>
        <GuideProvider>
          <AppContent />
        </GuideProvider>
      </FeedbackProvider>
    </GamificationProvider>
  );
}
