---
artifact: design
created: 2026-12-07
status: approved
depends_on:
  - docs/superpowers/specs/2026-12-03-bank-remix-design.md
  - docs/superpowers/specs/2026-12-07-remix-similar-optional-approach-design.md
amends: Spec B 落盘与成功后跳转
supersedes:
  - 复刻成功建 source=chat_generation 待审组
  - 成功后跳治理该组
  - RemixJobDTO 成功必须带 governance_group_id
---

# 设计：复刻结果留在题库详情，不进治理

老师在可用区点复刻，产物现在和聊天工作台一样进治理待审，分不清来源。复刻应留在**当前这条**详情上：能看见题干、下载两份 PDF、重新生成。治理只处理工作台交来的东西。

**选定做法**：三种复刻 POST 与生成内核不变。成功后仍写练习 PDF 和答案 PDF，**不**调用建聊天待审组。把题干、答案、两个下载记在这次任务的成功结果上。同一来源题只认最新一次成功。详情 `GET` 带 `latest_remix`。页面画在「去治理」下面。

弃用：复刻进治理再通过才看得见；治理里藏复刻组；为复刻新建一张业务大表；复刻直接变成第二条可用题。

本窗不改 Spec A 工作台落盘，不写 Spec C，不改补考点 / 生成考点。无解析仍可复刻相似题的规则保持。

## 老师看见什么

可用详情上，三种按钮（复刻相似题 / 按说明出一份新卷 / 按此考点出题）位置与参数不变。

点下去：不跳治理。进行中仍显示「复刻进行中…」。失败红字在按钮旁；**已有的**本次复刻块先不动。

成功后，「去治理」链接**下面**出现「本次复刻」：

- 每道题的题干（及选项）直接列出
- 答案默认收起，点该题才展开（`answer_outline`）
- 「下载练习」「下载答案」
- 「重新生成」：用**当前**表单上的数量/难度/配图再入队；成功后整块换成新结果

没有成功过则不出现该块（只有按钮和「去治理」）。

「去治理」仍进入治理。治理列表**不出现**本次及以后的题库复刻产物。老师不能把复刻在治理里点「通过本组」变成另一条可用题。

可用列表条数在复刻成功后不变。

## 数据

三种 `POST /api/question-bank/{item_id}/remix-*` 与入队、并发（同一 item 已有 `running` → 409）不变。

成功路径：

1. 仍 `generate_practice_set`、近重复检查、渲染两份 PDF。
2. **不** `record_chat_generation` / 不新建 `governance_groups` 待审行、不新建 pending `governance_items`。
3. 文件落在来源卷导出目录。下载 URL 记在该 `remix_jobs` 成功结果上（实现可用现有 artifact 下载助手，但 artifact **不得**挂进待审组）。
4. 任务 `succeeded`。结果含：`remix_kind`、有序题目（题干、选项、题型、答案正文）、练习下载、答案下载。`governance_group_id` 为 `null`。
5. 同一 `source_item_id` 只展示**最新** `succeeded` 任务。新一次成功后，详情改指新任务；旧 PDF 可删。

`GET /api/question-bank/{item_id}`（及列表同一 DTO 形状）增加：

```
latest_remix: null | {
  job_id, remix_kind,
  questions: [{ qtype, stem, options, answer_outline }],
  practice_download_url, answer_download_url
}
```

没有成功任务则为 `null`。`failed` / `running` 不覆盖已有 `latest_remix`。

轮询 `GET .../remix-jobs/{job_id}`：成功后前端刷新本条详情，**不**按 `governance_group_id` 跳治理。

## 错误

| 情况 | 结果 | 文案 / 表现 |
|---|---|---|
| 入队前校验失败 | 与现 Spec B / 无解析可复刻 相同 | 相同 |
| 近重复 / 题数不对 / 模型失败 / 超时 | 任务 failed，零入库（无新组、不改 latest_remix） | 现有 failed 文案 |
| 进行中再点 | 409 | 已有复刻进行中 |
| 下载时文件已不在 | 404 | 人话：文件不在了，请重新生成 |

## 验收

1. 可用结构化题复刻相似题 count=3 打桩成功：治理待审组数量不增；详情 `latest_remix.questions` 长度为 3，两下载非空；可用 `total` 不变；打开治理看不到这一次。
2. 同一题再成功一次：详情只显示新题干；旧题干不再出现。
3. 第二次生成失败：详情仍是第一次的 `latest_remix`；无新组。
4. 按说明出卷、按此考点出题：同样不进治理，详情挂在**各自来源 item** 下。
5. 工作台聊天练习落盘：治理仍出现待审组（回归）。
6. 页面：题干可见、答案默认不可见、有重新生成、成功不跳治理。

## 不做

- 复刻通过后写入可用区第二条
- 复刻历史列表（只留最新）
- 治理筛选「题库复刻」
- 批量清理**已经**进治理的旧复刻组（这期不管）
- 新业务大表
- 改工作台聊天产物路径
- Spec C
