# 03 · 知识域（知识库 · 资料 · 扩写 · 知识点）

> 出口：建库→上传→解析→AI 扩写→知识点可见可复用；交付顺序第 2 位（architecture §6 ②）。

## T-031 知识库 CRUD

### 业务背景
知识库是资料与知识点的容器（目标专属库由 T-023 拆解时自动创建，用户库经本任务手动管理）。

### 业务规则
1. `POST /kbs`：body 契约 `{name:str(1..50), description?:str(1..200)}`；同名（未软删）→ **409** `KB_NAME_EXISTS`(#12，B13#6+HTTP 修正；**无 goal_id 参数**——契约无此字段，目标库归 T-023)。
2. `GET /kbs`：`{items:[{kb_id, name, description?, doc_count, point_count}]}`（未软删统计）。
3. `DELETE /kbs/{kb_id}`：body `{confirm:true}`——confirm 缺失/非 true→400 `CONFIRM_REQUIRED`(#39，B17.3 危险删除类)；软删（deleted_at）级联其下 doc/point/kp/lp 软删（同一 tx，security §5 级联清单）；恢复由 T-103 统一 restore API 处理。
4. **契约无 GET /kbs/{kb_id} 详情端点**（B19）：详情页数据由 GET /kbs 列表 + GET /kbs/{id}/docs + GET /kbs/{id}/points 组合，不实现单库详情端点。
5. 错误：KB_NOT_FOUND #13 / KB_NAME_EXISTS #12 / KB_LIMIT #46（quota=20）/ CONFIRM_REQUIRED #39。

### 技术动作
1. 文件：`modules/kbs/{router,service,schema}.py`。

### 关联设计文档
- interaction-spec §4；domain-model §2 knowledge_base；constitution 二.10

### 边界
- 上传与解析在 T-032。

### 验收
- [ ] 同名建库 →409 #12；软删后同名可再建
- [ ] DELETE 缺 confirm →400 #39；带 confirm:true →204
- [ ] 级联软删断言：db 中 doc/kp/lp 的 deleted_at 非空
- [ ] 第 21 个库 →400 #46

## T-032 资料上传与解析 job

### 业务背景
用户上传资料**三源：PDF / 笔记 / 链接**（契约 §4、B14 修正），异步解析出知识点并自动接续扩写（flows §4）。

### 业务规则
1. `POST /kbs/{kb_id}/docs`（契约 §4 三源）：
   - multipart `file`：仅 PDF——扩展名+魔数双验，非 PDF→415 `UNSUPPORTED_FILE_TYPE`(#14)；>20MB→413 `FILE_TOO_LARGE`(#15)；**无 docx/txt**（B14 加戏删除）。
   - `{type:"note", content:str}`：笔记即时可用（不走 parse job，content 直接入 knowledge_doc.content，status=ready）。
   - `{type:"link", url:str}`：链接入 knowledge_doc（type=link、file_path=url），抓取正文走 parse job（抓取失败→failed + DOC_PARSE_FAILED #16）。
   - 三源均返回 202 `{doc_id:int, job_id:int}`（note 无解析 job 时 job_id 可为即时完成态，契约响应形状不变）。
2. PDF 落 `knowledge_doc` 行（domain-model §2：type=pdf、file_path=data/files/{user}/{uuid}.pdf、title=脱敏原名、status=parsing）+ 文件存 `core/filestore.py`（**非 lesson_media、非 document 表**——B4）+ `enqueue('parse_doc',{doc_id})`。
3. parse_doc job（flows §4）：pypdf 提取文本→knowledge_doc.content（截断 50k 字）→status=ready/failed；空文本/提取失败→failed + `DOC_PARSE_FAILED`(#16，PARSE_EMPTY 复用此码 B13#9)；PDF 解析完成后**自动接续** `enqueue('expand_doc',{kb_id})`（flows §4 自动扩写，T-033 实现体）。
4. 前端进度：**统一轮询 `GET /jobs/{job_id}`**（契约 §5，B1①；**删除自造 GET /kbs/{id}/docs/{docId}**——B19）；失败可在 docs 列表点重试（重建 job，幂等先清旧半截产物）。
5. docs 列表：`GET /kbs/{kb_id}/docs` → `{items:[{doc_id, type, title, status, error_code?}]}`。

### 技术动作
1. 文件：`jobs/tasks/parse_doc.py`、`modules/kbs/router`（upload+list）、`core/filestore.py`。
2. 单测：三源分支、415/413、重试幂等、note 即时可用。

### 关联设计文档
- interaction-spec §4/§5；business-flows §4；ops §3 parse_doc；security §3（仅文件名落库）

### 边界
- 扩写任务体在 T-033；不生成 lesson 内容。

### 验收
- [ ] >20MB PDF →413 #15；.exe→415 #14；正常 PDF 入队 202
- [ ] note 提交→202 且 status=ready 即时可见
- [ ] link 提交→202 走 parse job
- [ ] 空文本 PDF → doc failed + #16；parse 完成自动 enqueue expand_doc
- [ ] 进度经 GET /jobs/{job_id} 轮询（无 docs/{docId} 自造端点）

## T-033 AI 扩写任务（expand）

### 业务背景
对知识库扩写补体系：产出新 KnowledgeDoc（ai_generated）+ KnowledgePoint + LearningPoint（flows §4、契约 §4 **库级**——B2.14 修正，无 KP 级 expand 端点）。

### 业务规则
1. `POST /kbs/{kb_id}/expand`：body `{scope:"kb", focus?:str}`（契约 §4）；同库已有 pending/running expand job→409 `EXPAND_IN_PROGRESS`(#47)；202 `{job_id}`。parse_doc 完成后的自动接续（T-032 rule 3）走同一 job 类型与逻辑。
2. job 内 ai_core purpose=expand（决策点④），输入：库内 doc.content 片段（≤4000 字，USER_DATA 包裹）+ focus（可选），schema：`{docs:[{title, content}], kp_list:[{kp_title, summary, lp_list:[{lp_title, est_minutes}]}]}`。
3. 产出（同 tx）：新 knowledge_doc（type=ai_generated、status=ready）+ knowledge_point（挂该库、含摘要/顺序）+ 每 KP 下 learning_point（est_minutes∈[3,10]、status=未学）。
4. **≥1 守卫**：AI 返回 0 个 KnowledgePoint→job failed + `EXPAND_NO_POINT`(#17，**直接用此码**——B27①；error-handling §2 明确存在，删除「若有此码用之否则…」条件句），事务回滚无半截行；前端显示「内容生成失败，可重试」。
5. 失败重试：docs 列表/库页「重试」入口再次 enqueue（幂等先清本库 ai_generated 半截产物）。

### 技术动作
1. 文件：`jobs/tasks/expand_doc.py`、`ai_core/prompts/expand.txt`；expand router。

### 关联设计文档
- business-flows §4；interaction-spec §4；error-handling #17；domain-model §2

### 边界
- 不动 lesson（学域 T-041）。

### 验收
- [ ] AI 返回 0 KP → job failed + #17、事务回滚 0 行残留
- [ ] 同库重复 expand 排队中 →409 #47
- [ ] 产出 KP+LP 树挂该库、est_minutes∈[3,10]
- [ ] parse 完成自动接续 expand 与手动触发走同一逻辑

## T-034 知识点与小点查询

### 业务背景
契约 §4 查询面：知识点列表/详情供知识页与学域引用。

### 业务规则
1. `GET /kbs/{kb_id}/points`：契约 §4 → `{items:[{kp_id, title, summary, order_index, lp_count}]}`；支持通用 `limit/offset`（默认 50，B17.1）；软删过滤默认生效。
2. `GET /kbs/{kb_id}/points/{kp_id}`：契约 §4 → `{kp_id, title, summary, points:[{lp_id, title, est_minutes, status, mastery}]}`。
3. **删除契约外端点**（B2.19）：`GET /points/{id}`（kp/lp 同路径 kind 区分）与 `GET /points?status=`（全局筛选）——契约 §4/§5 无对应行；LP 详情数据由 lesson 端点（GET /points/{lp_id}/lesson，T-041）承载，全局 status 筛选需求不存在于任何已签字页面（如后续需要先补契约）。
4. 多库隔离：查询按 `user_id + kb_id` 过滤，跨库不串（AC-005-1）。

### 技术动作
1. 文件：`modules/kbs/router.py`（points 查询部分）。

### 关联设计文档
- interaction-spec §4；domain-model §2；AC-005-1

### 边界
- complete 在 T-026；不写状态迁移。

### 验收
- [ ] points 列表含 lp_count、按 order_index 排序、软删 KP 不出现
- [ ] limit=20&offset=20 分页正确（单测 45 条）
- [ ] 多库隔离：库 A 查询不返回库 B 的 KP（AC-005-1 断言，串库=0 条）

## T-035 知识页前端

### 业务背景
`/knowledge` 与 `/knowledge/:kbId` 两页（frontend §2 路由，B18）：建库、三源上传、进度、知识点树。

### 业务规则
1. 库列表页 `/knowledge`：卡片（名称/文档数/知识点数，GET /kbs）+新建弹层（同名 409 显示 KB_NAME_EXISTS 文案）+删除（confirm 二次确认→DELETE /kbs/{id}）。
2. 库详情页 `/knowledge/:kbId`：上传区三源（拖拽 **accept="application/pdf"**≤20MB、粘贴笔记 textarea、贴链接 input——frontend §3.4/B14），超限本地预检提前提示；docs 列表（GET /kbs/{id}/docs：parsing 骨架、failed 重试）；知识点列表（GET /kbs/{id}/points→展开 GET /points/{kp_id} 子 LP、状态 chip、expand 按钮 409 提示）。
3. 进度轮询：job 进度统一 GET /jobs/{job_id} 2s 轮询至终态（T-042 组件复用）。
4. 空态 EmptyState：「上传第一份资料，AI 帮你拆成知识点」。
5. 跳转学习：子 LP 点击→`/learn/{lpId}`（frontend §2）。

### 技术动作
1. 文件：`pages/KbList.vue`、`pages/KbDetail.vue`、`components/knowledge/{UploadZone,DocRow,PointTree}.vue`。

### 关联设计文档
- frontend-design §2/§3.4；interaction-spec §4

### 边界
- 不做学习内容（跳 /learn）。

### 验收
- [ ] 三源上传均成功入列表；413/415 中文提示
- [ ] expand 409 有提示不误报；重试可恢复
- [ ] 离线上传按钮禁用
- [ ] 路由为 /knowledge、/knowledge/:kbId（无 /kbs 旧路由）

## T-036 知识域异常分支与单测

### 业务背景
AC-005/006 异常面（AC 编号-内容严格按 acceptance-criteria 原文——B23.3 修正）。

### 业务规则
1. AC-005-1（多库隔离）：查询按 user_id+kb_id 隔离断言——仅展示所选库内容不串库（串库=0 条；T-034 集成测试）。
2. AC-005-2（同名库冲突）：同名建库→409 `KB_NAME_EXISTS`(#12) 断言。
3. AC-006-1（上传+扩写正常）：三源上传→parse→自动 expand→≥1 KnowledgePoint 可见（集成测试）。
4. AC-006-2（不支持格式/超限）：非 PDF→415 #14；>20MB→413 #15 文案。
5. 实现性验收（无 AC 编号，不误挂）：扩写失败可重试不重样（T-033 幂等清旧产物测试）。
6. 错误码单测（列全）：KB_NOT_FOUND #13 / KB_NAME_EXISTS #12 / KB_LIMIT #46 / UNSUPPORTED_FILE_TYPE #14 / FILE_TOO_LARGE #15 / DOC_PARSE_FAILED #16 / EXPAND_NO_POINT #17 / EXPAND_IN_PROGRESS #47 / CONFIRM_REQUIRED #39 / AI_OUTPUT_INVALID #23。
7. 文件落盘路径穿越防护：`../` 文件名清洗（security §3 兜底测试）。

### 技术动作
1. 文件：`backend/tests/test_knowledge.py`。

### 关联设计文档
- acceptance-criteria AC-005/006；security §3；error-handling §2

### 边界
- —（纯测试）。

### 验收
- [ ] 路径穿越样本被拒或改名
- [ ] 上列 10 码各≥1 断言
- [ ] AC-005-1 多库隔离、AC-005-2 同名 409 断言存在

## T-037 知识域数据完整性

### 业务背景
三表关系与软删约束固化为数据库级防线。

### 业务规则
1. 外键：learning_point.kb_id→knowledge_base、learning_point.parent_id→learning_point、**checklist_item_lp→checklist_item/learning_point**（domain-model §2 关联表，**非 plan_kp**——B4）均 ON DELETE RESTRICT（软删模型下禁止物理删级联，T-103 purge 才物理删）。
2. 断言测试：物理删 KB（直连 db）被 FK 拒绝。
3. 级联软删函数 `cascade_soft_delete(kb_id, ts)`（T-031 调用、T-103 restore 逆操作复用）单元测试覆盖三层（kb→kp→lp）。

### 技术动作
1. 文件：`core/cascade.py`；`backend/tests/test_cascade.py`。

### 关联设计文档
- domain-model §5；security §5

### 边界
- purge/restore 逻辑在 T-103。

### 验收
- [ ] FK 物理删被拒
- [ ] 三层软删/恢复幂等（重复恢复第二次 no-op）

## T-038 知识域红线自检

### 业务背景
知识域交付门禁。

### 业务规则
1. 核查：扩展名白名单非内容嗅探替代（可接受 MIME 双检但不降低白名单）；文件路径 uuid 化不落用户可控路径；AI 输入 USER_DATA 包裹；无密钥/正文入日志。
2. 脚本扩展 knowledge 段 + 测试。

### 技术动作
1. 文件：`scripts/check_constitution.py`（+段）、`test_constitution_knowledge.py`。

### 关联设计文档
- constitution 一.4/一.11、二.5/二.7

### 边界
- 全局在 T-902。

### 验收
- [ ] 0 命中；白名单不可绕过（`evil.exe.pdf` 双扩展→按最后扩展判且存 uuid 不暴露）
