-- 0003：知识库文档编辑面（2026-12-04 需求②）——knowledge_doc 增 updated_at 版本锚。
-- 口径：版本值 = COALESCE(updated_at, created_at)（旧行兼容）；PUT 乐观锁以版本比对，
-- 冲突 → 409 #51 DOC_CONTENT_CONFLICT（外部已改动，提示重载）。
ALTER TABLE knowledge_doc ADD COLUMN updated_at TEXT NULL;
