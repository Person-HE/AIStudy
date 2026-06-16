import React from 'react';
import { ClipboardCheck, MessageSquare, BrainCircuit } from 'lucide-react';
import { HandCard, HandButton } from '../shared';

export type AssessmentMode = 'quiz' | 'feynman' | 'interview';

interface Props {
  onSelectMode: (mode: AssessmentMode) => void;
}

export const AssessmentModeSelect: React.FC<Props> = ({ onSelectMode }) => {
  return (
    <div className="h-full flex flex-col items-center justify-center p-8 bg-canvas">
      <h2 className="text-3xl font-black italic mb-12 text-ink">选择考察模式</h2>
      <div className="max-w-5xl w-full grid grid-cols-3 gap-8">
        <HandCard className="flex flex-col items-center text-center p-8 hover:scale-105 cursor-pointer transition-transform" onClick={() => onSelectMode('quiz')}>
          <div className="w-20 h-20 bg-bright-yellow rounded-full flex items-center justify-center mb-6 border-2 border-ink shadow-[4px_4px_0px_0px_rgba(0,0,0,1)]"><ClipboardCheck size={40} /></div>
          <h3 className="text-2xl font-bold mb-4">题目闯关</h3>
          <p className="text-sm text-ink/70 mb-6 flex-1">通过单选、多选、填空题快速检验知识点掌握情况。</p>
          <HandButton variant="primary" className="w-full">选择</HandButton>
        </HandCard>
        <HandCard className="flex flex-col items-center text-center p-8 hover:scale-105 cursor-pointer transition-transform border-bright-pink border-4" onClick={() => onSelectMode('feynman')}>
          <div className="w-20 h-20 bg-bright-pink text-white rounded-full flex items-center justify-center mb-6 border-2 border-ink shadow-[4px_4px_0px_0px_rgba(0,0,0,1)]"><MessageSquare size={40} /></div>
          <h3 className="text-2xl font-bold mb-4">费曼学习法</h3>
          <p className="text-sm text-ink/70 mb-6 flex-1">用自己的话向 AI 解释概念，AI 会帮你找出逻辑漏洞。</p>
          <HandButton variant="accent" className="w-full">选择</HandButton>
        </HandCard>
        <HandCard className="flex flex-col items-center text-center p-8 hover:scale-105 cursor-pointer transition-transform" onClick={() => onSelectMode('interview')}>
          <div className="w-20 h-20 bg-deep-blue text-white rounded-full flex items-center justify-center mb-6 border-2 border-ink shadow-[4px_4px_0px_0px_rgba(0,0,0,1)]"><BrainCircuit size={40} /></div>
          <h3 className="text-2xl font-bold mb-4">对话考官</h3>
          <p className="text-sm text-ink/70 mb-6 flex-1">接受 AI 考官的连环追问，模拟真实的面试场景。</p>
          <HandButton variant="primary" className="w-full">选择</HandButton>
        </HandCard>
      </div>
    </div>
  );
};
