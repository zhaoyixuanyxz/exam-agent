---
artifact: design
spec: B
version: "1.1"
created: 2026-12-03
status: approved
blueprint: docs/superpowers/specs/2026-12-03-governance-bank-policy-blueprint.md
depends_on: docs/superpowers/specs/2026-12-03-governance-intake-gate-design.md
---

# Spec B 设计：题库复刻（相似题 / 按说明出卷 / 单考点再出卷）

对应总蓝图 **Spec B**。资产模型只引用 Spec A（`2026-12-03-governance-intake-gate-design.md`）。本窗不改 A、不写 C。

**选定做法**：题库可用详情上的短接口；复用工作台 `generate_practice_set` 与朱老师风格（`teacher_style`）。落盘走 Spec A 的聊天产物路径：写出练习 PDF + 答案 PDF 后，由 A 的落盘钩子建 `source=chat_generation` 待审组。不新开聊天会话给老师看，不把复刻行直接标成可用，不加资产列。

弃用：题库里塞一条工作台消息；复刻直写可用区；把「几道题」拆成几条 `structured_question`；按考点拆成多份练习卷来冒充「整份说明出的新卷」。

## 引用 Spec A（不另起）

| A 已冻结 | B 怎么用 |
|---|---|
| 可用区主键 | `governance_items.id`。本规格的 `{item_id}` 都是它。未 `approved` 的 id：详情 404，复刻 409 |
| `kind` | `structured_question` / `knowledge_explainer` / `practice_questions` / `practice_answers` |
| 组 | `governance_groups`，`source` 仍是 `chat_generation`。一次复刻任务一个新 `generation_id` |
| 练习落盘形态 | 一组两个成员：`practice_questions` + `practice_answers`。题在卷内，不是一组里 N 条题目行 |
| 追溯 | 组上的 `conversation_id`、`paper_id`、`knowledge_point_key`、`config_snapshot_json`。思路只进快照 |
| 门禁 | `GET /api/question-bank` 只出 `approved`。复刻成功时可用列表条数不变 |

科目只数理化生；年级跟来源（初一～初三归一，口径在 A）。复刻不改科目、年级。

**相对 A 的一条放行（不新表）**：A 写「聊天练习组 `knowledge_point_key` 必填」。只对 `remix_kind=explainer_paper` 放行空 key——这一份卷盖住说明上的全部考点，有序列表只在 `config_snapshot_json.knowledge_point_keys`。其余复刻路径仍必填单个 key。A 的实现必须认这条，否则本路径组建不起来。

## 目标

三件事，三个按钮，互不替代：

1. 点一道已审可用的结构化旧题 → 1–10 道相似题，考点与出题思路不变，题面换掉，收成 **一份** 练习卷 + 答案卷。
2. 点一份已审可用的整份考点说明 → **一份** 新卷。说明里有几个考点，新卷就有几道新题，一对一。题面换掉，考点集合不变。老师不填题量。
3. 点一份已审可用、且已经按单个考点拆开的练习卷 → 只重出这一个考点，题量 1–10 自定。

产物进治理待审。老师在治理里通过后才进可用区。

## 入口

都在 Spec A 可用详情上。未通过、驳回、废弃不显示按钮；接口 409，不生成。

### 1. 结构化题 → 相似题

- 仅 `kind=structured_question`。按钮「复刻相似题」。
- 参数：数量，整数 1–10，默认 3。
- 继承且本页不能改：标准考点、题型、学科、年级、难度。
- **出题思路**：从该题 `explanation`（或 A 预览里的解析）取 `【思路】` 段；没有小标题则取第一段（到空行或 `【解答】` 之前）。写入快照 `approach_text`。抽不出 → 400，提示把解析补成「思路 / 解答 / 相关知识点」。不加表列。
- 配图：来源题干或选项含「如图」类字样，或 A 标明该题有图 → 新题重新配图，禁止复制原图。否则不出图。本按钮没有配图开关。
- Prompt：锁 `approach_text` 与考点；换情景、数据和表述；禁止只改数字的同构题。解析仍是朱老师三段。风格用现成 `teacher_style`，复刻时不重读题型 docx。
- 落盘：同一考点的一份练习卷（内含恰好 `count` 道）+ 一份答案卷。组 `knowledge_point_key` = 该题考点。

### 2. 整份考点说明 → 一份新卷

- 仅 `kind=knowledge_explainer`。按钮「按说明出一份新卷」。
- 考点列表：来源组 `paper_id` 上的 `knowledge_analysis_json`，与这份说明同源。按出现顺序、以标准 key 去重。N = 去重后的个数。页面只读展示「将生成 N 道，每个考点一道」。N=0 → 按钮不可用，接口 400「请先补考点」。
- 题数锁定为 N。请求里若带 `count` → 400。不沿用工作台 1–60，也不让老师改成「一共 5 题」或「每考点 5 题」。
- 可调参数：难度（较易 / 中等 / 较难，默认中等）、是否配图（`include_figures`，默认开）。不开「沿用原卷插图」。
- 每道新题对应列表中的一个考点，顺序与列表一致。不锁某一道旧题的【思路】；锁的是考点集合。题型按工作台默认搭配，不在此页多选。
- 实现可以按考点各生成 1 道再合成一份练习卷和一份答案卷。老师和治理只看到 **一份** 练习 + **一份** 答案，一个待审组。`knowledge_point_key` 为空，快照带有序 `knowledge_point_keys`。
- 不是再出一份考点说明，也不是 N 个待审组。

### 3. 单考点练习卷 → 自定义题量

- 仅 `kind=practice_questions`，且其组 `knowledge_point_key` 非空。按钮「按此考点出题」。
- 参数：数量 1–10，默认 5；难度默认中等；配图默认开。只出这一个考点。
- 组 `knowledge_point_key` 为空的练习卷（例如路径 2 通过后的那份）**没有**这个按钮：它不是单考点卷。要重出整卷，回到对应的考点说明再点路径 2。
- 落盘：一份新练习卷 + 答案卷，组 key 为这一个考点。

`practice_answers` 详情不提供复刻按钮。要操作就打开同组的练习卷。

## 相似题通过之后

3 道相似题在同一份练习卷里，不是 3 条可用题目。通过后可用区多的是这份 `practice_questions`（和同组答案），不能对卷内某一道再点「复刻相似题」。要再出这个考点，用路径 3。本窗不把聊天练习拆回 `question_assets`。

## 架构

```mermaid
flowchart TD
  UI[可用详情] -->|POST remix| API[短接口]
  API -->|kind / 可用 / 考点 / 思路 / 并发| GATE{通过?}
  GATE -->|否| ERR[400 或 409]
  GATE -->|是| JOB[任务 running]
  JOB --> KERNEL[generate_practice_set]
  KERNEL --> ONE[合成一份练习 PDF 和一份答案 PDF]
  ONE --> DUP{近重复或题数不对?}
  DUP -->|是或生成失败| FAIL[failed 零入库]
  DUP -->|否| A[A 的聊天落盘钩子]
  A --> GOV[一个 chat_generation 待审组]
  GOV -.->|通过后| BANK[可用区]
```

提交后立刻返回 `job_id`。详情短轮询。成功跳治理该组，不跳可用库。

## 接口

`POST /api/question-bank/{item_id}/remix-similar`  
仅结构化题。体：`{ "count": 3 }`。`count` 不在 1–10 → 400。

`POST /api/question-bank/{item_id}/remix-explainer-paper`  
仅考点说明。体：`{ "difficulty": "medium", "include_figures": true }`。出现 `count` → 400。

`POST /api/question-bank/{item_id}/remix-practice`  
仅单考点练习卷。体：`{ "count": 5, "difficulty": "medium", "include_figures": true }`。

kind 与路径不符 → 409。立刻返回 `{ "job_id": "...", "status": "running" }`。

`GET /api/question-bank/remix-jobs/{job_id}`：`running` | `succeeded` | `failed`。成功带 A 的 `governance_group_id`。失败带老师可见 `message`，不含题干草稿、堆栈、密钥。

谁能看这件可用货，谁就能点。与 A 的题库详情同一套范围。

## 快照（写入 A 的 `config_snapshot_json`）

| 键 | 相似题 | 整份说明出卷 | 单考点再出卷 |
|---|---|---|---|
| `remix_kind` | `similar_question` | `explainer_paper` | `knowledge_practice` |
| `source_item_id` | 来源 item id | 同左 | 同左 |
| `source_kind` | `structured_question` | `knowledge_explainer` | `practice_questions` |
| `approach_text` | 抽出的【思路】 | 空 | 空 |
| `knowledge_point_keys` | 一个 | 说明上的有序列表 | 一个 |
| `count` | 请求数 | 等于列表长度 N | 请求数 |
| `difficulty` | 来源题 | 请求档 | 请求档 |
| `qtype` | 来源题型 | 未限定 | 未限定 |
| `include_figures` | 按来源有没有图算出 | 请求值 | 请求值 |
| `subject_label` / `grade_label` | 继承 | 继承 | 继承 |

组的 `paper_id`、`conversation_id` 用来源组。新 `generation_id` 写入本次 artifact 快照，A 用它建组。`source_item_id` 只记直接来源。

## 成败

路径 1、3：练习卷内恰好 `count` 道，每道有题干、答案、朱老师三段解析。路径 1 题型与来源一致。

路径 2：练习卷内恰好 N 道，顺序与考点列表一致，每道能对上列表中的一个考点，且不缺考点。少一道、多一道、或合成失败 → 整份失败。

近重复（送治理前）：

1. 新题 `content_fingerprint` 与比对照相同 → 整份失败。
2. 题干去空白、全角数字转半角后，序列相似度 ≥ 0.8 → 整份失败。
3. 新卷内部两道指纹相同或题干相似度 ≥ 0.8 → 整份失败。

比对照：路径 1 对来源题干。路径 2 对同卷、同一考点上已有的结构化题干（没有题干则只做卷内互比）。路径 3 能从练习预览抽到来源题干就比；抽不到则只做卷内互比。

失败文案：「与来源题过于接近，未入库」。不把废稿给老师改。

任一失败（含模型中途断开、题数不对）零入库：不留半份 PDF，不建组。超时 10 分钟仍 `running` → `failed`，「生成超时，未入库」，零入库。

## 并发

同一 `item_id` 已有 `running` → 409，「已有复刻进行中」。结束后才能再点。不同来源互不影响。

## 一次成功的「整份说明出卷」

1. 老师打开可用考点说明。页面算出 N=10，选难度和配图，点出卷。
2. 接口确认 item 已通过、kind 对、N≥1、没有进行中的任务。
3. 按 10 个考点各出 1 道新题，合成一份练习卷和一份答案卷。
4. 近重复和题数检查通过。
5. 文件落在来源卷上，A 的钩子建一个 `chat_generation` 组：练习 + 答案，key 为空，快照里是这 10 个考点。
6. 任务成功，页跳该组。可用区这时还没有这份新卷。

## 错误

| 情况 | 结果 | 文案 |
|---|---|---|
| 未通过 | 409 | 只能复刻已审核的内容 |
| kind 与路径不符 | 409 | 请从对应的题目或说明发起 |
| 缺考点 / N=0 | 400 | 请先补考点再复刻 |
| 相似题没有【思路】 | 400 | 请先把解析补成思路、解答、相关知识点 |
| 说明出卷却带了 count | 400 | 题数由考点个数决定，不能手改 |
| 单考点卷 key 为空 | 409 | 这份卷包含多个考点，请从考点说明整卷重出 |
| 进行中 | 409 | 已有复刻进行中 |
| 近重复 | 任务 failed | 与来源题过于接近，未入库 |
| 题数不是 N 或 count | 任务 failed | 生成失败，未入库 |
| 超时 / 模型失败 | 任务 failed | 生成超时，未入库 / 生成失败，未入库 |

## 测试

- 可用结构化题、count=3：一个待审组，练习卷内 3 道；可用列表条数不变。pending 来源 409，零入库。无【思路】400。打桩成近重复则 failed，待审不增。
- 说明含 10 个考点：一份练习卷恰好 10 道，快照 keys 长度 10，组 `knowledge_point_key` 为空；请求带 count 则 400。打桩少一道则零入库。
- 单考点练习卷 count=2、hard、include_figures=false：新组 key 为该考点，卷内 2 道，快照三键正确。不产生新的考点说明。
- 路径 2 通过后的多考点练习卷调用 `remix-practice`：409。
- 同一 item 第二次 running：409。
- `GET /api/question-bank` 在任务成功、治理未通过前不出现新卷。

## 刻意不做

- 出题思路列、新 `source`、新 kind、新资产表。
- 复刻时重读 `docs/training_parsed/` 或原始题型 docx。
- 只要题不要答案；相似题上的难度开关；说明出卷的题量开关；沿用原卷插图；工作台 1–60。
- 把一份说明拆成 N 个待审组，或合成第三种「跨考点总卷」kind（路径 2 仍是 A 的练习卷 + 答案卷）。
- 把新练习拆成可再点「复刻相似题」的结构化行。
- 自动免审；改 A 的审核页；Spec C。
