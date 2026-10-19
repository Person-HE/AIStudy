"""T-031 知识库 CRUD（契约 §4、tasks 03 rule 1~5）。

核心约定：目标专属库由 T-023 decompose 自动建（本模块仅手动库）；无 GET /kbs/{kb_id}
详情端点（契约 §4 未列，详情页由列表+docs+points 组合）——B19 口径。
级联软删走 core/cascade.cascade_soft_delete_kb（恢复逆操作归 T-103/T-037）。
"""
