---
artifact: design
spec: A
topic: governance-intake-gate
version: "1.0"
created: 2026-12-03
status: approved-in-brainstorming
parent: docs/superpowers/specs/2026-12-03-governance-bank-policy-blueprint.md
---

# Spec A 设计：生成物流与进库门禁

蓝图：`docs/superpowers/specs/2026-12-03-governance-bank-policy-blueprint.md`（已批准）。  
本窗只做 A。不写 B（复刻）、不写 C（政策页）。B 必须引用本节冻结的组/成员模型，不得另起资产表。

## 目标

工作台只负责产。聊天落盘的考点说明、练习题、答案自动进治理待审。结构化确认写出的题目行同样进待审。题库「可用区」只出现审核通过的成员。驳回不删工作台文件。存量题目一律待审，不留旁路。

## 共享契约（遵守蓝图，不改口径）

| 约定 | 本规格落地 |
|---|---|
| 科目 | 题库/治理列表只出数理化生 |
| 年级 | 展示与筛选归一初一～初三（七/八/九年级映射与现网对齐逻辑一致） |
| 治理对象 | 考点说明、练习题、练习答案（文件 + 可渲染文本）；结构化题目行 |
| 进库门禁 | 未 `approved` 不得出现在题库可用列表；`GET /api/question-bank` 服务端强制该过滤 |
| 追溯 | 每个组、每个成员都能回到会话、原卷、考点（可空）、生成配置快照 |

## 现状缺口（实现时对照）

- 聊天产物只进 `artifacts`，不进治理。
- `structured/confirm` 与 `rebuild` 立刻写 `question_assets`，题库列表不强制 `review_status`。
- 现治理页读 `quality=pending` 的题目行，和蓝图「待审队列」不是同一条路。
- 考点说明 PDF 多为整卷一份（`knowledge_pdf`）；练习 PDF 按考点（`pdf_question` / `pdf_answer`）。

## 做法

选定：**治理组表 + 成员表**。通过后成员进入可用区投影。不把 PDF 塞进 `question_assets`，不靠考点名+时间凑组。

### 组怎么切

一次工具调用共用一个 `generation_id`（UUID），对应 **一个** `governance_groups` 行。

| 来源 `source` | 何时建组 | 成员 |
|---|---|---|
| `chat_generation` | 该次调用成功写入至少一件目标产物 | 本次实际落盘的 kind；未落盘的目标 kind 标 `missing` |
| `structured_confirm` | 该卷确认（或重建题目行）成功 | 当次每个 `question_assets` 一行；`group_id` 相同，便于「本卷全部通过」 |

聊天组 **不是**「必须三件齐才建组」。缺件仍进待审。补生成若属于 **同一次** `generation_id`（同一次工具调用里先说明后练习——少见）则挂回该组；**另一次**工具调用（老师后来说「再出这个考点的练习」）建 **新组**，不合并进旧组。

整卷考点说明与按考点练习 **默认不是同一组**：`run_knowledge_analysis` 落盘 `knowledge_pdf`（及配套 markdown）→ 一组，`knowledge_point_key` 可空；`generate_chunk_practice_pdf*` 落盘该考点练习/答案 → 另一组。只有同一调用里同时写出说明+练习+答案时才三件同组。

`questions_only` 的练习调用：组成员为练习题；答案 kind 为 `missing`。`missing` **不阻挡** 通过；通过后 `missing` 行仍不出现在可用区。

### 通过 / 驳回

| 动作 | 聊天组 | 结构化组 |
|---|---|---|
| 通过 | 组内非 `missing` 成员全部 `approved`，组 `approved` | 可单题 `approved`；「本卷全部通过」= 组内全部成员 `approved`，组 `approved` |
| 驳回 | 必填原因；非 `missing` 成员 `rejected`；组 `rejected`；磁盘文件与聊天下载保留 | 可单题驳回（原因必填）或「本卷全部驳回」；题目行仍在库中但 `rejected`，可用区不可见 |

结构化组状态：仍有 `pending_review` 成员且已有通过或驳回 → `partial`；全部 `approved` → `approved`；全部 `rejected` → `rejected`；通过与驳回并存且没有待审 → `partial`。可用区只出 `approved` 成员。聊天组不提供拆件通过：一次通过或一次驳回整组已有成员。

已通过 / 已驳回可在治理里筛选查看，**默认列表只出待审**（组状态 `pending_review` 或 `partial` 且仍有未审成员）。

不得自动免审。不得在 confirm / rebuild / 对齐保存时把 `review_status` 写成 `approved`。

## 冻结数据模型（Spec B 只许引用）

### `governance_groups`

| 字段 | 含义 |
|---|---|
| `id` | UUID |
| `source` | `chat_generation` \| `structured_confirm` |
| `status` | `pending_review` \| `partial` \| `approved` \| `rejected` |
| `conversation_id` | 会话 |
| `paper_id` | 原卷 |
| `knowledge_point_key` | 可空；聊天练习组必填（与 `Artifact.knowledge_point_key` 一致） |
| `generation_id` | 聊天：本次工具调用 UUID；结构化：可用 `paper_id + structured_version` 的稳定串 |
| `reject_reason` | 组级驳回原因，可空 |
| `config_snapshot_json` | 生成配置快照（练习参数、工具名、output_mode 等）；结构化组可存 alignment 摘要 |
| `created_at` / `updated_at` | |

唯一：`(source, generation_id)`。

### `governance_items`

| 字段 | 含义 |
|---|---|
| `id` | UUID |
| `group_id` | 所属组 |
| `kind` | 见下表 |
| `status` | `pending_review` \| `approved` \| `rejected` \| `missing` |
| `artifact_id` | 聊天成员指向 `artifacts.id`，可空 |
| `question_asset_id` | 结构化成员指向 `question_assets.id`，可空 |
| `preview_text` | 可渲染纯文本/markdown 缓存，可空；失败不影响下载 |
| `reject_reason` | 成员级驳回原因 |
| `created_at` / `updated_at` | |

`kind` 枚举（题库类型筛选同一套值）：

| `kind` | 对应现网 |
|---|---|
| `knowledge_explainer` | `knowledge_pdf` 优先，否则同次 markdown |
| `practice_questions` | `pdf_question` |
| `practice_answers` | `pdf_answer` |
| `structured_question` | `question_assets` 一行 |

约束：聊天成员必须有 `artifact_id`（`missing` 除外）；结构化成员必须有 `question_asset_id`。禁止一条成员同时绑两类主键。

`question_assets.review_status` 与对应 `governance_items.status` 同步（结构化路径）：`pending_review` / `approved` / `rejected`。存量无组时先补建组再保持 `pending_review`。

不在本规格改组织、可见性、多租户字段。

## 写入时机

### 聊天落盘

在现有 `Artifact` `session.add` 且文件已在磁盘之后、同事务提交之前：

1. 若无 `(chat_generation, generation_id)` 组则插入组，`status=pending_review`，写入追溯字段与 `config_snapshot_json`。
2. 按实际 kind 插入或更新成员（同组同 kind 更新 `artifact_id` / 路径，不新开组）。
3. 目标 kind 未写出则成员 `missing`（练习 `questions_only` → 答案 `missing`；知识分析未出练习 → 不预创建练习成员，该组只有说明）。

落盘失败（渲染抛错、未写文件）：不建组、不插成员。

`generation_id`：工具入口生成一次，写入该次所有 `Artifact.config_snapshot_json.generation_id` 与组字段。

### 结构化确认

`POST .../structured/confirm` 与 `question-assets/rebuild`：

1. 仍调用 `rebuild_question_assets_for_paper_id` 写/刷新题目行。
2. **强制** 新行与刷新行 `review_status=pending_review`（保留已 `approved`/`rejected` 的行仅当指纹未变且业务上视为同一题——实现选更简单的一条：**重建后一律回到 pending_review**，避免旁路；老师需再审。规格钉死这条）。
3. 按 `(source=structured_confirm, generation_id=paper_id + ':' + structured_version)` **原地更新**该组：换掉成员列表为当次全部题目行，组状态回到 `pending_review`。不另插第二组，以免唯一约束冲突。
4. 对齐保存可刷新科目标签，**禁止**改 `review_status`。

题库不再因「确认成功」出现新题。

### 存量

迁移：所有已有 `question_assets` 设为 `pending_review`；按 `paper_id` + 当前 `structured_version` 补 `structured_confirm` 组。已有聊天 `artifacts`（`knowledge_pdf` / `pdf_question` / `pdf_answer`）按「每个 artifact 一次伪 generation」（用 `artifact.id` 当 `generation_id`）补聊天组，进入待审。不把存量标为已审。

## API

治理（新前缀，供治理页使用；**不要**复用题库列表靠客户端传 `review=`）：

- `GET /api/governance/groups`  
  查询：`status`（默认待审：`pending_review` 与 `partial`）、`source`、`paper_id`、分页。  
  列表项含：组状态、source、卷名、考点 key/名、成员 kind+status 摘要、创建时间。
- `GET /api/governance/groups/{id}`  
  组详情 + 成员：预览文本、下载 URL（走现有产物下载，校验会话归属）、追溯（conversation / paper / kp / snapshot）。
- `POST /api/governance/groups/{id}/approve`  
  聊天组：全部非 missing → approved。结构化组：等同本卷全部通过。
- `POST /api/governance/groups/{id}/reject`  
  体：`{ "reason": string }`，`reason` 去空白后非空。
- `POST /api/governance/items/{id}/approve`  
  仅 `structured_question`。更新组状态：全过则 `approved`，否则 `partial`。
- `POST /api/governance/items/{id}/reject`  
  仅 `structured_question`。体含 `reason`。

鉴权与现网题库相同（`X-User-Id` + 默认用户）。非 admin 只能操作自己范围可见的 paper/asset（与 `_scope_filter` 同原则：own / null owner / public）。

题库：

- `GET /api/question-bank` **忽略** 客户端 `review` 查询参数，服务端固定只返回 `approved`。  
  增加 `kind`：缺省 `structured_question`；允许 `knowledge_explainer` / `practice_questions` / `practice_answers`。  
  四种 kind 都从 **已通过的 `governance_items`** 投影（结构化题再 join `question_assets` 拿题干；聊天 kind 用 `display_name` + `preview_text`）。  
- 详情 `GET /api/question-bank/{id}`：`id` 为 **governance_item id**（冻结给 Spec B 当可用资产主键）。未通过返回 404。  
- 同组跳转：详情带 `group_id` 与同组已 `approved` 的其他 item id 列表。  
- 原 `PATCH /api/question-bank/{id}`：`id` 同样是 governance_item id，服务端解析到 `question_asset_id` 再改题干/答案；仅 `kind=structured_question` 且已 `approved` 允许纠错。**不得**经 PATCH 改审核状态。治理审核只走 `/api/governance/*`。

现治理页改为打 `/api/governance/*`，不再用 `quality=pending` 的题库列表冒充待审。

## 前端

**治理**

- 默认待审组列表（聊天组与结构化组同一队列，可用 source 筛选）。
- 点开：成员预览（MathText/markdown）+ 下载原件。
- 聊天组：通过 / 驳回（驳回弹原因）。
- 结构化组：每题通过 / 驳回；顶部「本卷全部通过」「本卷全部驳回」。
- 空态：无待审组（不再写「请先确认结构化」当作唯一原因）。

**题库**

- 类型筛选四个 kind，默认结构化题目。
- 列表与详情只可能出现已通过。
- 卡片可链到同组其他已通过成员（没有则隐藏）。
- 本窗不加复刻按钮。

工作台聊天下载、产物中心行为不变（未审也可下）。

## 预览文本

| kind | 来源 |
|---|---|
| `knowledge_explainer` | 知识点 markdown / `knowledge_analysis_json` 可渲染块；失败则空，仍给 PDF 下载 |
| `practice_questions` / `practice_answers` | 若磁盘旁有练习 JSON 则抽题干/答案；否则空，仍给 PDF |
| `structured_question` | 题干 + 选项 + 答案字段 |

抽文本失败不改变审核状态、不挡通过。

## 错误与边界

- 治理接口失败：不改组/成员状态。
- 重复点击通过：幂等，已是 `approved` 则 200。
- 对 `missing` 成员单独通过：400。
- 对聊天组成员单独通过/驳回：400（只允许组级）。
- 科目非法的资产：可用区与现网一样不列出（不在四科内）。
- 不镜像政策、不爬全文（C 的事）。
- 师生文案不带堆栈与密钥。

## 测试（本规格验收）

1. 聊天写出说明或练习 PDF 后，治理待审出现对应组；题库可用区没有这些 kind。
2. 通过后，对应 kind 筛选能看到；驳回后看不到；会话里文件仍可下载。
3. `questions_only` 组可通过；答案不出现在可用区。
4. 确认结构化后题目行存在且 `pending_review`，题库默认列表无这些题；单题通过后仅该题出现；本卷全部通过后该卷题目都出现。
5. `GET /api/question-bank?review=pending_review` 仍只返回已通过（参数无效）。
6. rebuild / 对齐保存不会把题目变成 `approved`。
7. 存量迁移后旧题目不在可用区，治理能看到补建组。
8. 追溯：组详情含 conversation_id、paper_id、考点（若有）、config 快照。

## 刻意不做

- Spec B 复刻、Spec C 政策页
- 自动免审、确认即上架
- 组织/多租户重做
- 小学或非数理化生上架
- 把政策全文当题干
- 把说明 PDF 按考点拆成多组（现网仍是整卷一份说明）

## 怎样算过

对照蓝图 Spec A 四条：聊天落盘自动待审（可一组绑定）——按同一次 `generation_id` 绑定；治理可预览+下载+通过/驳回；通过后按 kind 进可用区；结构化确认纳入待审→可用，无旁路。
