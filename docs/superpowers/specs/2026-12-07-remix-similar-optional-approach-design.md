---
artifact: design
created: 2026-12-07
status: approved
depends_on:
  - docs/superpowers/specs/2026-12-03-bank-remix-design.md
amends: Spec B 路径 1（结构化题 → 相似题）
supersedes:
  - 相似题没有可抽思路时 HTTP 400「请先把解析补成思路、解答、相关知识点」
---

# 设计：复刻相似题在没有解析时仍可出

老师给旧题补了考点后要点「复刻相似题」。很多旧题解析是空的，当前会红字拦住。空解析也要能出题；有解析则仍锁考法。

**选定做法**：仍一个按钮、仍 `POST /api/question-bank/{item_id}/remix-similar`，体仍只有 `{ "count" }`。后端用现有 `extract_approach_text` 分支：抽得出思路就锁考法；抽不出就按考点、题型、年级自主出，禁止照抄原题。页面用详情上的布尔值显示这一次走哪条。

弃用：没解析就 400；两个按钮或开关；没解析改走「按此考点出题」那条路径。

本窗不改 Spec B 路径 2、3，不改补考点 / 生成考点，不写 Spec A/C。

## 老师看见什么

可用结构化题且已挂考点：数量 1–10 +「复刻相似题」（与现在相同）。

按钮下多一行灰字，只读：

- 抽得出思路：「将按解析里的思路复刻」
- 抽不出：「本题没有解析，将按考点出相似题」

没有第二按钮、没有确认框。没挂考点时仍不出现「复刻相似题」（沿用补考点规格）。

## 怎样算有思路

沿用 `extract_approach_text(explanation)`：

- 有 `【思路】` 段且去空白后非空 → 有
- 否则取解析第一段（到空行或 `【解答】` 之前），去空白后非空 → 有
- 解析空、只有空白、或抽出结果空 → 没有，走自主，**不**再 400

不要求必须同时有【解答】【相关知识点】才算有。不把整段解析当锁。

## 接口

`POST /api/question-bank/{item_id}/remix-similar` 请求体不变。前端不传「有没有解析」。

`BankItemDTO` 增加 `has_similar_approach: bool`（默认 `false`）。结构化题：`extract_approach_text` 非空则为 `true`。其它 kind 为 `false`。列表与详情同一字段。页面只用它显示灰字，不靠它禁用按钮。

校验仍同步：未通过 / kind 不符 / 缺考点 / count 越界 / 已有进行中 → 与 Spec B 相同，在入队前失败。空解析不再挡入队。

## 生成

有思路时 prompt 与现在相同：锁抽出的考法、禁止照抄、锁题型。快照 `approach_text` = 抽出的字符串。`remix_kind` 仍是 `similar_question`。

无思路时不写「考法必须是：…」。仍锁本题考点、题型、学科、年级；仍禁止照抄原题、必须换情景与数字；解析仍要朱老师三段。快照 `approach_text` 为空字符串。组 `knowledge_point_key`、题量、配图、近重复、落盘待审组，均与 Spec B 路径 1 相同。

## 错误

| 情况 | 结果 | 文案 |
|---|---|---|
| 未通过 | 409 | 只能复刻已审核的内容 |
| kind 不符 | 409 | 请从对应的题目或说明发起 |
| 缺考点 | 400 | 请先补考点再复刻 |
| 空解析 / 抽不出思路 | 入队并生成 | （无此错误） |
| 进行中 | 409 | 已有复刻进行中 |
| 近重复 | 任务 failed | 与来源题过于接近，未入库 |
| 题数不对 / 模型失败 | 任务 failed | 生成失败，未入库 |
| 超时 | 任务 failed | 生成超时，未入库 |

删除文案「请先把解析补成思路、解答、相关知识点」。

## 验收

1. 可用结构化题、已挂考点、`explanation` 空、count=3：入队成功；打桩生成则一个待审组、卷内 3 道；快照 `approach_text` 为空；`remix_kind=similar_question`；可用列表条数不变。
2. 同一题带 `【思路】先配方再开方`：快照 `approach_text` 含该句；打桩可见 extra 锁考法。
3. 详情 `has_similar_approach` 与上面两种一致；页面灰字对应切换。
4. 仍无考点：不出现按钮；POST 仍 400「请先补考点再复刻」。
5. 路径 2、3 行为与文案不变。

## 不做

- 两个按钮、开关、二次确认
- 请求体增加 mode / allow_without_approach
- 空解析改 `remix_kind` 或改走 `remix-practice`
- 把整段解析锁进 prompt
- 自动给旧题补解析
- 改治理审核页、Spec A、Spec C
