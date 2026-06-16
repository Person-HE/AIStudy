import { KBNode, KnowledgeBase } from '../types';
import { httpClient } from './httpClient';

/**
 * 知识库服务
 * 对接后端 /api/kb 接口
 */
export const KBService = {
  // ==========================================
  // 1. 知识库 (Knowledge Base) 相关 API
  // ==========================================

  /**
   * 获取所有知识库列表
   * @api {get} /api/kb
   */
  async getKnowledgeBases(): Promise<KnowledgeBase[]> {
    return httpClient<KnowledgeBase[]>('/api/kb/');
  },

  /**
   * 创建新的知识库
   * @api {post} /api/kb
   */
  async createKnowledgeBase(data: Partial<KnowledgeBase>): Promise<KnowledgeBase> {
    return httpClient<KnowledgeBase>('/api/kb/', {
      method: 'POST',
      body: { title: data.title, description: data.description },
    });
  },

  /**
   * 更新知识库信息 (如重命名)
   * @api {put} /api/kb/:id
   */
  async updateKnowledgeBase(id: string, data: Partial<KnowledgeBase>): Promise<KnowledgeBase> {
    return httpClient<KnowledgeBase>(`/api/kb/${id}`, {
      method: 'PUT',
      body: { title: data.title, description: data.description },
    });
  },

  /**
   * 删除知识库
   * @api {delete} /api/kb/:id
   */
  async deleteKnowledgeBase(id: string): Promise<void> {
    await httpClient<void>(`/api/kb/${id}`, {
      method: 'DELETE',
    });
  },

  // ==========================================
  // 2. 文档节点 (Document Node) 相关 API
  // ==========================================

  /**
   * 获取指定知识库下的所有文档节点树 (不包含正文)
   * @api {get} /api/kb/:kbId/nodes/tree
   */
  async getKBNodesTree(kbId: string): Promise<KBNode[]> {
    return httpClient<KBNode[]>(`/api/kb/${kbId}/nodes/tree`);
  },

  /**
   * 获取单个文档完整内容
   * @api {get} /api/kb/nodes/:id
   */
  async getKBNode(id: string): Promise<KBNode> {
    return httpClient<KBNode>(`/api/kb/nodes/${id}`);
  },

  /**
   * 创建新的文档节点 (支持指定父节点)
   * @api {post} /api/kb/:kbId/nodes
   */
  async createKBNode(kbId: string, data: Partial<KBNode>): Promise<KBNode> {
    return httpClient<KBNode>(`/api/kb/${kbId}/nodes`, {
      method: 'POST',
      body: {
        title: data.title,
        content: data.content,
        importance: data.importance,
        difficulty: data.difficulty,
        status: data.status,
        tags: data.tags,
        parentId: data.parentId,
      },
    });
  },

  /**
   * 更新文档节点 (内容、标题、元数据等)
   * @api {put} /api/kb/nodes/:id
   */
  async updateKBNode(id: string, data: Partial<KBNode>): Promise<KBNode> {
    return httpClient<KBNode>(`/api/kb/nodes/${id}`, {
      method: 'PUT',
      body: data,
    });
  },

  /**
   * 删除文档节点
   * @api {delete} /api/kb/nodes/:id
   */
  async deleteKBNode(id: string): Promise<void> {
    await httpClient<void>(`/api/kb/nodes/${id}`, {
      method: 'DELETE',
    });
  },

  // ==========================================
  // 3. 知识图谱 (Knowledge Graph)
  // ==========================================

  /**
   * 获取当前知识库对应的知识图谱数据
   * @api {get} /api/kb/:kbId/graph
   */
  async getKBGraph(kbId: string): Promise<{ nodes: any[], links: any[] }> {
    return httpClient<{ nodes: any[], links: any[] }>(`/api/kb/${kbId}/graph`);
  },

  // ==========================================
  // 4. AI 辅助生成 (AI Generation)
  // ==========================================

  /**
   * AI 生成多个文档节点及内容
   * @api {post} /api/kb/:kbId/ai/generate
   */
  async generateAIdocs(kbId: string, topic: string): Promise<KBNode[]> {
    return httpClient<KBNode[]>(`/api/kb/${kbId}/ai/generate`, {
      method: 'POST',
      body: { topic },
    });
  },

  /**
   * Import markdown content and create KB nodes from heading structure
   * @api {post} /api/kb/:kbId/import-md
   */
  async importMarkdown(kbId: string, content: string): Promise<KBNode[]> {
    return httpClient<KBNode[]>(`/api/kb/${kbId}/import-md`, {
      method: 'POST',
      body: { content },
    });
  },
};
