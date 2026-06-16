import { KBNode, KnowledgeBase } from '../types';

export const MOCK_KNOWLEDGE_BASES: KnowledgeBase[] = [
  {
    id: 'kb-1',
    userId: 'user-1',
    title: '计算机科学基础',
    description: '包含网络、操作系统等基础知识',
    createdAt: '2026-01-01T00:00:00Z',
    updatedAt: '2026-04-10T00:00:00Z'
  },
  {
    id: 'kb-2',
    userId: 'user-1',
    title: '前端开发进阶',
    description: 'React, Vue, 性能优化等',
    createdAt: '2026-02-01T00:00:00Z',
    updatedAt: '2026-04-10T00:00:00Z'
  }
];

export const MOCK_KB: KBNode[] = [
  {
    id: '1',
    kbId: 'kb-1',
    title: '计算机网络基础',
    content: '# 计算机网络基础\n\n这里是计算机网络基础的概述内容。包含网络模型、协议等基本概念。',
    importance: 5,
    difficulty: 3,
    status: 'learning',
    tags: ['网络', '基础'],
    children: [
      {
        id: '1-1',
        kbId: 'kb-1',
        parentId: '1',
        title: '物理层协议',
        content: '# 物理层协议\n\n物理层是OSI模型的最底层，负责在物理媒介上传输原始的比特流。常见的物理层协议包括以太网物理层标准等。',
        importance: 4,
        difficulty: 4,
        status: 'new',
        tags: ['网络', '协议', '硬件'],
        children: [
          {
            id: '1-1-1',
            kbId: 'kb-1',
            parentId: '1-1',
            title: '以太网协议原理',
            content: '# 以太网协议原理\n\n以太网协议是局域网中最常用的通信协议。它规定了数据帧的格式、寻址方式以及冲突检测机制（CSMA/CD）。\n\n## 核心概念\n- **CSMA/CD**: 载波侦听多路访问/冲突检测\n- **MAC地址**: 物理地址',
            importance: 5,
            difficulty: 4,
            status: 'learning',
            tags: ['网络', '协议', '以太网'],
          },
          {
            id: '1-1-2',
            kbId: 'kb-1',
            parentId: '1-1',
            title: 'MAC地址与帧格式',
            content: '# MAC地址与帧格式\n\nMAC地址是网络设备的物理地址，以太网帧包含目的MAC、源MAC、类型字段和数据载荷。',
            importance: 4,
            difficulty: 3,
            status: 'new',
            tags: ['网络', '协议', 'MAC'],
          }
        ]
      },
      {
        id: '1-2',
        kbId: 'kb-1',
        parentId: '1',
        title: '数据链路层',
        content: '# 数据链路层\n\n数据链路层负责在相邻节点之间建立可靠的数据传输。',
        importance: 4,
        difficulty: 3,
        status: 'new',
        tags: ['网络', '链路层'],
      }
    ]
  },
  {
    id: '2',
    kbId: 'kb-2',
    title: '前端开发进阶',
    content: '# 前端开发进阶\n\n这里是前端开发进阶的知识体系，包含React、Vue等现代框架的深入理解。',
    importance: 4,
    difficulty: 5,
    status: 'new',
    tags: ['前端', 'React'],
    children: [
      {
        id: '2-1',
        kbId: 'kb-2',
        parentId: '2',
        title: 'React Hooks 原理',
        content: '# React Hooks 原理\n\nHooks 允许在函数组件中使用 state 和其他 React 特性。',
        importance: 5,
        difficulty: 4,
        status: 'new',
        tags: ['前端', 'React', 'Hooks'],
      }
    ]
  }
];
