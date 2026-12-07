---
artifact: design
spec: C
version: "1.2"
created: 2026-12-04
updated: 2026-12-07
status: approved
blueprint: docs/superpowers/specs/2026-12-03-governance-bank-policy-blueprint.md
replaces: docs/superpowers/specs/2026-12-03-edu-policy-feed-design.md
verified: 2026-12-07
---

# Spec C 设计：外部资料源目录（组卷站 + 真题栏）

对应总蓝图 **Spec C**。本窗不写 Spec A / B，不改治理或题库资产模型。

**取代**已撤回的独立政策页（抓取官网公文 + 标题筛 + 三句提示）。老师不再自己开浏览器搜组卷站和考试院栏目；本页给出已核对的落地链接，点开新标签跳到对方站。不镜像全文、不把对方题搬进咱们题库、运行时不探测死链、不调模型。

## 目标

老师在题库旁打开「资料源」，按种类 / 学段 / 学科筛到**一行一个落地页**，一次跳到对应资料页（组卷/试卷中心，或真题栏目）。覆盖：全国组卷/在线题库的初高中数理化生落地页；真题栏为教育部考试院、北京考试院，以及已核对、每年更新且不拦浏览器的试题列表（教育在线试题中心、万方高考真卷分类、考试卷网中高考列表）。仍不收录外省考试院官网。数量以核对得过为准，不凑「全网」条数。

## 入口与页面

- 顶栏用 **「资料源」** 替换已删除的「政策」（与题库平级）。
- 路由：`/resources`。独立于 `QuestionBankPage`。
- 页头固定说明：本页只链外面的组卷/试卷站和真题栏目；范围初高中数理化生；点开到对方网站，可能要登录或付费；资料版权与对错以对方站为准。目录每年核对一次，只收近一年能稳定打开的栏目。
- 筛选项（可组合，均可不选 = 全量）：
  - 种类：`zujuan`（组卷站）| `zhenti`（真题栏）
  - 学段：`junior`（初中）| `senior`（高中）
  - 学科：`math` | `physics` | `chemistry` | `biology`
- 每一行：显示名、站点名、学段、学科、若 `needs_login` 则提示「打开后可能要登录」、备注（可选）、`打开`（`target=_blank` `rel=noopener noreferrer`）。标题与按钮同一 `landing_url`。
- 不展示对方站正文、题干、iframe、附件。
- 筛完没有行：文案「没有匹配的入口」，不要用政策页的「近一年暂无」。
- 页面内不得 POST、不得刷新抓取、不得探测 URL 是否 200。

## 目录字段

仓库冻一份 JSON（实现读后端，接口过滤）。一行：

| 字段 | 含义 |
|---|---|
| `id` | 稳定短 id，改 URL 可保留 id |
| `kind` | `zujuan` \| `zhenti` |
| `title` | 老师看到的落地页名 |
| `site_name` | 站点名 |
| `landing_url` | https 落地页，不是纯首页（除非该站首页已是学科组卷台） |
| `stages` | `junior` / `senior` 子集 |
| `subjects` | `math` / `physics` / `chemistry` / `biology` 子集 |
| `needs_login` | 打开后可能要登录或会员 |
| `note` | 可选。真题栏若不是试卷下载必须写明 |

改目录必须改本 Spec 与 JSON，并重新核对该 URL。**每年核一次**（下次不晚于 2027-12）：浏览器能打开栏目、标题对学段学科、页面有近一年资料；WAF 405 / JS 挑战进不了正文的整站丢弃。运行时仍不探测死链。

## 冻结目录（核实于 2026-12-07，v1.2）

老师浏览器能进栏目正文才进。学科网 / 菁优 / 组卷网 / 二一 / tiku.zujuan 已因 405 或登录墙丢弃，不换回。

### 组卷站 `zujuan`

| id | title | site_name | landing_url | stages | subjects | needs_login |
|---|---|---|---|---|---|---|
| shijuan-junior-math | 初中数学真题题库 | 新试卷网 | `https://www.shijuan.xin/subject/cz-math.html` | junior | math | false |
| shijuan-junior-physics | 初中物理真题题库 | 新试卷网 | `https://www.shijuan.xin/subject/cz-physics.html` | junior | physics | false |
| shijuan-junior-chemistry | 初中化学真题题库 | 新试卷网 | `https://www.shijuan.xin/subject/cz-chem.html` | junior | chemistry | false |
| shijuan-junior-biology | 初中生物真题题库 | 新试卷网 | `https://www.shijuan.xin/subject/cz-biology.html` | junior | biology | false |
| shijuan-senior-math | 高中数学真题题库 | 新试卷网 | `https://www.shijuan.xin/subject/gz-math.html` | senior | math | false |
| shijuan-senior-physics | 高中物理真题题库 | 新试卷网 | `https://www.shijuan.xin/subject/gz-physics.html` | senior | physics | false |
| shijuan-senior-chemistry | 高中化学真题题库 | 新试卷网 | `https://www.shijuan.xin/subject/gz-chem.html` | senior | chemistry | false |
| shijuan-senior-biology | 高中生物真题题库 | 新试卷网 | `https://www.shijuan.xin/subject/gz-biology.html` | senior | biology | false |
| wanfang-exam-2025 | 2025学年中小学试卷导航 | 万方中小学数字图书馆 | `https://edu.wanfangdata.com.cn/ExamPaper?Year=2025` | junior, senior | math, physics, chemistry, biology | true |
| smartedu-basic | 国家中小学智慧教育平台 | 国家中小学智慧教育平台 | `https://basic.smartedu.cn/` | junior, senior | math, physics, chemistry, biology | true |

未进 / 已丢弃：菁优、学科网、组卷网、二一组卷、tiku.zujuan（WAF 或登录墙）；组卷网 `czsx/`（405）。万方次年把 `Year=` 改成新学年。

### 真题栏 `zhenti`

官方栏目多数**不是**分科试卷下载。仍收录，备注必须展示。

| id | title | site_name | landing_url | stages | subjects | needs_login | note |
|---|---|---|---|---|---|---|---|
| neea-gaokao | 普通高等学校招生全国统一考试 | 中国教育考试网 | `https://gaokao.neea.edu.cn/` | senior | math, physics, chemistry, biology | false | 高考官方栏目（大纲/试题评析），不是分科试卷下载 |
| bjeea-zkzz | 中考中招 | 北京教育考试院 | `https://www.bjeea.cn/html/zkzz/` | junior | math, physics, chemistry, biology | false | 北京中招政策与报名，不是试卷下载 |
| bjeea-gkgz | 高考工作 | 北京教育考试院 | `https://www.bjeea.cn/html/gkgz/index.html` | senior | math, physics, chemistry, biology | false | 北京高招工作通知，不是试卷下载 |
| bjeea-hk | 高中学业水平考试 | 北京教育考试院 | `https://www.bjeea.cn/html/hk/` | senior | math, physics, chemistry, biology | false | 北京学考报名与成绩通知，不是试卷下载 |
| eol-gaokao-shiti | 高考试题中心 | 中国教育在线·掌上高考 | `https://gaokao.eol.cn/shiti/` | senior | math, physics, chemistry, biology | false | 每年高考后更新各省试题栏目；不是教育部官网下载 |
| wanfang-gaokao-zhenti | 高考真卷分类 | 万方中小学数字图书馆 | `https://edu.wanfangdata.com.cn/ExamPaper?Classify=高考真卷` | senior | math, physics, chemistry, biology | true | 2025 高考真卷列表；下载可能要登录。栏目名固定，不必改 Year |
| kaosj-papers | 中高考试卷真题列表 | 考试卷网 | `https://kaosj.com/papers/` | junior, senior | math, physics, chemistry, biology | false | 按年份地区科目列中高考真题；附件下载以对方站为准 |

未进：外省考试院官网；教育部公文检索（旧政策页三源）；学科试卷网 xksj.org（本窗未选更宽范围）；101 教育云 / 豆丁 / gaokaohub。

## 过滤规则

老师选中的每个筛选项，该行必须命中：

- `kind`：等于所选。
- `stage`：`stages` 含所选。
- `subject`：`subjects` 含所选。

多值行（导航页、官方栏目）在对应学段/学科筛下都会出现。比较时大小写不敏感；未知 query 值当无匹配（空列表），不要 500。

## HTTP

- `GET /api/resource-directory`  
  Query 均可选：`kind`、`stage`、`subject`。  
  响应：`{ "items": [ { id, kind, title, site_name, landing_url, stages, subjects, needs_login, note } ] }`  
  `items` 已过滤。不含 HTML、题干、抓取状态、刷新时间。
- 无 POST、无环境开关、无 lifespan 定时任务。
- 不按用户过滤。

## 刻意不做

- 运行时请求对方站或探测死链
- 镜像 / 爬取试题进库
- 老师投稿或后台改链（改目录走仓库）
- 小学、非数理化生、外省考试院
- 把资料源结果送进治理或复刻
- 出题时自动注入这些外链当约束（可另开窗）

## 测试

- 冻目录条数与 id 与本表一致；每条 `landing_url` 为 https。
- `kind=zhenti` 只出真题栏七条（考试院四条 + 教育在线 + 万方高考真卷 + 考试卷网）；`stage=junior&subject=math` 含新试卷网初中数学、万方 2025 导航、考试卷网，不含新试卷网高中数学、教育在线、万方高考真卷。
- 未知 `kind` → `items` 空数组。
- GET 响应 JSON 不含 `body` / `html` / `exam_shift`。
- 不测对方站是否仍 200。

## 怎样算过

1. 顶栏「资料源」进入 `/resources`，无「政策」、无 `/edu-policy`。
2. 三种筛可组合；点开是本表 URL、新标签页；无学科网/菁优/组卷网落地页。
3. `needs_login` 行为有提示；真题栏备注可见。
4. 题库 / 治理 / 出题链路零改动。
