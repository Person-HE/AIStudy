import React, { useState, useEffect, useRef } from 'react';
import { ChevronLeft, ChevronRight, Check } from 'lucide-react';
import { HandCard, HandButton } from '../shared';
import { GoalCards, KnowledgeCard, CardType, CARD_TYPE_CONFIG, CARD_TYPE_ORDER } from '../../services/LearningPathService';
import { useFeedback } from '../feedback/FeedbackProvider';

interface Props {
  cards: GoalCards | null;
  onComplete: () => void;
}

export const LearningCards: React.FC<Props> = ({ cards, onComplete }) => {
  const [activeType, setActiveType] = useState<CardType>('original');
  const [cardIndex, setCardIndex] = useState(0);
  const contentRef = useRef<HTMLDivElement>(null);
  const { trackBehavior, trackMilestone } = useFeedback();

  // 当cards变化时重置
  useEffect(() => {
    setActiveType('original');
    setCardIndex(0);
  }, [cards]);

  // 当切换类型时重置索引
  useEffect(() => {
    setCardIndex(0);
  }, [activeType]);

  // 行为追踪
  useEffect(() => {
    if (!cards) return;
    const currentCards = cards[activeType];
    if (currentCards && currentCards.length > 0 && cardIndex < currentCards.length) {
      trackBehavior('view_card', { type: activeType, title: currentCards[cardIndex].title });
    }
  }, [activeType, cardIndex, cards, trackBehavior]);

  // 处理动画卡片交互
  useEffect(() => {
    if (!contentRef.current || !cards) return;
    
    const currentCards = cards[activeType];
    if (!currentCards || currentCards.length === 0) return;
    if (activeType !== 'animation') return;

    const inputs = contentRef.current.querySelectorAll('input[data-css-var]');
    const cleanupFns: (() => void)[] = [];

    inputs.forEach(input => {
      const varName = input.getAttribute('data-css-var');
      const unit = input.getAttribute('data-unit') || '';
      
      if (!varName) return;

      const container = input.closest('.p-4');
      if (!container) return;
      
      const el = container.querySelector('.animate-demo') as HTMLElement;
      if (!el) return;

      const updateVar = (e: Event) => {
        const val = (e.target as HTMLInputElement).value;
        el.style.setProperty(varName, val + unit);
      };

      input.addEventListener('input', updateVar);
      el.style.setProperty(varName, (input as HTMLInputElement).value + unit);

      cleanupFns.push(() => input.removeEventListener('input', updateVar));
    });

    return () => cleanupFns.forEach(fn => fn());
  }, [cards, activeType, cardIndex]);

  if (!cards) return null;

  // 获取当前类型的卡片列表
  const currentCards = cards[activeType] || [];
  const currentCard = currentCards[cardIndex];

  // 计算总卡片数
  const totalCards = CARD_TYPE_ORDER.reduce((sum, type) => sum + (cards[type]?.length || 0), 0);
  if (totalCards === 0) return null;

  const handlePrev = () => {
    if (cardIndex > 0) {
      setCardIndex(prev => prev - 1);
    } else {
      // 切换到上一个有卡片的类型
      const currentTypeIdx = CARD_TYPE_ORDER.indexOf(activeType);
      for (let i = currentTypeIdx - 1; i >= 0; i--) {
        const prevType = CARD_TYPE_ORDER[i];
        if (cards[prevType]?.length > 0) {
          setActiveType(prevType);
          setCardIndex(cards[prevType].length - 1);
          break;
        }
      }
    }
  };

  const handleNext = () => {
    if (cardIndex < currentCards.length - 1) {
      setCardIndex(prev => prev + 1);
    } else {
      // 切换到下一个有卡片的类型
      const currentTypeIdx = CARD_TYPE_ORDER.indexOf(activeType);
      for (let i = currentTypeIdx + 1; i < CARD_TYPE_ORDER.length; i++) {
        const nextType = CARD_TYPE_ORDER[i];
        if (cards[nextType]?.length > 0) {
          setActiveType(nextType);
          setCardIndex(0);
          break;
        }
      }
    }
  };

  const handleFinish = () => {
    trackMilestone('complete_goal', { totalCards });
    onComplete();
  };

  // 判断是否是最后一张卡片
  const isLastCard = () => {
    const currentTypeIdx = CARD_TYPE_ORDER.indexOf(activeType);
    // 当前类型还有后续卡片
    if (cardIndex < currentCards.length - 1) return false;
    // 检查后续类型是否有卡片
    for (let i = currentTypeIdx + 1; i < CARD_TYPE_ORDER.length; i++) {
      if (cards[CARD_TYPE_ORDER[i]]?.length > 0) return false;
    }
    return true;
  };

  const isFirstCard = () => {
    const currentTypeIdx = CARD_TYPE_ORDER.indexOf(activeType);
    if (cardIndex > 0) return false;
    for (let i = currentTypeIdx - 1; i >= 0; i--) {
      if (cards[CARD_TYPE_ORDER[i]]?.length > 0) return false;
    }
    return true;
  };

  return (
    <div className="flex-1 flex flex-col h-full bg-canvas p-6 overflow-hidden min-w-0">
      {/* 4类Tab切换 */}
      <div className="flex gap-2 mb-4 justify-center flex-wrap">
        {CARD_TYPE_ORDER.map((type) => {
          const typeCards = cards[type] || [];
          const config = CARD_TYPE_CONFIG[type];
          const isActive = activeType === type;
          const hasCards = typeCards.length > 0;
          
          return (
            <button
              key={type}
              onClick={() => hasCards ? setActiveType(type) : undefined}
              className={`
                px-4 py-2 font-bold text-sm border-3 border-ink transition-all flex items-center gap-2
                ${isActive 
                  ? `${config.color} text-white shadow-[3px_3px_0px_0px_rgba(0,0,0,1)]` 
                  : hasCards 
                    ? 'bg-white text-ink shadow-[2px_2px_0px_0px_rgba(0,0,0,1)] hover:shadow-none hover:translate-x-0.5 hover:translate-y-0.5' 
                    : 'bg-gray-100 text-gray-400 shadow-none cursor-not-allowed opacity-50'
                }
              `}
            >
              <span>{config.icon}</span>
              <span>{config.label}</span>
              {hasCards && <span className="ml-1 text-xs opacity-80">({typeCards.length})</span>}
            </button>
          );
        })}
      </div>

      {/* 当前类型内的卡片进度指示器 */}
      {currentCards.length > 1 && (
        <div className="flex gap-2 mb-4 justify-center">
          {currentCards.map((_, idx) => (
            <button
              key={idx}
              onClick={() => setCardIndex(idx)}
              className={`h-2 rounded-full transition-all duration-300 ${
                idx === cardIndex 
                  ? 'w-8 bg-bright-pink border-2 border-ink' 
                  : 'w-2 bg-ink/20 hover:bg-ink/40'
              }`}
            />
          ))}
        </div>
      )}

      {/* 卡片内容 */}
      {currentCard ? (
        <HandCard className="flex-1 flex flex-col bg-white overflow-hidden max-w-4xl mx-auto w-full shadow-[8px_8px_0px_0px_rgba(0,0,0,1)] min-w-0">
          <div className="p-4 border-b-2 border-ink bg-bright-yellow/10 flex items-center justify-between shrink-0">
            <span className="font-black text-lg px-3 py-1 bg-white border-2 border-ink rounded-full shadow-[2px_2px_0px_0px_rgba(0,0,0,1)] truncate max-w-[70%]">
              {currentCard.title}
            </span>
            <div className="flex items-center gap-2 shrink-0">
              <span className={`px-2 py-0.5 text-xs font-bold text-white rounded ${CARD_TYPE_CONFIG[activeType].color}`}>
                {CARD_TYPE_CONFIG[activeType].label}
              </span>
              <span className="text-sm font-bold text-ink/50">
                {cardIndex + 1} / {currentCards.length}
              </span>
            </div>
          </div>
          
          <div className="flex-1 overflow-y-auto p-4 md:p-8 custom-scrollbar min-h-0">
            <div 
              ref={contentRef}
              className="w-full min-h-full min-w-0"
              dangerouslySetInnerHTML={{ __html: currentCard.html }}
            />
          </div>

          <div className="p-4 border-t-2 border-ink bg-canvas/30 flex items-center justify-between shrink-0">
            <HandButton variant="default" onClick={handlePrev} disabled={isFirstCard()}>
              <ChevronLeft size={18} className="inline mr-1" /> 上一页
            </HandButton>
            
            {isLastCard() ? (
              <HandButton variant="accent" onClick={handleFinish}>
                完成学习 <Check size={18} className="inline ml-1" />
              </HandButton>
            ) : (
              <HandButton variant="primary" onClick={handleNext}>
                下一页 <ChevronRight size={18} className="inline ml-1" />
              </HandButton>
            )}
          </div>
        </HandCard>
      ) : (
        <div className="flex-1 flex items-center justify-center">
          <div className="text-center">
            <p className="text-ink/40 text-lg font-bold">该类型暂无卡片</p>
            <p className="text-ink/30 text-sm mt-2">请切换到其他类型查看</p>
          </div>
        </div>
      )}
    </div>
  );
};
