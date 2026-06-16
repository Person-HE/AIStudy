import React, { useEffect } from 'react';
import { motion, AnimatePresence } from 'motion/react';
import { FeedbackData, FeedbackAction } from './FeedbackFactory';
import { X, Zap, AlertCircle, Trophy, Lightbulb } from 'lucide-react';
import { HandButton } from '../shared';

interface Props {
  feedback: FeedbackData;
  onClose: () => void;
  onAction: (action: FeedbackAction) => void;
}

export const FeedbackToast: React.FC<Props> = ({ feedback, onClose, onAction }) => {
  useEffect(() => {
    // Auto close after 10 seconds
    const timer = setTimeout(() => {
      onClose();
    }, 10000);
    return () => clearTimeout(timer);
  }, [feedback, onClose]);

  const getIcon = () => {
    switch (feedback.type) {
      case 'encouragement': return <Zap size={24} className="text-bright-yellow fill-bright-yellow" />;
      case 'warning': return <AlertCircle size={24} className="text-bright-pink" />;
      case 'achievement': return <Trophy size={24} className="text-vibrant-orange" />;
      case 'suggestion': return <Lightbulb size={24} className="text-grass-green" />;
    }
  };

  const getBorderColor = () => {
    switch (feedback.type) {
      case 'encouragement': return 'border-bright-yellow';
      case 'warning': return 'border-bright-pink';
      case 'achievement': return 'border-vibrant-orange';
      case 'suggestion': return 'border-grass-green';
    }
  };

  return (
    <AnimatePresence>
      <motion.div
        initial={{ opacity: 0, y: 50, scale: 0.9 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        exit={{ opacity: 0, y: 20, scale: 0.9 }}
        className="fixed bottom-8 right-8 z-[9999] pointer-events-auto"
      >
        <div className={`p-5 bg-white border-4 ${getBorderColor()} shadow-[8px_8px_0px_0px_rgba(0,0,0,1)] max-w-sm w-full relative`}>
          <button 
            onClick={onClose}
            className="absolute top-2 right-2 p-1 hover:bg-ink/5 rounded-full transition-colors"
          >
            <X size={16} className="text-ink/60" />
          </button>
          
          <div className="flex items-start gap-4">
            <div className="p-3 border-2 border-ink bg-canvas shrink-0 shadow-[2px_2px_0px_0px_rgba(0,0,0,1)]">
              {getIcon()}
            </div>
            <div className="flex-1 min-w-0">
              <h4 className="font-black italic text-lg mb-1 truncate text-ink">{feedback.title}</h4>
              <p className="text-sm font-bold text-ink/80 leading-relaxed mb-4">{feedback.message}</p>
              
              <div className="flex flex-wrap gap-2">
                {feedback.actions.map((action, idx) => (
                  <HandButton 
                    key={idx}
                    variant={action.primary ? 'primary' : 'default'}
                    className="py-1.5 px-3 text-xs"
                    onClick={() => {
                      if (action.actionType === 'DISMISS') {
                        onClose();
                      } else {
                        onAction(action);
                      }
                    }}
                  >
                    {action.label}
                  </HandButton>
                ))}
              </div>
            </div>
          </div>
          
          {/* Progress bar for auto-close */}
          <div className="absolute bottom-0 left-0 h-1 bg-ink/10 w-full">
            <motion.div 
              initial={{ width: '100%' }}
              animate={{ width: 0 }}
              transition={{ duration: 10, ease: 'linear' }}
              className={`h-full ${getBorderColor().replace('border-', 'bg-')}`}
            />
          </div>
        </div>
      </motion.div>
    </AnimatePresence>
  );
};
