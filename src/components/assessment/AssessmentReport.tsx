import React from 'react';
import { CheckCircle2, AlertCircle } from 'lucide-react';
import { HandCard, HandButton } from '../shared';
import { QuizReport, ChatReport } from '../../services/AssessmentService';

interface Props {
  mode: 'quiz' | 'feynman' | 'interview';
  quizReport?: QuizReport | null;
  chatReport?: ChatReport | null;
  onHome: () => void;
}

export const AssessmentReport: React.FC<Props> = ({ mode, quizReport, chatReport, onHome }) => {
  const isQuiz = mode === 'quiz';
  const score = isQuiz ? quizReport?.score : chatReport?.score;
  const summary = isQuiz ? quizReport?.summary : chatReport?.summary;

  return (
    <div className="h-full flex flex-col items-center justify-center p-8 bg-canvas overflow-y-auto custom-scrollbar">
      <HandCard className="max-w-3xl w-full p-8 bg-white flex flex-col items-center">
        <div className="w-32 h-32 rounded-full border-4 border-ink flex items-center justify-center mb-6 bg-bright-yellow shadow-[4px_4px_0px_0px_rgba(0,0,0,1)]">
          <span className="text-5xl font-black">{score}</span>
        </div>
        <h2 className="text-3xl font-black italic mb-2">考察完成！</h2>
        <p className="text-lg text-ink/70 mb-8 text-center">{summary}</p>

        {isQuiz && quizReport && (
          <div className="w-full text-center mb-8">
            <p className="text-xl font-bold">
              答对 <span className="text-grass-green">{quizReport.correctCount}</span> / {quizReport.totalCount} 题
            </p>
          </div>
        )}

        {!isQuiz && chatReport && (
          <div className="w-full space-y-6 text-left">
            <div className="grid grid-cols-2 gap-6">
              <div className="p-4 border-2 border-grass-green bg-grass-green/5 rounded-lg">
                <h4 className="font-bold text-grass-green mb-2 flex items-center gap-2"><CheckCircle2 size={18} /> 掌握得好的地方</h4>
                <ul className="list-disc list-inside space-y-1 text-sm">
                  {chatReport.strengths.map((s, i) => <li key={i}>{s}</li>)}
                </ul>
              </div>
              <div className="p-4 border-2 border-bright-pink bg-bright-pink/5 rounded-lg">
                <h4 className="font-bold text-bright-pink mb-2 flex items-center gap-2"><AlertCircle size={18} /> 需要加强的地方</h4>
                <ul className="list-disc list-inside space-y-1 text-sm">
                  {chatReport.weaknesses.map((w, i) => <li key={i}>{w}</li>)}
                </ul>
              </div>
            </div>
            <div className="p-6 border-2 border-ink bg-canvas/30 rounded-lg">
              <h4 className="font-bold mb-2">详细解析</h4>
              <p className="text-sm leading-relaxed">{chatReport.detailedAnalysis}</p>
            </div>
          </div>
        )}

        <div className="mt-10">
          <HandButton variant="primary" onClick={onHome}>返回模式选择</HandButton>
        </div>
      </HandCard>
    </div>
  );
};
