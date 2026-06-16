import React, { useState, useEffect } from 'react';
import { ChevronRight, Play, Loader2 } from 'lucide-react';
import { HandCard, HandButton } from '../shared';
import { KBService } from '../../services/KBService';
import { KBNode, KnowledgeBase } from '../../types';
import { DifficultyLevel } from '../../services/AssessmentService';

interface Props {
  onStart: (docIds: string[], difficulty: DifficultyLevel) => void;
  onBack: () => void;
}

export const AssessmentDocSelect: React.FC<Props> = ({ onStart, onBack }) => {
  const [kbs, setKbs] = useState<KnowledgeBase[]>([]);
  const [currentKbId, setCurrentKbId] = useState<string>('');
  const [kbNodes, setKbNodes] = useState<KBNode[]>([]);
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([]);
  const [isLoadingDocs, setIsLoadingDocs] = useState(false);
  const [difficulty, setDifficulty] = useState<DifficultyLevel>('medium');

  useEffect(() => {
    KBService.getKnowledgeBases().then(res => {
      setKbs(res);
      if (res.length > 0) setCurrentKbId(res[0].id);
    });
  }, []);

  useEffect(() => {
    if (!currentKbId) return;
    setIsLoadingDocs(true);
    KBService.getKBNodesTree(currentKbId).then(res => {
      setKbNodes(res);
      setIsLoadingDocs(false);
    });
  }, [currentKbId]);

  const toggleDocSelection = (id: string) => {
    setSelectedDocIds(prev => 
      prev.includes(id) ? prev.filter(docId => docId !== id) : [...prev, id]
    );
  };

  const renderDocTree = (nodes: KBNode[], depth = 0) => {
    return nodes.map(node => (
      <div key={node.id} className="mb-1">
        <div 
          className={`flex items-center gap-2 p-2 rounded cursor-pointer hover:bg-ink/5 ${selectedDocIds.includes(node.id) ? 'bg-bright-yellow/20 font-bold' : ''}`}
          style={{ paddingLeft: `${depth * 1.5 + 0.5}rem` }}
          onClick={() => toggleDocSelection(node.id)}
        >
          <input 
            type="checkbox" 
            checked={selectedDocIds.includes(node.id)} 
            onChange={() => {}} 
            className="w-4 h-4 accent-bright-pink"
          />
          <span>{node.title}</span>
        </div>
        {node.children && renderDocTree(node.children, depth + 1)}
      </div>
    ));
  };

  return (
    <div className="h-full flex flex-col p-8 bg-canvas overflow-y-auto custom-scrollbar">
      <div className="flex items-center justify-between mb-8">
        <HandButton onClick={onBack} className="flex items-center gap-2"><ChevronRight size={18} className="rotate-180" /> 返回</HandButton>
        <h2 className="text-2xl font-black italic text-ink">选择考察内容与难度</h2>
        <HandButton variant="accent" onClick={() => onStart(selectedDocIds, difficulty)} disabled={selectedDocIds.length === 0}>
          开始考察 <Play size={16} className="inline ml-1" />
        </HandButton>
      </div>
      
      <div className="flex-1 max-w-4xl mx-auto w-full grid grid-cols-3 gap-8">
        <HandCard className="col-span-2 flex flex-col overflow-hidden bg-white">
          <div className="p-4 border-b-2 border-ink bg-canvas/30 flex items-center gap-4">
            <span className="font-bold">知识库:</span>
            <select 
              value={currentKbId} 
              onChange={e => setCurrentKbId(e.target.value)}
              className="border-2 border-ink px-2 py-1 rounded outline-none focus:border-bright-pink"
            >
              {kbs.map(kb => <option key={kb.id} value={kb.id}>{kb.title}</option>)}
            </select>
            <span className="ml-auto text-sm font-bold text-bright-pink">已选 {selectedDocIds.length} 个文档</span>
          </div>
          <div className="flex-1 overflow-y-auto p-4 custom-scrollbar">
            {isLoadingDocs ? (
              <div className="flex items-center justify-center h-full"><Loader2 className="animate-spin" /></div>
            ) : (
              renderDocTree(kbNodes)
            )}
          </div>
        </HandCard>

        <HandCard className="col-span-1 flex flex-col bg-white p-6 h-fit">
          <h3 className="text-xl font-bold mb-6 border-b-2 border-ink pb-2">考察难度</h3>
          <div className="space-y-4">
            {(['easy', 'medium', 'hard'] as DifficultyLevel[]).map(level => (
              <label key={level} className={`flex items-center gap-3 p-4 border-2 rounded-lg cursor-pointer transition-colors ${difficulty === level ? 'border-ink bg-bright-yellow/20' : 'border-ink/20 hover:border-ink/50'}`}>
                <input 
                  type="radio" 
                  name="difficulty" 
                  value={level} 
                  checked={difficulty === level}
                  onChange={() => setDifficulty(level)}
                  className="w-4 h-4 accent-bright-pink"
                />
                <span className="font-bold text-lg">
                  {level === 'easy' ? '简单 (Easy)' : level === 'medium' ? '中等 (Medium)' : '困难 (Hard)'}
                </span>
              </label>
            ))}
          </div>
        </HandCard>
      </div>
    </div>
  );
};
