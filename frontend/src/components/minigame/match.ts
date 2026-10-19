// 配对数据投影（T-057 match 游戏；纯函数，确定性可测）。
// 题目/选项全部来自开检下发题集（T-057 rule 2 知识内核约束——不发明任何内容）；
// 右列按题目倒序展开选项（乱序仅动展示顺序，映射 qid→answer_index 保持原值）。

export interface GameQuestion {
  qid: string;
  stem: string;
  options: string[];
}

export interface PairEntry {
  qid: string;
  /** 选项在原题 options 中的下标（answer_index 求值保持服务端判定键口径） */
  idx: number;
  text: string;
}

export function pairEntries(qs: GameQuestion[]): PairEntry[] {
  const out: PairEntry[] = [];
  for (let i = qs.length - 1; i >= 0; i--) {
    const q = qs[i];
    (q.options ?? []).forEach((text, idx) => out.push({ qid: q.qid, idx, text }));
  }
  return out;
}
