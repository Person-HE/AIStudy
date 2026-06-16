import React from 'react';
import { motion, AnimatePresence } from 'motion/react';
import { Plus } from 'lucide-react';
import { UserProfile } from '../../types';
import { HandCard, HandButton } from '../shared';

interface Props {
  show: boolean;
  onClose: () => void;
  userProfile: UserProfile | null;
  onEdit: () => void;
}

export const UserProfileModal: React.FC<Props> = ({ show, onClose, userProfile, onEdit }) => {
  return (
    <AnimatePresence>
      {show && (
        <div className="fixed inset-0 bg-ink/80 backdrop-blur-sm z-[100] flex items-center justify-center p-8">
          <motion.div initial={{ scale: 0.9, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} exit={{ scale: 0.9, opacity: 0 }} className="max-w-3xl w-full">
            <HandCard className="p-10 bg-white relative">
              <button onClick={onClose} className="absolute top-4 right-4 p-2 hover:bg-ink/5 rounded-full"><Plus size={24} className="rotate-45" /></button>
              <div className="flex items-center gap-6 mb-8">
                <div className="w-24 h-24 rounded-full border-4 border-ink overflow-hidden bg-bright-yellow shrink-0">
                  <img src={`https://api.dicebear.com/7.x/avataaars/svg?seed=${userProfile?.name || 'Felix'}`} alt="Avatar" />
                </div>
                <div>
                  <h2 className="text-4xl font-black italic">{userProfile?.name || '未设置姓名'}</h2>
                  <p className="opacity-60 font-bold">{userProfile?.learningStatus?.role || '未设置身份'} · {userProfile?.learningStatus?.currentLevel || '未知水平'}</p>
                </div>
              </div>
              
              {userProfile ? (
                <div className="grid grid-cols-2 gap-6">
                  <div className="space-y-2">
                    <label className="text-[10px] font-black uppercase opacity-40">每日学习时间</label>
                    <div className="p-3 hand-border font-bold">{userProfile.schedule?.dailyHours || 0} 小时 ({userProfile.schedule?.preferredTime || '未设置'})</div>
                  </div>
                  <div className="space-y-2">
                    <label className="text-[10px] font-black uppercase opacity-40">学习风格与偏好</label>
                    <div className="p-3 hand-border font-bold">{userProfile.preferences?.learningStyle || '未设置'} · {userProfile.preferences?.difficultyPreference || '未设置'}</div>
                  </div>
                  <div className="col-span-2 space-y-2">
                    <label className="text-[10px] font-black uppercase opacity-40">主要学习目标</label>
                    <div className="p-3 hand-border font-bold">{userProfile.learningStatus?.primaryGoal || '未设置'}</div>
                  </div>
                  <div className="col-span-2 space-y-2">
                    <label className="text-[10px] font-black uppercase opacity-40">核心痛点</label>
                    <div className="flex gap-2 flex-wrap">
                      {userProfile.painPoints?.map(p => (
                        <span key={p} className="px-3 py-1 bg-bright-pink/10 text-bright-pink text-xs font-bold hand-border">{p}</span>
                      ))}
                    </div>
                  </div>
                  <HandButton variant="accent" className="col-span-2 mt-4" onClick={() => { onClose(); onEdit(); }}>重新编辑资料</HandButton>
                </div>
              ) : (
                <div className="text-center py-10">
                  <p className="mb-6 font-bold opacity-60">你还没有完善个人资料，这将影响 AI 伴学的精准度。</p>
                  <HandButton variant="primary" onClick={() => { onClose(); onEdit(); }}>立即完善资料</HandButton>
                </div>
              )}
            </HandCard>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
};
