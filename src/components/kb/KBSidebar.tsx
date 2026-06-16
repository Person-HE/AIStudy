import React, { useState } from 'react';
import { Folder, Plus, ChevronRight, ChevronDown, FileText, Trash2, Edit2, Check, Circle, Upload } from 'lucide-react';
import { KBNode, KnowledgeBase } from '../../types';
import { motion, AnimatePresence } from 'motion/react';

interface KBSidebarProps {
  kbs: KnowledgeBase[];
  currentKbId: string;
  setCurrentKbId: (id: string) => void;
  kbNodes: KBNode[];
  selectedNode: KBNode | null;
  onNodeSelect: (node: KBNode) => void;
  onAddKb: () => void;
  onDeleteKb: (id: string) => void;
  onRenameKb: (id: string, newTitle: string) => void;
  onAddDocument: () => void;
  onDeleteNode: (id: string) => void;
  onRenameNode: (id: string, newTitle: string) => void;
  onImportMd?: (file: File) => void;
}

const statusColors = {
  new: 'text-ink/30',
  learning: 'text-bright-yellow',
  mastered: 'text-grass-green'
};

export const KBSidebar: React.FC<KBSidebarProps> = ({
  kbs, currentKbId, setCurrentKbId, kbNodes, selectedNode, onNodeSelect,
  onAddKb, onDeleteKb, onRenameKb, onAddDocument, onDeleteNode, onRenameNode, onImportMd
}) => {
  const [expandedFolders, setExpandedFolders] = useState<string[]>(['1', '1-1', '2']);
  const [renamingKbId, setRenamingKbId] = useState<string | null>(null);
  const [renamingKbTitle, setRenamingKbTitle] = useState('');
  const [renamingNodeId, setRenamingNodeId] = useState<string | null>(null);
  const [renamingNodeTitle, setRenamingNodeTitle] = useState('');

  const toggleFolder = (id: string) => {
    setExpandedFolders(prev => prev.includes(id) ? prev.filter(f => f !== id) : [...prev, id]);
  };

  const handleRenameKbSubmit = () => {
    if (renamingKbId && renamingKbTitle.trim()) {
      onRenameKb(renamingKbId, renamingKbTitle.trim());
    }
    setRenamingKbId(null);
  };

  const handleRenameNodeSubmit = (id: string) => {
    if (renamingNodeId && renamingNodeTitle.trim()) {
      onRenameNode(id, renamingNodeTitle.trim());
    }
    setRenamingNodeId(null);
  };

  const renderTree = (nodes: KBNode[], level = 0) => {
    return nodes.map(node => (
      <div key={node.id} className="select-none group">
        <motion.div 
          whileHover={{ x: 2 }}
          whileTap={{ scale: 0.98 }}
          className={`flex items-center justify-between py-1.5 px-2 cursor-pointer transition-colors ${selectedNode?.id === node.id ? 'bg-bright-yellow/30 border-l-4 border-bright-yellow' : 'hover:bg-ink/5 border-l-4 border-transparent'}`}
          style={{ paddingLeft: `${level * 1.5 + 0.5}rem` }}
          onClick={() => onNodeSelect(node)}
        >
          <div className="flex items-center gap-2 overflow-hidden flex-1">
            <div className="w-4 flex items-center justify-center shrink-0">
              {node.children && node.children.length > 0 && (
                <button onClick={(e) => { e.stopPropagation(); toggleFolder(node.id); }} className="hover:text-vibrant-orange transition-colors">
                  {expandedFolders.includes(node.id) ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                </button>
              )}
            </div>
            <FileText size={14} className="text-ink/40 shrink-0" />
            
            {renamingNodeId === node.id ? (
              <input
                autoFocus
                value={renamingNodeTitle}
                onChange={e => setRenamingNodeTitle(e.target.value)}
                onBlur={() => handleRenameNodeSubmit(node.id)}
                onKeyDown={e => e.key === 'Enter' && handleRenameNodeSubmit(node.id)}
                className="text-sm font-bold text-ink bg-white border-b-2 border-ink outline-none w-full ml-1"
                onClick={e => e.stopPropagation()}
              />
            ) : (
              <span className={`text-sm truncate ${node.children && node.children.length > 0 ? 'font-bold text-ink' : 'text-ink/80'}`}>{node.title}</span>
            )}
          </div>
          <div className="flex items-center gap-1 shrink-0 ml-2">
            <Circle size={8} className={`fill-current ${statusColors[node.status] || statusColors.new}`} />
            <div className="hidden group-hover:flex items-center gap-1">
              <button className="p-1 hover:bg-ink/10 rounded text-ink/50 hover:text-ink transition-colors" onClick={(e) => { e.stopPropagation(); setRenamingNodeId(node.id); setRenamingNodeTitle(node.title); }}>
                <Edit2 size={12} />
              </button>
              <button className="p-1 hover:bg-red-100 rounded text-ink/50 hover:text-red-500 transition-colors" onClick={(e) => { e.stopPropagation(); onDeleteNode(node.id); }}>
                <Trash2 size={12} />
              </button>
            </div>
          </div>
        </motion.div>
        <AnimatePresence>
          {node.children && expandedFolders.includes(node.id) && (
            <motion.div
              initial={{ height: 0, opacity: 0 }}
              animate={{ height: 'auto', opacity: 1 }}
              exit={{ height: 0, opacity: 0 }}
              transition={{ duration: 0.2 }}
              className="overflow-hidden"
            >
              {renderTree(node.children, level + 1)}
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    ));
  };

  const currentKbNodes = kbNodes.filter(n => n.kbId === currentKbId || !n.kbId);

  return (
    <div className="w-64 border-r-2 border-ink flex flex-col bg-white shrink-0">
      {/* KB Selector */}
      <div className="p-3 border-b-2 border-ink flex flex-col gap-2">
        <div className="flex items-center justify-between">
          <span className="text-xs font-bold text-ink/60 uppercase tracking-wider">当前知识库</span>
          <button onClick={onAddKb} className="p-1 hover:bg-ink/10 rounded" title="新建知识库"><Plus size={14} /></button>
        </div>
        {renamingKbId === currentKbId ? (
          <div className="flex items-center gap-1">
            <input
              autoFocus
              value={renamingKbTitle}
              onChange={e => setRenamingKbTitle(e.target.value)}
              onBlur={handleRenameKbSubmit}
              onKeyDown={e => e.key === 'Enter' && handleRenameKbSubmit()}
              className="w-full p-1.5 border-2 border-ink rounded bg-white text-sm font-bold outline-none"
            />
            <button onClick={handleRenameKbSubmit} className="p-1.5 bg-ink text-white rounded"><Check size={14}/></button>
          </div>
        ) : (
          <div className="flex items-center gap-1">
            <select 
              className="flex-1 p-2 border-2 border-ink rounded bg-canvas/50 text-sm font-bold outline-none"
              value={currentKbId}
              onChange={(e) => setCurrentKbId(e.target.value)}
            >
              {kbs.map(kb => (
                <option key={kb.id} value={kb.id}>{kb.title}</option>
              ))}
            </select>
            <button 
              onClick={() => { setRenamingKbId(currentKbId); setRenamingKbTitle(kbs.find(k=>k.id===currentKbId)?.title || ''); }}
              className="p-2 border-2 border-transparent hover:border-ink rounded text-ink/60 hover:text-ink"
              title="重命名知识库"
            >
              <Edit2 size={14} />
            </button>
          </div>
        )}
        {kbs.length > 1 && (
          <button 
            onClick={() => onDeleteKb(currentKbId)}
            className="text-xs text-red-500 hover:underline self-end"
          >
            删除当前知识库
          </button>
        )}
      </div>

      {/* Document Tree */}
      <div className="p-3 border-b-2 border-ink flex items-center justify-between">
        <h3 className="font-black italic flex items-center gap-2 text-sm">
          <Folder size={16} /> 文档目录
        </h3>
        <div className="flex items-center gap-1">
          {onImportMd && (
            <label className="p-1 hover:bg-ink/10 rounded cursor-pointer" title="导入MD文件">
              <Upload size={14} className="text-ink/60" />
              <input
                type="file"
                accept=".md,.markdown,.txt"
                className="hidden"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (file) onImportMd(file);
                  e.target.value = '';
                }}
              />
            </label>
          )}
          <button onClick={onAddDocument} className="p-1 hover:bg-ink/10 rounded" title="新建文档"><Plus size={16} /></button>
        </div>
      </div>
      <div className="flex-1 overflow-y-auto py-2 custom-scrollbar">
        {renderTree(currentKbNodes)}
      </div>
    </div>
  );
};
