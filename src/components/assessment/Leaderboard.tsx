import React from 'react';
import { motion } from 'motion/react';
import { Trophy, Medal, Star, ArrowLeft } from 'lucide-react';
import { useGamification } from '../feedback/GamificationProvider';
import { HandCard, HandButton } from '../shared';

interface Props {
  onBack: () => void;
  hideHeader?: boolean;
}

export const Leaderboard: React.FC<Props> = ({ onBack, hideHeader }) => {
  const { leaderboard, points, level } = useGamification();

  return (
    <div className={`h-full flex flex-col bg-canvas ${hideHeader ? 'p-0' : 'p-4 md:p-8'} overflow-hidden`}>
      {!hideHeader && (
        <div className="flex items-center gap-4 mb-8">
          <HandButton variant="default" onClick={onBack} className="p-2">
            <ArrowLeft size={24} />
          </HandButton>
          <h2 className="text-4xl font-black italic italic tracking-tight">学霸排行榜</h2>
        </div>
      )}

      <div className={`grid grid-cols-1 ${hideHeader ? 'lg:grid-cols-1' : 'lg:grid-cols-3'} gap-8 flex-1 overflow-hidden`}>
        {/* My Stats */}
        {!hideHeader && (
          <div className="lg:col-span-1">
            <HandCard className="bg-bright-yellow p-8 flex flex-col items-center text-center h-full">
              <div className="w-24 h-24 bg-white rounded-full border-4 border-ink flex items-center justify-center mb-6 shadow-[4px_4px_0px_0px_rgba(0,0,0,1)]">
                <Trophy size={48} className="text-vibrant-orange" />
              </div>
              <h3 className="text-2xl font-black mb-2">我的等级</h3>
              <div className="text-6xl font-black mb-4">LV.{level}</div>
              <div className="text-xl font-bold text-ink/60 mb-8">总积分: {points}</div>
              
              <div className="w-full space-y-4">
                <div className="p-4 bg-white border-2 border-ink rounded-xl text-left">
                  <div className="text-xs font-black uppercase opacity-50 mb-1">距离下一级</div>
                  <div className="w-full h-3 bg-ink/10 rounded-full overflow-hidden border border-ink">
                    <div 
                      className="h-full bg-grass-green" 
                      style={{ width: `${(points % 100)}%` }}
                    />
                  </div>
                </div>
              </div>
            </HandCard>
          </div>
        )}

        {/* Rankings List */}
        <div className={hideHeader ? 'lg:col-span-1' : 'lg:col-span-2 overflow-hidden flex flex-col'}>
          <HandCard className="bg-white flex-1 flex flex-col overflow-hidden p-0 h-full">
            <div className="p-6 border-b-4 border-ink bg-ink text-white flex justify-between items-center">
              <span className="font-black uppercase tracking-widest">排名 / 用户</span>
              <span className="font-black uppercase tracking-widest">积分</span>
            </div>
            
            <div className="flex-1 overflow-y-auto p-4 space-y-3 custom-scrollbar">
              {leaderboard.map((user, idx) => (
                <motion.div
                  key={user.id}
                  initial={{ opacity: 0, x: -20 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: idx * 0.05 }}
                  className={`flex items-center justify-between p-4 border-2 border-ink rounded-xl transition-transform hover:scale-[1.01] ${
                    user.isCurrentUser ? 'bg-bright-pink/10 border-bright-pink border-4' : 'bg-white'
                  }`}
                >
                  <div className="flex items-center gap-4">
                    <div className={`w-10 h-10 rounded-full border-2 border-ink flex items-center justify-center font-black ${
                      idx === 0 ? 'bg-bright-yellow' : idx === 1 ? 'bg-slate-200' : idx === 2 ? 'bg-vibrant-orange/30' : 'bg-canvas'
                    }`}>
                      {idx < 3 ? <Medal size={20} /> : idx + 1}
                    </div>
                    <div>
                      <div className="font-black text-lg flex items-center gap-2">
                        {user.name}
                        {user.isCurrentUser && <span className="text-[10px] bg-bright-pink text-white px-2 py-0.5 rounded-full uppercase">Me</span>}
                      </div>
                      <div className="text-xs font-bold text-ink/50 uppercase">Level {user.level}</div>
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-2xl font-black">{user.points}</span>
                    <Star size={16} className="text-bright-yellow fill-bright-yellow" />
                  </div>
                </motion.div>
              ))}
            </div>
          </HandCard>
        </div>
      </div>
    </div>
  );
};
