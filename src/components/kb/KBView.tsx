import React, { useState, useMemo, useEffect } from 'react';
import { Network, Sparkles, BookOpen, Save, Edit3, Edit2, Loader2 } from 'lucide-react';
import { KBNode, UserProfile, Module, KnowledgeBase } from '../../types';
import { HandButton } from '../shared';
import { useFeedback } from '../feedback/FeedbackProvider';
import { AIAgentService } from '../../services/AIAgentService';
import { KBService } from '../../services/KBService';
import { KBEditor } from './KBEditor';
import { KBGraph } from './KBGraph';
import { KBSidebar } from './KBSidebar';
import { motion, AnimatePresence } from 'motion/react';
import { useGuide } from '../../contexts/GuideContext';

interface KBViewProps {
  kbData: KBNode[];
  selectedNode: KBNode | null;
  setSelectedNode: (node: KBNode | null) => void;
  isEditing: boolean;
  setIsEditing: (editing: boolean) => void;
  userProfile: UserProfile | null;
  setShowProfile: (show: boolean) => void;
  setActiveModule: (module: Module) => void;
  refreshKey?: number;
}

export const KBView: React.FC<KBViewProps> = ({
  selectedNode,
  setSelectedNode,
  isEditing,
  setIsEditing,
  refreshKey,
}) => {
  const [kbs, setKbs] = useState<KnowledgeBase[]>([]);
  const [currentKbId, setCurrentKbId] = useState<string>('');
  const [kbNodes, setKbNodes] = useState<KBNode[]>([]);
  
  const [viewMode, setViewMode] = useState<'editor' | 'graph'>('editor');
  
  // Loading states
  const [isInitialLoading, setIsInitialLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [isGenerating, setIsGenerating] = useState(false);
  const [isImporting, setIsImporting] = useState(false);
  const [aiTopic, setAiTopic] = useState('');

  // Editor state
  const [editContent, setEditContent] = useState('');
  const [editTitle, setEditTitle] = useState('');
  const [editTags, setEditTags] = useState<string[]>([]);
  const [editImportance, setEditImportance] = useState(3);
  const [editDifficulty, setEditDifficulty] = useState(3);
  const [editStatus, setEditStatus] = useState<'new' | 'learning' | 'mastered'>('new');

  const { trackBehavior, trackMilestone } = useFeedback();
  const { consumePendingData } = useGuide();

  // Check if AI already created/supplemented KB nodes
  useEffect(() => {
    const aiData = consumePendingData();
    if (aiData?.result) {
      const result = aiData.result as any;
      const endpoint = aiData.apiCall.endpoint;

      if (endpoint.includes('/ai/generate') && Array.isArray(result)) {
        // AI generated KB nodes — refresh tree
        refreshKBNodes();
      } else if (endpoint.includes('/nodes') && aiData.apiCall.method === 'POST' && result.id) {
        // AI created a node — refresh and select it
        refreshKBNodes();
        handleNodeSelect(result);
      } else if (endpoint.includes('/nodes/') && aiData.apiCall.method === 'PUT' && result.id) {
        // AI updated a node — refresh
        refreshKBNodes();
      }
    }
  }, []);

  // Initialization: Fetch KBs
  useEffect(() => {
    const initData = async () => {
      setIsInitialLoading(true);
      try {
        // TODO: [BACKEND API] GET /api/kb
        const fetchedKbs = await KBService.getKnowledgeBases();
        setKbs(fetchedKbs);
        if (fetchedKbs.length > 0) {
          setCurrentKbId(fetchedKbs[0].id);
        }
      } catch (error) {
        console.error("Failed to fetch KBs:", error);
      } finally {
        setIsInitialLoading(false);
      }
    };
    initData();
  }, []);

  const [graphData, setGraphData] = useState<{ nodes: any[], links: any[] }>({ nodes: [], links: [] });

  const refreshKBNodes = async () => {
    if (!currentKbId) return;
    try {
      const nodes = await KBService.getKBNodesTree(currentKbId);
      setKbNodes(nodes);
      const gData = await KBService.getKBGraph(currentKbId);
      setGraphData(gData);
    } catch {}
  };

  // Fetch Nodes when currentKbId changes or refreshKey changes
  useEffect(() => {
    if (!currentKbId) return;
    const fetchNodes = async () => {
      try {
        const nodes = await KBService.getKBNodesTree(currentKbId);
        setKbNodes(nodes);
        
        const gData = await KBService.getKBGraph(currentKbId);
        setGraphData(gData);
      } catch (error) {
        console.error("Failed to fetch nodes or graph data:", error);
      }
    };
    fetchNodes();
  }, [currentKbId, refreshKey]);

  const handleNodeSelect = async (node: KBNode) => {
    setSelectedNode(node);
    setViewMode('editor'); // 确保无论是从侧边栏还是知识图谱点击，都跳转到编辑视图
    
    try {
      // TODO: [BACKEND API] GET /api/kb/nodes/:id
      const fullNode = await KBService.getKBNode(node.id);
      setEditContent(fullNode.content || '');
      setEditTitle(fullNode.title);
      setEditTags(fullNode.tags || []);
      setEditImportance(fullNode.importance || 3);
      setEditDifficulty(fullNode.difficulty || 3);
      setEditStatus(fullNode.status || 'new');
      setIsEditing(false);
    } catch (error) {
      console.error("Failed to fetch full node content:", error);
    }
    
    trackBehavior('node_select', { nodeId: node.id, title: node.title });
  };

  const handleSave = async () => {
    if (!selectedNode) return;
    setIsSaving(true);
    try {
      // TODO: [BACKEND API] PUT /api/kb/nodes/:id
      await KBService.updateKBNode(selectedNode.id, {
        content: editContent,
        title: editTitle,
        tags: editTags,
        importance: editImportance,
        difficulty: editDifficulty,
        status: editStatus
      });
      
      // Refresh nodes and graph
      const nodes = await KBService.getKBNodesTree(currentKbId);
      setKbNodes(nodes);
      const gData = await KBService.getKBGraph(currentKbId);
      setGraphData(gData);
      
      setIsEditing(false);
      trackMilestone('save_note', { nodeId: selectedNode.id, title: editTitle });
    } catch (error) {
      console.error("Failed to save node:", error);
    } finally {
      setIsSaving(false);
    }
  };

  const handleDeleteNode = async (id: string) => {
    try {
      // TODO: [BACKEND API] DELETE /api/kb/nodes/:id
      await KBService.deleteKBNode(id);
      const nodes = await KBService.getKBNodesTree(currentKbId);
      setKbNodes(nodes);
      const gData = await KBService.getKBGraph(currentKbId);
      setGraphData(gData);
      if (selectedNode?.id === id) setSelectedNode(null);
    } catch (error) {
      console.error("Failed to delete node:", error);
    }
  };

  const handleAddKb = async () => {
    try {
      // TODO: [BACKEND API] POST /api/kb
      const newKb = await KBService.createKnowledgeBase({ title: '新知识库' });
      setKbs([...kbs, newKb]);
      setCurrentKbId(newKb.id);
    } catch (error) {
      console.error("Failed to create KB:", error);
    }
  };

  const handleDeleteKb = async (id: string) => {
    try {
      // TODO: [BACKEND API] DELETE /api/kb/:id
      await KBService.deleteKnowledgeBase(id);
      const newKbs = kbs.filter(k => k.id !== id);
      setKbs(newKbs);
      if (currentKbId === id && newKbs.length > 0) {
        setCurrentKbId(newKbs[0].id);
      } else if (newKbs.length === 0) {
        setCurrentKbId('');
      }
    } catch (error) {
      console.error("Failed to delete KB:", error);
    }
  };

  const handleRenameKb = async (id: string, newTitle: string) => {
    try {
      // TODO: [BACKEND API] PUT /api/kb/:id
      await KBService.updateKnowledgeBase(id, { title: newTitle });
      setKbs(kbs.map(k => k.id === id ? { ...k, title: newTitle } : k));
    } catch (error) {
      console.error("Failed to rename KB:", error);
    }
  };

  const handleRenameNode = async (id: string, newTitle: string) => {
    try {
      // TODO: [BACKEND API] PUT /api/kb/nodes/:id
      await KBService.updateKBNode(id, { title: newTitle });
      const nodes = await KBService.getKBNodesTree(currentKbId);
      setKbNodes(nodes);
      const gData = await KBService.getKBGraph(currentKbId);
      setGraphData(gData);
      if (selectedNode?.id === id) {
        setSelectedNode({ ...selectedNode, title: newTitle });
        setEditTitle(newTitle);
      }
    } catch (error) {
      console.error("Failed to rename node:", error);
    }
  };

  const handleAddDocument = async () => {
    try {
      // TODO: [BACKEND API] POST /api/kb/:kbId/nodes
      const newDoc = await KBService.createKBNode(currentKbId, {
        title: '新文档',
        content: '# 新文档\n\n在这里开始编写内容...',
        importance: 3,
        difficulty: 3,
        status: 'new',
        tags: ['未分类']
      });
      const nodes = await KBService.getKBNodesTree(currentKbId);
      setKbNodes(nodes);
      const gData = await KBService.getKBGraph(currentKbId);
      setGraphData(gData);
      handleNodeSelect(newDoc);
      setViewMode('editor');
      setIsEditing(true);
    } catch (error) {
      console.error("Failed to create document:", error);
    }
  };

  const handleGenerateAI = async () => {
    if (!aiTopic.trim()) return;
    setIsGenerating(true);
    try {
      // TODO: [BACKEND API] POST /api/kb/:kbId/ai/generate
      await KBService.generateAIdocs(currentKbId, aiTopic);
      
      const nodes = await KBService.getKBNodesTree(currentKbId);
      setKbNodes(nodes);
      const gData = await KBService.getKBGraph(currentKbId);
      setGraphData(gData);
      setAiTopic('');
    } catch (error) {
      console.error("AI Generation failed", error);
    } finally {
      setIsGenerating(false);
    }
  };

  const handleImportMd = async (file: File) => {
    if (!currentKbId) return;
    setIsImporting(true);
    try {
      const content = await file.text();
      const created = await KBService.importMarkdown(currentKbId, content);

      const nodes = await KBService.getKBNodesTree(currentKbId);
      setKbNodes(nodes);
      const gData = await KBService.getKBGraph(currentKbId);
      setGraphData(gData);

      // Select the first created node
      if (created.length > 0) {
        handleNodeSelect(created[0]);
      }

    } catch (error) {
      console.error("Import MD failed", error);
    } finally {
      setIsImporting(false);
    }
  };

  if (isInitialLoading) {
    return (
      <div className="h-full w-full flex items-center justify-center bg-canvas">
        <div className="flex flex-col items-center gap-4 text-ink">
          <Loader2 size={40} className="animate-spin" />
          <p className="font-bold italic">正在加载知识库...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="h-full flex overflow-hidden bg-canvas">
      <KBSidebar
        kbs={kbs}
        currentKbId={currentKbId}
        setCurrentKbId={setCurrentKbId}
        kbNodes={kbNodes}
        selectedNode={selectedNode}
        onNodeSelect={handleNodeSelect}
        onAddKb={handleAddKb}
        onDeleteKb={handleDeleteKb}
        onRenameKb={handleRenameKb}
        onAddDocument={handleAddDocument}
        onDeleteNode={handleDeleteNode}
        onRenameNode={handleRenameNode}
        onImportMd={handleImportMd}
      />

      {/* Main Area */}
      <div className="flex-1 flex flex-col overflow-hidden relative">
        {/* Top Bar */}
        <div className="h-14 border-b-2 border-ink bg-white flex items-center justify-between px-4 shrink-0 shadow-sm z-10">
          <div className="flex items-center gap-2 bg-canvas/50 p-1 rounded-lg border-2 border-ink">
            <button 
              className={`px-4 py-1.5 rounded-md text-sm font-bold flex items-center gap-2 transition-all duration-200 ${viewMode === 'editor' ? 'bg-ink text-white shadow-md' : 'hover:bg-ink/10 text-ink/70'}`}
              onClick={() => setViewMode('editor')}
            >
              <Edit2 size={16} /> 编辑视图
            </button>
            <button 
              className={`px-4 py-1.5 rounded-md text-sm font-bold flex items-center gap-2 transition-all duration-200 ${viewMode === 'graph' ? 'bg-ink text-white shadow-md' : 'hover:bg-ink/10 text-ink/70'}`}
              onClick={() => setViewMode('graph')}
            >
              <Network size={16} /> 知识图谱
            </button>
          </div>

          {/* AI Generation */}
          <div className="flex items-center gap-2">
            <input 
              type="text" 
              placeholder="输入知识点让 AI 生成文档..." 
              className="px-4 py-2 border-2 border-ink rounded-lg text-sm w-64 outline-none focus:border-bright-pink focus:shadow-[2px_2px_0px_0px_rgba(78,59,49,1)] transition-all"
              value={aiTopic}
              onChange={(e) => setAiTopic(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleGenerateAI()}
            />
            <HandButton variant="accent" className="py-2 px-4 text-sm" onClick={handleGenerateAI} disabled={isGenerating}>
              {isGenerating ? <span className="animate-pulse">生成中...</span> : <><Sparkles size={16} className="inline mr-1" /> AI 生成</>}
            </HandButton>
          </div>
        </div>

        {/* Content Area */}
        <div className="flex-1 overflow-hidden relative bg-canvas/30">
          <AnimatePresence mode="wait">
            {viewMode === 'graph' ? (
              <motion.div 
                key="graph"
                initial={{ opacity: 0, scale: 0.98 }}
                animate={{ opacity: 1, scale: 1 }}
                exit={{ opacity: 0, scale: 1.02 }}
                transition={{ duration: 0.2 }}
                className="absolute inset-0"
              >
                <KBGraph 
                  graphData={graphData} 
                  onNodeSelect={(nodeId) => { 
                    const findNode = (nodes: KBNode[]): KBNode | null => {
                      for (const n of nodes) {
                        if (n.id === nodeId) return n;
                        if (n.children) {
                          const found = findNode(n.children);
                          if (found) return found;
                        }
                      }
                      return null;
                    };
                    const node = findNode(kbNodes);
                    if (node) handleNodeSelect(node);
                  }} 
                />
              </motion.div>
            ) : (
              <motion.div 
                key="editor"
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -10 }}
                transition={{ duration: 0.2 }}
                className="absolute inset-0"
              >
                {selectedNode ? (
                  <div className="h-full flex flex-col">
                    {/* Compact Metadata Header */}
                    <div className="bg-white border-b-2 border-ink p-3 flex flex-wrap items-center gap-4 shrink-0 shadow-sm z-10">
                      {isEditing ? (
                        <input 
                          value={editTitle} 
                          onChange={e => setEditTitle(e.target.value)} 
                          className="text-xl font-black italic border-b-2 border-ink/30 focus:border-ink outline-none px-1 transition-colors"
                        />
                      ) : (
                        <h1 className="text-xl font-black italic">{selectedNode.title}</h1>
                      )}
                      
                      <div className="flex items-center gap-2 ml-auto">
                        {/* Tags */}
                        <div className="flex items-center gap-1">
                          {isEditing ? (
                            <input 
                              value={editTags.join(', ')} 
                              onChange={e => setEditTags(e.target.value.split(',').map(t => t.trim()).filter(Boolean).slice(0, 3))}
                              placeholder="标签 (逗号分隔)"
                              className="text-xs border-2 border-ink px-2 py-1 w-40 outline-none focus:border-bright-pink transition-colors rounded"
                            />
                          ) : (
                            editTags.map(tag => (
                              <span key={tag} className="px-2 py-0.5 bg-ink text-white text-xs font-bold rounded-sm shadow-[1px_1px_0px_0px_rgba(0,0,0,0.2)]">#{tag}</span>
                            ))
                          )}
                        </div>
                        
                        {/* Status */}
                        <div className="flex items-center gap-2 text-xs font-bold border-l-2 border-ink/20 pl-3">
                          <span className="text-ink/60">状态:</span>
                          {isEditing ? (
                            <select 
                              value={editStatus} 
                              onChange={e => setEditStatus(e.target.value as any)}
                              className="border-2 border-ink px-1 py-0.5 rounded outline-none focus:border-bright-pink"
                            >
                              <option value="new">新知识</option>
                              <option value="learning">学习中</option>
                              <option value="mastered">已掌握</option>
                            </select>
                          ) : (
                            <span className={`px-2 py-0.5 rounded-sm border-2 border-ink ${editStatus === 'mastered' ? 'bg-grass-green text-white' : editStatus === 'learning' ? 'bg-bright-yellow text-ink' : 'bg-canvas text-ink/60'}`}>
                              {editStatus === 'mastered' ? '已掌握' : editStatus === 'learning' ? '学习中' : '新知识'}
                            </span>
                          )}
                        </div>

                        {/* Importance & Difficulty */}
                        <div className="flex items-center gap-3 text-xs font-bold border-l-2 border-ink/20 pl-3">
                          <div className="flex items-center gap-1">
                            <span className="text-ink/60">重要度:</span>
                            {isEditing ? (
                              <input type="number" min="1" max="5" value={editImportance} onChange={e => setEditImportance(Number(e.target.value))} className="w-10 border-2 border-ink px-1 rounded outline-none focus:border-bright-pink" />
                            ) : (
                              <span className="text-vibrant-orange">{'★'.repeat(editImportance)}</span>
                            )}
                          </div>
                          <div className="flex items-center gap-1">
                            <span className="text-ink/60">难度:</span>
                            {isEditing ? (
                              <input type="number" min="1" max="5" value={editDifficulty} onChange={e => setEditDifficulty(Number(e.target.value))} className="w-10 border-2 border-ink px-1 rounded outline-none focus:border-bright-pink" />
                            ) : (
                              <span className="text-deep-blue">{'●'.repeat(editDifficulty)}</span>
                            )}
                          </div>
                        </div>

                        {/* Actions */}
                        <div className="flex items-center gap-2 border-l-2 border-ink/20 pl-3">
                          {isEditing ? (
                            <HandButton variant="primary" className="py-1 px-4 text-xs relative" onClick={handleSave} disabled={isSaving}>
                              {isSaving ? (
                                <><Loader2 size={14} className="inline mr-1 animate-spin" /> 保存中...</>
                              ) : (
                                <><Save size={14} className="inline mr-1" /> 保存</>
                              )}
                            </HandButton>
                          ) : (
                            <HandButton variant="default" className="py-1 px-4 text-xs" onClick={() => setIsEditing(true)}>
                              <Edit3 size={14} className="inline mr-1" /> 编辑
                            </HandButton>
                          )}
                        </div>
                      </div>
                    </div>

                    {/* Editor / Viewer with Animation Feedback */}
                    <motion.div 
                      className="flex-1 overflow-hidden bg-white relative"
                      animate={{
                        boxShadow: isEditing ? 'inset 0 0 0 2px var(--color-bright-pink)' : 'inset 0 0 0 0px transparent',
                      }}
                      transition={{ duration: 0.3 }}
                    >
                      <KBEditor 
                        nodeId={selectedNode.id}
                        initialValue={editContent} 
                        onChange={setEditContent} 
                        isEditing={isEditing} 
                      />
                    </motion.div>
                  </div>
                ) : (
                  <div className="flex-1 flex flex-col items-center justify-center opacity-30 h-full">
                    <BookOpen size={80} strokeWidth={1} />
                    <p className="mt-4 font-black italic text-xl">选择一个文档开始阅读或编辑</p>
                  </div>
                )}
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </div>
    </div>
  );
};
