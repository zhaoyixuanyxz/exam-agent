---
artifact: design
created: 2026-12-09
status: approved-in-chat
---

# 设计：登录门禁 + 治理区全文预览

老师要两件事：打开站点先登录，账号 `zhu`、密码 `20020225`，答错进不去；治理区里结构化题和聊天生成题都能拆开看全文，也能下载附件，界面不再露出英文状态/种类。

**选定做法**：前端记下「已登录」再渲染工作台（不挡 API）。治理详情每条可展开；练习题/答案预览为空时从入库时留下的 JSON 补题干（答案条再补答案）。登录页观感本窗不做，以后交给网页交付 `frontend-design-direction`。

弃用：后端鉴权；嵌 PDF 当预览；前端自己下载附件再解析。

## 老师看见什么

### 登录

- 打开任意路径，未登录只看到登录页（账号、密码、登录按钮）。
- 对：进入工作台，浏览器记住，刷新不用再输。
- 错或空提交：停在登录页，提示「账号或密码不对」。
- 不设退出。不改接口。

### 治理

- 列表仍按组筛选、点选。种类和状态只显示中文（练习题、答案、题目、考点说明；待审、已通过等），不显示 `practice_questions`、`pending_review`。
- 点开一组后，组内每一条（结构化题目、练习题、答案、考点说明）都是可展开卡片：收起时只看种类和状态；展开后公式渲染全文预览，有附件则「下载附件」。
- 没有任何可抽文本时，展开处写「暂无文本预览」，下载仍可用。
- 通过/驳回本组、结构化单条通过/驳回，语义不变。

## 改哪里

### 登录（只前端）

- 新页：账号密码表单。核对写死的 `zhu` / `20020225`。成功后 `localStorage` 记已登录（不存密码）。
- `App.tsx`：未登录只渲染登录页，已登录才渲染现有 `WorkspaceShell`。
- 样式本窗占位即可（清晰能用），不走视觉精修。

### 治理预览（前后端）

- `governance_query._effective_preview`：`practice_questions` / `practice_answers` 在 `preview_text` 为空时，用 `preview_from_practice_json`（答案条 `answers=True`）。JSON 只从该组 `config_snapshot_json.practice_payload` 读取（保留键，不覆盖练习配置其它字段）。没有该键则预览仍为空。结构化题、考点说明维持现有回退（题干/选项/答案；知识点 JSON）。
- 聊天 `governance_intake`：有 `practice_payload` 时既写各条 `preview_text`，也把它合并进组快照的 `practice_payload` 键。本窗不回填「入库时从未带过 JSON」的历史行。
- `GovernancePage`：详情每条可展开；预览用现有 `MathText`；下载链接保留。列表与详情的种类/状态一律走已有中文映射，未知名显示原值但优先映射。

## 接口

- 不新增登录 API。不要求治理新 path。
- `GET /api/governance/groups` 与 `GET /api/governance/groups/{id}` 的 `preview_text`：练习题含题干，答案条含题干+答案（有 JSON 时）。响应字段名不变。

## 出错

- 登录失败：中文提示，不进入壳层。
- 预览抽取失败或没有 JSON：该项「暂无文本预览」，页面不崩；有 `download_url` 仍给下载。
- 清掉该 `localStorage` 键后须重新登录。

## 验收

1. 未登录打不开工作台/治理；错密码进不去；对密码后刷新仍在站内。
2. 治理组内结构化题、练习题、答案、考点说明均可展开看预览（有文本时）且可下载（有附件时）。
3. 界面不出现 `pending_review`、`practice_questions`、`practice_answers`、`structured_question` 作为老师可见标签。
4. 聊天生成且入库时带了练习 JSON 的组，即使库里 `preview_text` 曾为空，GET 详情也能看到题干。
5. 通过/驳回行为与本窗前相同。

## 测试

- 前端：登录对/错/记住；治理卡片展开；中文标签。
- 后端：练习 JSON 快照存在时，空 `preview_text` 的练习题/答案项仍能补出预览；无 JSON 则空字符串。

## 不做

- 不挡 `/api/*`。不加注册、退出、多用户。
- 不精修登录页视觉（网页交付另窗）。
- 不把 PDF 嵌进治理页当预览。
- 不改题库页、不改审核状态机。
