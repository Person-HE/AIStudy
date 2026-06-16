import React from 'react';
import { Sparkles, X } from 'lucide-react';
import { HandCard } from '../shared';
import { LearningPath } from '../../services/LearningPathService';

interface Props {
  path: LearningPath;
  currentDocumentId: string | null;
  onClose: () => void;
  onSelectDocument: (docId: string) => void;
}

export const LearningMapModal: React.FC<Props> = ({ path, currentDocumentId, onClose, onSelectDocument }) => {
  const completedCount = path.documents.filter(d => d.isCompleted).length;
  const totalCount = path.documents.length;

  return (
    <div className="fixed inset-0 z-[200] flex items-center justify-center bg-ink/80 backdrop-blur-sm p-4 md:p-8">
      <HandCard className="w-full max-w-4xl h-full max-h-[800px] bg-white flex flex-col shadow-[20px_20px_0px_0px_rgba(0,0,0,1)]">
        <div className="p-6 border-b-4 border-ink flex items-center justify-between bg-canvas/20 shrink-0">
          <h2 className="text-2xl font-black italic flex items-center gap-3">
            <Sparkles className="text-bright-pink" /> 知识星盘 / 整体进度
          </h2>
          <button 
            onClick={onClose}
            className="w-10 h-10 rounded-full border-4 border-ink flex items-center justify-center hover:bg-bright-pink hover:text-white transition-colors"
          >
            <X size={20} className="font-black" />
          </button>
        </div>
        
        <div className="p-6 border-b-4 border-ink shrink-0 flex items-center justify-between bg-white">
          <div className="font-black text-xl">{path.title}</div>
          <div className="flex items-center gap-2 text-sm font-black">
            <span>总进度:</span>
            <span className="text-grass-green text-xl">{completedCount} / {totalCount}</span>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto custom-scrollbar p-8 bg-canvas/10 relative">
          <div className="absolute left-1/2 top-0 bottom-0 w-1 bg-ink/10 -translate-x-1/2" />
          <div className="py-8 w-full flex flex-col items-center">
            {path.documents.map((doc, index) => {
              const isMastered = doc.isCompleted;
              const isCurrent = currentDocumentId === doc.id;
              const isLeft = index % 2 === 0;
              return (
                <div 
                  key={doc.id} 
                  className={`relative flex items-center justify-center mb-12 w-full ${isCurrent ? 'scale-110 z-10' : 'opacity-80 hover:opacity-100'}`} 
                  onClick={() => {
                    onSelectDocument(doc.id);
                    onClose();
                  }}
                >
                  {/* Star Node */}
                  <div className={`w-14 h-14 rounded-full border-4 z-10 flex items-center justify-center transition-all cursor-pointer shadow-[6px_6px_0px_0px_rgba(0,0,0,1)]
                    ${isMastered ? 'bg-bright-yellow border-vibrant-orange' : isCurrent ? 'bg-bright-pink border-ink animate-pulse' : 'bg-white border-ink/40'}`}>
                    {isMastered ? <Sparkles size={24} className="text-vibrant-orange" /> : <span className="text-lg font-black">{index + 1}</span>}
                  </div>
                  {/* Label */}
                  <div className={`absolute ${isLeft ? 'right-[calc(50%+2.5rem)] text-right' : 'left-[calc(50%+2.5rem)] text-left'} w-48`}>
                    <div className={`text-base font-bold truncate ${isCurrent ? 'text-bright-pink' : isMastered ? 'text-vibrant-orange' : 'text-ink/60'}`}>
                      {doc.title}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </HandCard>
    </div>
  );
};
