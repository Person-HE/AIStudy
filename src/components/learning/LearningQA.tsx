import React, { useState, useRef, useEffect } from 'react';
import { MessageSquare, Save, Loader2, Send } from 'lucide-react';
import { HandButton } from '../shared';
import { LearningPathService } from '../../services/LearningPathService';
import { useFeedback } from '../feedback/FeedbackProvider';

interface Props {
  goalId: string;
  documentId?: string;
}

export const LearningQA: React.FC<Props> = ({ goalId, documentId }) => {
  const [activeTab, setActiveTab] = useState<'qa' | 'notes'>('qa');
  
  // QA State
  const [messages, setMessages] = useState<{role: 'user'|'ai', content: string}[]>([
    { role: 'ai', content: '你好！针对当前学习目标，你有什么疑问吗？' }
  ]);
  const [input, setInput] = useState('');
  const [isTyping, setIsTyping] = useState(false);
  const chatEndRef = useRef<HTMLDivElement>(null);

  // Notes State
  const [noteContent, setNoteContent] = useState('');
  const [isSavingNote, setIsSavingNote] = useState(false);
  const [saveMessage, setSaveMessage] = useState('');
  
  const { trackBehavior, trackMilestone } = useFeedback();

  // Reset when goal changes
  useEffect(() => {
    setMessages([{ role: 'ai', content: '你好！针对当前学习目标，你有什么疑问吗？' }]);
    setInput('');
    setNoteContent('');
    setSaveMessage('');
  }, [goalId]);

  useEffect(() => {
    if (activeTab === 'qa') {
      chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
    }
  }, [messages, isTyping, activeTab]);

  const handleSendQA = async () => {
    if (!input.trim() || isTyping) return;
    const userMsg = input;
    setMessages(prev => [...prev, { role: 'user', content: userMsg }]);
    setInput('');
    setIsTyping(true);
    
    trackBehavior('ask_question', { question: userMsg });

    try {
      const res = await LearningPathService.askQuestion(goalId, userMsg, messages);
      setMessages(prev => [...prev, { role: 'ai', content: res.reply }]);
    } catch (e) {
      console.error(e);
    } finally {
      setIsTyping(false);
    }
  };

  const handleSaveNote = async () => {
    if (!noteContent.trim() || isSavingNote) return;
    setIsSavingNote(true);
    setSaveMessage('');
    
    trackMilestone('save_note', { length: noteContent.length });
    
    try {
      const res = await LearningPathService.saveNote(goalId, noteContent);
      if (res.success) {
        setSaveMessage(res.message);
        setTimeout(() => setSaveMessage(''), 3000);
      }
    } catch (e) {
      console.error(e);
      setSaveMessage('保存失败');
    } finally {
      setIsSavingNote(false);
    }
  };

  return (
    <div className="w-80 border-l-2 border-ink bg-white flex flex-col h-full shrink-0">
      <div className="flex border-b-2 border-ink">
        <button 
          className={`flex-1 py-3 font-bold text-sm flex items-center justify-center gap-2 border-r-2 border-ink transition-colors ${activeTab === 'qa' ? 'bg-bright-pink text-white' : 'bg-canvas hover:bg-canvas/80'}`}
          onClick={() => setActiveTab('qa')}
        >
          <MessageSquare size={16} /> AI 答疑
        </button>
        <button 
          className={`flex-1 py-3 font-bold text-sm flex items-center justify-center gap-2 transition-colors ${activeTab === 'notes' ? 'bg-grass-green text-white' : 'bg-canvas hover:bg-canvas/80'}`}
          onClick={() => setActiveTab('notes')}
        >
          <Save size={16} /> 学习笔记
        </button>
      </div>

      {activeTab === 'qa' ? (
        <div className="flex-1 flex flex-col overflow-hidden">
          <div className="flex-1 overflow-y-auto p-4 space-y-4 custom-scrollbar bg-canvas/20">
            {messages.map((msg, i) => (
              <div key={i} className={`flex ${msg.role === 'ai' ? 'justify-start' : 'justify-end'}`}>
                <div className={`max-w-[85%] p-3 rounded-xl border-2 border-ink text-sm leading-relaxed ${msg.role === 'ai' ? 'bg-white rounded-tl-none' : 'bg-bright-yellow/30 rounded-tr-none'}`}>
                  {msg.content}
                </div>
              </div>
            ))}
            {isTyping && (
              <div className="flex justify-start">
                <div className="p-3 rounded-xl border-2 border-ink bg-white rounded-tl-none flex items-center gap-1">
                  <span className="w-1.5 h-1.5 bg-ink rounded-full animate-bounce"></span>
                  <span className="w-1.5 h-1.5 bg-ink rounded-full animate-bounce" style={{ animationDelay: '0.2s' }}></span>
                  <span className="w-1.5 h-1.5 bg-ink rounded-full animate-bounce" style={{ animationDelay: '0.4s' }}></span>
                </div>
              </div>
            )}
            <div ref={chatEndRef} />
          </div>
          <div className="p-3 border-t-2 border-ink bg-white flex gap-2">
            <input 
              value={input}
              onChange={e => setInput(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && handleSendQA()}
              placeholder="输入你的疑问..."
              disabled={isTyping}
              className="flex-1 border-2 border-ink rounded px-3 py-2 text-sm outline-none focus:border-bright-pink"
            />
            <button 
              onClick={handleSendQA}
              disabled={isTyping || !input.trim()}
              className="p-2 bg-ink text-white rounded border-2 border-ink hover:bg-ink/80 disabled:opacity-50"
            >
              <Send size={16} />
            </button>
          </div>
        </div>
      ) : (
        <div className="flex-1 flex flex-col p-4 bg-canvas/20">
          <p className="text-xs font-bold text-ink/60 mb-2">记录你的学习心得，将自动保存到知识库中。</p>
          <textarea 
            value={noteContent}
            onChange={e => setNoteContent(e.target.value)}
            placeholder="在这里输入笔记内容..."
            className="flex-1 w-full border-2 border-ink rounded-lg p-3 outline-none focus:border-grass-green resize-none custom-scrollbar mb-4"
          />
          <div className="flex items-center justify-between">
            <span className="text-sm font-bold text-grass-green">{saveMessage}</span>
            <HandButton variant="primary" onClick={handleSaveNote} disabled={isSavingNote || !noteContent.trim()}>
              {isSavingNote ? <Loader2 size={16} className="animate-spin inline mr-1" /> : <Save size={16} className="inline mr-1" />}
              保存笔记
            </HandButton>
          </div>
        </div>
      )}
    </div>
  );
};
