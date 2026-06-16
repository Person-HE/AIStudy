import React from 'react';
import { Target, CheckCircle, Map } from 'lucide-react';
import { MicroGoal } from '../../services/LearningPathService';
import { HandButton } from '../shared';

interface Props {
  documentTitle: string;
  goals: MicroGoal[];
  currentGoalId: string | null;
  onSelectGoal: (goalId: string) => void;
  onOpenMap: () => void;
}

export const LearningSidebar: React.FC<Props> = ({ documentTitle, goals, currentGoalId, onSelectGoal, onOpenMap }) => {
  const completedCount = goals.filter(g => g.isCompleted).length;
  const progress = goals.length > 0 ? (completedCount / goals.length) * 100 : 0;

  return (
    <div className="w-1/4 max-w-[320px] min-w-[240px] border-r-4 border-ink flex flex-col bg-white shrink-0">
      <div className="p-4 border-b-4 border-ink bg-bright-yellow/20 flex flex-col gap-4">
        <h2 className="font-black text-lg flex items-center gap-2">
          <Target size={20} className="text-bright-pink shrink-0" />
          <span className="truncate">{documentTitle}</span>
        </h2>
        <HandButton variant="accent" className="w-full py-2 text-sm" onClick={onOpenMap}>
          <Map size={16} className="inline mr-1" /> 知识星盘 / 进度
        </HandButton>
      </div>

      <div className="p-4 border-b-4 border-ink bg-canvas/30">
        <div className="flex justify-between text-xs font-black mb-2">
          <span>当前文档学习进度</span>
          <span className="text-bright-pink">{Math.round(progress)}%</span>
        </div>
        <div className="h-3 bg-ink/10 rounded-full border-2 border-ink overflow-hidden">
          <div 
            className="h-full bg-bright-pink transition-all duration-500"
            style={{ width: `${progress}%` }}
          />
        </div>
      </div>

      <div className="flex-1 overflow-y-auto custom-scrollbar p-4 space-y-3">
        {goals.map((goal, idx) => {
          const isCurrent = goal.id === currentGoalId;
          return (
            <div 
              key={goal.id}
              onClick={() => onSelectGoal(goal.id)}
              className={`p-3 border-2 rounded-xl cursor-pointer transition-all flex items-start gap-3
                ${isCurrent 
                  ? 'border-ink bg-white shadow-[4px_4px_0px_0px_rgba(0,0,0,1)] scale-105 z-10' 
                  : 'border-transparent hover:border-ink/20 hover:bg-canvas/50 opacity-70'
                }`}
            >
              <div className={`w-6 h-6 rounded-full border-2 border-ink flex items-center justify-center shrink-0 mt-0.5
                ${goal.isCompleted ? 'bg-grass-green text-white' : isCurrent ? 'bg-bright-pink text-white' : 'bg-canvas'}`}>
                {goal.isCompleted ? <CheckCircle size={14} /> : <span className="text-[10px] font-black">{idx + 1}</span>}
              </div>
              <div className="flex-1 min-w-0">
                <div className={`font-bold text-sm truncate ${isCurrent ? 'text-bright-pink' : ''}`}>
                  {goal.title}
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
