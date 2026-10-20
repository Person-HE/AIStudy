"""notifications 模块（T-091）：站内通知 API（interaction-spec §10）。

端点面（契约 §10 仅两端点；push 三端点属 T-093）：
- GET  /notifications?status=unread|read|all → {items[…], unread_count}
- POST /notifications/{id}/read → 204 幂等（不存在 → 404 #2）
- 无 read-all 端点（契约外 B19；批量已读=前端逐条循环调 read，T-095 承接）。
- 注册 on_review_due 钩子（T-072 dispatch 事务内触发 → notify 站内行，规则 4a），由
  main.py 导入本包托管 router 时激活（与 jobs/tasks 模块「导入即注册」同约定）。
"""
