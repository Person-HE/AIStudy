import React, { useState, useRef, useEffect } from 'react';
import { MessageSquare, BrainCircuit, Clock } from 'lucide-react';
import { HandCard, HandButton } from '../shared';
import { AssessmentService } from '../../services/AssessmentService';
import { useFeedback } from '../feedback/FeedbackProvider';

interface Props {
  mode: 'FEYNMAN' | 'INTERVIEW';
  sessionId: string;
  initialMessage: string;
  timeLimitPerTurn: number;
  onFinish: () => void;
}

export const ChatView: React.FC<Props> = ({ mode, sessionId, initialMessage, timeLimitPerTurn, onFinish }) => {
  const [chatMessages, setChatMessages] = useState<{ role: 'ai' | 'user', text: string }[]>([
    { role: 'ai', text: initialMessage }
  ]);
  const [chatInput, setChatInput] = useState('');
  const [isAiTyping, setIsAiTyping] = useState(false);
  const [timeLeft, setTimeLeft] = useState(timeLimitPerTurn);
  
  const chatEndRef = useRef<HTMLDivElement>(null);
  const { trackBehavior } = useFeedback();

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [chatMessages, isAiTyping]);

  // Turn Timer
  useEffect(() => {
    if (isAiTyping) return;
    
    const timer = setInterval(() => {
      setTimeLeft(prev => prev - 1);
    }, 1000);
    
    return () => clearInterval(timer);
  }, [isAiTyping, chatMessages]);

  // Timeout handler
  useEffect(() => {
    if (timeLeft <= 0 && !isAiTyping) {
      handleChatSend(true);
    }
  }, [timeLeft, isAiTyping]);

  const handleChatSend = async (isTimeout: boolean = false) => {
    if ((!chatInput.trim() && !isTimeout) || isAiTyping) return;
    
    const userMsg = isTimeout ? "（思考时间到，未作答）" : chatInput;
    
    setChatMessages(prev => [...prev, { role: 'user', text: userMsg }]);
    setChatInput('');
    setIsAiTyping(true);
    
    if (!isTimeout) {
      trackBehavior('chat_send', { mode, text: userMsg });
    }

    try {
      const res = await AssessmentService.sendChatMessage(sessionId, userMsg, isTimeout);
      setChatMessages(prev => [...prev, { role: 'ai', text: res.reply }]);
      setTimeLeft(timeLimitPerTurn); // Reset timer for next turn
      if (res.suggestEnd) {
        // AI suggests ending, could show a special UI here
      }
    } catch (e) {
      console.error(e);
    } finally {
      setIsAiTyping(false);
    }
  };

  const formatTime = (seconds: number) => {
    const m = Math.floor(seconds / 60);
    const s = seconds % 60;
    return `${m}:${s.toString().padStart(2, '0')}`;
  };

  return (
    <div className="h-full flex flex-col bg-canvas p-8">
      <div className="flex items-center justify-between mb-6">
        <div className="px-4 py-2 bg-white border-2 border-ink shadow-[2px_2px_0px_0px_rgba(0,0,0,1)] font-bold rounded-lg flex items-center gap-2">
          {mode === 'FEYNMAN' ? <MessageSquare size={18} className="text-bright-pink" /> : <BrainCircuit size={18} className="text-deep-blue" />}
          {mode === 'FEYNMAN' ? '费曼学习法' : '对话考官'}
        </div>
        
        <div className={`flex items-center gap-2 font-mono font-bold text-lg px-4 py-2 bg-white border-2 border-ink shadow-[2px_2px_0px_0px_rgba(0,0,0,1)] rounded-lg ${timeLeft < 10 && !isAiTyping ? 'text-bright-pink animate-pulse' : 'text-ink'}`}>
          <Clock size={20} />
          {isAiTyping ? '--:--' : formatTime(timeLeft)}
        </div>

        <HandButton variant="accent" onClick={onFinish} disabled={isAiTyping}>
          结束考察并生成报告
        </HandButton>
      </div>

      <HandCard className="flex-1 flex flex-col bg-white max-w-4xl mx-auto w-full overflow-hidden">
        <div className="flex-1 p-6 overflow-y-auto space-y-6 custom-scrollbar">
          {chatMessages.map((msg, i) => (
            <div key={i} className={`flex ${msg.role === 'ai' ? 'justify-start' : 'justify-end'}`}>
              <div className={`max-w-[80%] p-4 rounded-2xl border-2 border-ink shadow-[2px_2px_0px_0px_rgba(0,0,0,1)] ${msg.role === 'ai' ? 'bg-canvas/50 rounded-tl-none' : 'bg-bright-yellow/30 rounded-tr-none'}`}>
                <p className="leading-relaxed whitespace-pre-wrap">{msg.text}</p>
              </div>
            </div>
          ))}
          {isAiTyping && (
            <div className="flex justify-start">
              <div className="p-4 rounded-2xl border-2 border-ink bg-canvas/50 rounded-tl-none flex items-center gap-2">
                <span className="w-2 h-2 bg-ink rounded-full animate-bounce"></span>
                <span className="w-2 h-2 bg-ink rounded-full animate-bounce" style={{ animationDelay: '0.2s' }}></span>
                <span className="w-2 h-2 bg-ink rounded-full animate-bounce" style={{ animationDelay: '0.4s' }}></span>
              </div>
            </div>
          )}
          <div ref={chatEndRef} />
        </div>
        
        <div className="p-4 border-t-2 border-ink bg-canvas/30 flex gap-4">
          <input 
            value={chatInput}
            onChange={(e) => setChatInput(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && handleChatSend(false)}
            placeholder={mode === 'FEYNMAN' ? "用你的话解释..." : "回答考官..."}
            disabled={isAiTyping}
            className="flex-1 bg-white border-2 border-ink rounded-lg px-4 py-3 outline-none focus:border-bright-pink shadow-[inset_0_2px_4px_rgba(0,0,0,0.05)]"
          />
          <HandButton variant="primary" onClick={() => handleChatSend(false)} disabled={isAiTyping || !chatInput.trim()}>
            发送
          </HandButton>
        </div>
      </HandCard>
    </div>
  );
};
