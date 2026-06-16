import React, { createContext, useContext, useState, useEffect, useCallback } from 'react';
import { GamificationService, UserRank } from '../../services/GamificationService';
import { motion, AnimatePresence } from 'motion/react';
import { Trophy, Star, AlertTriangle } from 'lucide-react';

interface GamificationContextType {
  points: number;
  level: number;
  addPoints: (amount: number, reason: string) => void;
  leaderboard: UserRank[];
  refreshState: () => Promise<void>;
}

const GamificationContext = createContext<GamificationContextType>({
  points: 0,
  level: 1,
  addPoints: () => {},
  leaderboard: [],
  refreshState: async () => {},
});

export const useGamification = () => useContext(GamificationContext);

export const GamificationProvider: React.FC<{ children: React.ReactNode, userName?: string }> = ({ children, userName }) => {
  const [points, setPoints] = useState(0);
  const [level, setLevel] = useState(1);
  const [leaderboard, setLeaderboard] = useState<UserRank[]>([]);
  const [rewards, setRewards] = useState<{ id: string, amount: number, reason: string }[]>([]);

  const refreshState = useCallback(async () => {
    const [state, lb] = await Promise.all([
      GamificationService.fetchGamificationState(),
      GamificationService.getLeaderboard(),
    ]);
    setPoints(state.points);
    setLevel(state.level);
    setLeaderboard(lb);
  }, []);

  useEffect(() => {
    refreshState();
  }, [refreshState]);

  const addPoints = useCallback((amount: number, reason: string) => {
    if (amount === 0) return;

    // Optimistic update
    setPoints(prev => Math.max(0, prev + amount));
    setLevel(prev => GamificationService.calculateLevel(Math.max(0, points + amount)));

    // Fire-and-forget backend call
    GamificationService.logAction(reason, { amount }).then(result => {
      if (result) {
        setPoints(result.points);
        setLevel(result.level);
      }
    });

    // Show notification animation
    const id = Math.random().toString(36).substring(7);
    setRewards(prev => [...prev, { id, amount, reason }]);

    setTimeout(() => {
      setRewards(prev => prev.filter(r => r.id !== id));
    }, 3000);
  }, [points]);

  return (
    <GamificationContext.Provider value={{ points, level, addPoints, leaderboard, refreshState }}>
      {children}

      <div className="fixed bottom-24 right-8 z-[10001] pointer-events-none flex flex-col items-end gap-2">
        <AnimatePresence>
          {rewards.map(reward => (
            <motion.div
              key={reward.id}
              initial={{ opacity: 0, x: 50, scale: 0.5 }}
              animate={{ opacity: 1, x: 0, scale: 1, rotate: reward.amount < 0 ? [0, -5, 5, -5, 5, 0] : 0 }}
              transition={{ rotate: { duration: 0.4, repeat: reward.amount < 0 ? 1 : 0 } }}
              exit={{ opacity: 0, scale: 0.5, y: -50 }}
              className={`${reward.amount > 0 ? 'bg-bright-yellow' : 'bg-bright-pink text-white'} border-4 border-ink p-3 shadow-[4px_4px_0px_0px_rgba(0,0,0,1)] flex items-center gap-3`}
            >
              <div className="bg-white border-2 border-ink p-1 rounded-full">
                {reward.amount > 0 ? <Star size={20} className="text-vibrant-orange fill-vibrant-orange" /> : <AlertTriangle size={20} className="text-bright-pink" />}
              </div>
              <div>
                <div className={`text-xs font-black uppercase ${reward.amount > 0 ? 'opacity-60' : 'opacity-90'}`}>{reward.reason}</div>
                <div className="text-xl font-black">{reward.amount > 0 ? '+' : ''}{reward.amount} PTS</div>
              </div>
            </motion.div>
          ))}
        </AnimatePresence>
      </div>
    </GamificationContext.Provider>
  );
};
