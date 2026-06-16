import React, { useState } from 'react';
import { motion } from 'motion/react';
import { UserProfile } from '../../types';
import { HandCard, HandButton, HandInput } from '../shared';
import { Brain, Clock, Target, AlertTriangle, Sparkles, User, Calendar } from 'lucide-react';
import { UserService } from '../../services/UserService';

interface OnboardingProps {
  onComplete: (profile: UserProfile) => void;
}

export const Onboarding: React.FC<OnboardingProps> = ({ onComplete }) => {
  const [step, setStep] = useState(1);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [profile, setProfile] = useState<UserProfile>({
    name: '',
    learningStatus: {
      role: '',
      currentLevel: '入门',
      primaryGoal: ''
    },
    painPoints: [],
    schedule: {
      availableDays: [],
      dailyHours: 1,
      preferredTime: '晚上'
    },
    preferences: {
      learningStyle: '视觉型',
      difficultyPreference: '循序渐进'
    }
  });

  const painPointOptions = [
    "注意力不集中", "缺乏自制力", "没有明确规划", 
    "遇到难题容易放弃", "学习效率低下", "记不住知识点",
    "时间碎片化", "理论难以结合实战", "缺乏系统性指导"
  ];

  const handleNext = async () => {
    if (step < 5) {
      setStep(step + 1);
    } else {
      setIsSubmitting(true);
      try {
        const res = await UserService.updateUserProfile(profile);
        onComplete(res.profile);
      } catch (e) {
        console.error(e);
      } finally {
        setIsSubmitting(false);
      }
    }
  };

  return (
    <div className="h-full flex items-center justify-center p-8 watercolor-bg overflow-y-auto custom-scrollbar">
      <motion.div 
        initial={{ opacity: 0, scale: 0.9 }}
        animate={{ opacity: 1, scale: 1 }}
        className="max-w-2xl w-full my-auto"
      >
        <HandCard className="p-10 bg-white/90 shadow-2xl border-4 border-ink">
          {step === 1 && (
            <div className="space-y-6">
              <div className="flex items-center gap-4 mb-8">
                <div className="p-3 bg-bright-yellow rounded-full hand-border">
                  <Brain size={32} />
                </div>
                <h2 className="text-3xl font-black italic">建立你的学习契约</h2>
              </div>
              <p className="text-lg opacity-70">在开启 AI 伴学之前，我需要多维度了解真实的你。这将决定我如何为你规划路径并“监督”你的进步。</p>
              <div className="space-y-4">
                <label className="block font-bold">你希望我怎么称呼你？</label>
                <HandInput 
                  value={profile.name}
                  onChange={(e) => setProfile({...profile, name: e.target.value})}
                  placeholder="输入你的代号..."
                />
              </div>
            </div>
          )}

          {step === 2 && (
            <div className="space-y-6">
              <h2 className="text-2xl font-black italic flex items-center gap-3">
                <User className="text-deep-blue" /> 学习状态与目标
              </h2>
              <div className="space-y-4">
                <label className="block font-bold">你的日常身份是？</label>
                <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
                  {['在校学生', '职场人士', '自由职业', '备考党'].map(r => (
                    <button 
                      key={r}
                      onClick={() => setProfile({...profile, learningStatus: {...profile.learningStatus, role: r}})}
                      className={`p-2 hand-border font-bold text-sm transition-all ${profile.learningStatus.role === r ? 'bg-deep-blue text-white scale-105' : 'bg-white hover:bg-ink/5'}`}
                    >
                      {r}
                    </button>
                  ))}
                </div>
              </div>
              <div className="space-y-4">
                <label className="block font-bold">你对当前领域的掌握水平？</label>
                <div className="grid grid-cols-4 gap-3">
                  {['零基础', '入门', '进阶', '精通'].map(l => (
                    <button 
                      key={l}
                      onClick={() => setProfile({...profile, learningStatus: {...profile.learningStatus, currentLevel: l}})}
                      className={`p-2 hand-border font-bold text-sm transition-all ${profile.learningStatus.currentLevel === l ? 'bg-grass-green text-white scale-105' : 'bg-white hover:bg-ink/5'}`}
                    >
                      {l}
                    </button>
                  ))}
                </div>
              </div>
              <div className="space-y-4">
                <label className="block font-bold">你的主要学习目标是？</label>
                <HandInput 
                  value={profile.learningStatus.primaryGoal}
                  onChange={(e) => setProfile({...profile, learningStatus: {...profile.learningStatus, primaryGoal: e.target.value}})}
                  placeholder="例如：升职加薪、兴趣爱好、考试考证..."
                />
              </div>
            </div>
          )}

          {step === 3 && (
            <div className="space-y-6">
              <h2 className="text-2xl font-black italic flex items-center gap-3">
                <Clock className="text-vibrant-orange" /> 时间安排
              </h2>
              <div className="space-y-4">
                <label className="block font-bold">你每天愿意投入多少小时进行学习？</label>
                <input 
                  type="range" 
                  min="0.5" 
                  max="8" 
                  step="0.5"
                  value={profile.schedule.dailyHours}
                  onChange={(e) => setProfile({...profile, schedule: {...profile.schedule, dailyHours: parseFloat(e.target.value)}})}
                  className="w-full h-4 bg-ink/10 rounded-full accent-vibrant-orange"
                />
                <div className="flex justify-between text-xs font-bold opacity-50">
                  <span>0.5 小时</span>
                  <span className="text-vibrant-orange text-lg">{profile.schedule.dailyHours} 小时</span>
                  <span>8 小时</span>
                </div>
              </div>
              <div className="space-y-4">
                <label className="block font-bold">偏好的学习时段？</label>
                <div className="grid grid-cols-3 gap-3">
                  {['早晨', '下午', '晚上', '深夜', '碎片时间'].map(t => (
                    <button 
                      key={t}
                      onClick={() => setProfile({...profile, schedule: {...profile.schedule, preferredTime: t}})}
                      className={`p-2 hand-border font-bold text-sm transition-all ${profile.schedule.preferredTime === t ? 'bg-vibrant-orange text-white scale-105' : 'bg-white hover:bg-ink/5'}`}
                    >
                      {t}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          )}

          {step === 4 && (
            <div className="space-y-6">
              <h2 className="text-2xl font-black italic flex items-center gap-3">
                <AlertTriangle className="text-bright-pink" /> 痛点剖析
              </h2>
              <p className="text-sm opacity-60 italic">勾选那些阻碍你进步的顽疾，我将针对性地进行“强力干预”。</p>
              <div className="grid grid-cols-2 gap-3">
                {painPointOptions.map(p => (
                  <label key={p} className="flex items-center gap-3 p-3 hand-border cursor-pointer hover:bg-bright-pink/5 transition-colors">
                    <input 
                      type="checkbox" 
                      checked={profile.painPoints.includes(p)}
                      onChange={(e) => {
                        const next = e.target.checked 
                          ? [...profile.painPoints, p]
                          : profile.painPoints.filter(x => x !== p);
                        setProfile({...profile, painPoints: next});
                      }}
                      className="w-5 h-5 accent-bright-pink"
                    />
                    <span className="font-bold text-sm">{p}</span>
                  </label>
                ))}
              </div>
            </div>
          )}

          {step === 5 && (
            <div className="space-y-6">
              <h2 className="text-2xl font-black italic flex items-center gap-3">
                <Target className="text-grass-green" /> 学习偏好
              </h2>
              <div className="space-y-4">
                <label className="block font-bold">你的学习风格倾向于？</label>
                <div className="grid grid-cols-2 gap-3">
                  {['视觉型 (图表/动画)', '听觉型 (讲解/讨论)', '实践型 (边做边学)', '阅读型 (文字/文档)'].map(s => (
                    <button 
                      key={s}
                      onClick={() => setProfile({...profile, preferences: {...profile.preferences, learningStyle: s}})}
                      className={`p-3 hand-border font-bold text-sm transition-all ${profile.preferences.learningStyle === s ? 'bg-grass-green text-white scale-105' : 'bg-white hover:bg-ink/5'}`}
                    >
                      {s}
                    </button>
                  ))}
                </div>
              </div>
              <div className="space-y-4">
                <label className="block font-bold">难度偏好？</label>
                <div className="grid grid-cols-2 gap-3">
                  {['循序渐进 (稳扎稳打)', '挑战自我 (快速跳跃)'].map(d => (
                    <button 
                      key={d}
                      onClick={() => setProfile({...profile, preferences: {...profile.preferences, difficultyPreference: d}})}
                      className={`p-3 hand-border font-bold text-sm transition-all ${profile.preferences.difficultyPreference === d ? 'bg-ink text-white scale-105' : 'bg-white hover:bg-ink/5'}`}
                    >
                      {d}
                    </button>
                  ))}
                </div>
              </div>
              <div className="p-4 bg-grass-green/10 border-2 border-dashed border-grass-green rounded-lg mt-6">
                <p className="text-xs text-grass-green font-bold flex items-center gap-2">
                  <Sparkles size={14} /> AI 承诺：我将根据你的多维度画像，为你量身定制学习路径并全程监督。
                </p>
              </div>
            </div>
          )}

          <div className="mt-10 flex justify-between items-center">
            <div className="flex gap-2">
              {[1, 2, 3, 4, 5].map(i => (
                <div key={i} className={`w-3 h-3 rounded-full hand-border ${step >= i ? 'bg-ink' : 'bg-ink/10'}`}></div>
              ))}
            </div>
            <div className="flex gap-4">
              {step > 1 && (
                <HandButton 
                  variant="default" 
                  className="px-6 py-3 text-lg"
                  onClick={() => setStep(step - 1)}
                  disabled={isSubmitting}
                >
                  上一步
                </HandButton>
              )}
              <HandButton 
                variant="primary" 
                className="px-10 py-3 text-lg"
                onClick={handleNext}
                disabled={(step === 1 && !profile.name) || isSubmitting}
              >
                {isSubmitting ? '保存中...' : step === 5 ? '开启伴学模式' : '下一步'}
              </HandButton>
            </div>
          </div>
        </HandCard>
      </motion.div>
    </div>
  );
};
