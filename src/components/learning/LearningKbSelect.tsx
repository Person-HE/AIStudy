import React, { useState, useEffect } from 'react';
import { Loader2, Play, FileText, Folder } from 'lucide-react';
import { HandCard, HandButton } from '../shared';
import { KBService } from '../../services/KBService';
import { KnowledgeBase, KBNode } from '../../types';

interface Props {
  onStart: (kbId: string, kbTitle: string) => void;
}

export const LearningKbSelect: React.FC<Props> = ({ onStart }) => {
  const [kbs, setKbs] = useState<KnowledgeBase[]>([]);
  const [currentKbId, setCurrentKbId] = useState<string>('');
  const [kbNodes, setKbNodes] = useState<KBNode[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isLoadingNodes, setIsLoadingNodes] = useState(false);

  useEffect(() => {
    KBService.getKnowledgeBases().then(res => {
      setKbs(res);
      if (res.length > 0) setCurrentKbId(res[0].id);
      setIsLoading(false);
    });
  }, []);

  useEffect(() => {
    if (currentKbId) {
      setIsLoadingNodes(true);
      KBService.getKBNodesTree(currentKbId).then(nodes => {
        setKbNodes(nodes);
        setIsLoadingNodes(false);
      });
    } else {
      setKbNodes([]);
    }
  }, [currentKbId]);

  const countFiles = (nodes: KBNode[]): number => {
    let count = nodes.length;
    nodes.forEach(n => {
      if (n.children) count += countFiles(n.children);
    });
    return count;
  };

  const renderNodes = (nodes: KBNode[], depth = 0) => {
    return nodes.map(node => (
      <React.Fragment key={node.id}>
        <div style={{ paddingLeft: `${depth * 1.5}rem` }} className="flex items-center gap-2 py-1">
          {node.children && node.children.length > 0 ? <Folder size={16} className="text-bright-yellow shrink-0" /> : <FileText size={16} className="text-deep-blue shrink-0" />}
          <span className="text-sm font-bold truncate">{node.title}</span>
        </div>
        {node.children && renderNodes(node.children, depth + 1)}
      </React.Fragment>
    ));
  };

  if (isLoading) {
    return <div className="h-full flex items-center justify-center"><Loader2 className="animate-spin text-bright-pink" size={40} /></div>;
  }

  return (
    <div className="h-full flex flex-col items-center justify-center p-8 bg-canvas overflow-y-auto custom-scrollbar">
      <h2 className="text-3xl font-black italic mb-8 text-ink mt-auto">智能学习路径</h2>
      <HandCard className="max-w-3xl w-full p-8 bg-white flex flex-col items-center text-center mb-auto">
        <div className="w-20 h-20 bg-bright-yellow rounded-full flex items-center justify-center mb-6 border-2 border-ink shadow-[4px_4px_0px_0px_rgba(0,0,0,1)]">
          <span className="text-3xl">🎯</span>
        </div>
        <h3 className="text-2xl font-bold mb-4">选择知识库开始规划</h3>
        <p className="text-sm text-ink/70 mb-8">AI 将根据您的资料和知识库内容，为您量身定制学习路线，将复杂文档拆解为易于掌握的小目标。</p>
        
        <div className="w-full max-w-xl mb-8 text-left flex flex-col gap-4">
          <div>
            <label className="block font-bold mb-2">选择知识库:</label>
            <select 
              value={currentKbId} 
              onChange={e => setCurrentKbId(e.target.value)}
              className="w-full border-2 border-ink p-3 rounded-lg outline-none focus:border-bright-pink bg-canvas/30 font-bold"
            >
              {kbs.map(kb => <option key={kb.id} value={kb.id}>{kb.title}</option>)}
            </select>
          </div>

          {currentKbId && (
            <div className="border-2 border-ink rounded-lg p-4 bg-canvas/10">
              <h4 className="font-bold mb-3 flex items-center justify-between">
                <span>包含的文档内容</span>
                {!isLoadingNodes && <span className="text-sm text-ink/60">共 {countFiles(kbNodes)} 个文件</span>}
              </h4>
              <div className="max-h-48 overflow-y-auto custom-scrollbar space-y-1 pr-2 bg-white border-2 border-ink/20 rounded p-2">
                {isLoadingNodes ? (
                  <div className="flex justify-center py-4"><Loader2 className="animate-spin text-ink/50" size={24} /></div>
                ) : kbNodes.length === 0 ? (
                  <div className="text-center py-4 text-ink/50 text-sm">该知识库为空</div>
                ) : (
                  renderNodes(kbNodes)
                )}
              </div>
            </div>
          )}
        </div>

        <HandButton variant="accent" className="w-full max-w-xl text-lg py-4" onClick={() => {
          const kbTitle = kbs.find(kb => kb.id === currentKbId)?.title || '未知知识库';
          onStart(currentKbId, kbTitle);
        }} disabled={!currentKbId || isLoadingNodes || kbNodes.length === 0}>
          生成专属学习路径 <Play size={20} className="inline ml-2" />
        </HandButton>
      </HandCard>
    </div>
  );
};