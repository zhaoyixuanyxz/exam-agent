---
artifact: design
spec: C
version: "1.0"
created: 2026-12-04
updated: 2026-12-04
status: approved
blueprint: docs/superpowers/specs/2026-12-03-governance-bank-policy-blueprint.md
replaces: docs/superpowers/specs/2026-12-03-edu-policy-feed-design.md
verified: 2026-12-04
---

# Spec C 设计：外部资料源目录（组卷站 + 真题栏）

对应总蓝图 **Spec C**。本窗不写 Spec A / B，不改治理或题库资产模型。

**取代**已撤回的独立政策页（抓取官网公文 + 标题筛 + 三句提示）。老师不再自己开浏览器搜组卷站和考试院栏目；本页给出已核对的落地链接，点开新标签跳到对方站。不镜像全文、不把对方题搬进咱们题库、运行时不探测死链、不调模型。

## 目标

老师在题库旁打开「资料源」，按种类 / 学段 / 学科筛到**一行一个落地页**，一次跳到对应资料页（组卷/试卷中心，或官方考试栏目）。第一批覆盖：全国组卷/在线题库的初高中数理化生落地页；真题栏仅教育部教育考试院（高考栏目）和北京教育考试院（中考中招、高考工作、高中学考）。数量以核对得过为准，不凑「全网」条数。

## 入口与页面

- 顶栏用 **「资料源」** 替换已删除的「政策」（与题库平级）。
- 路由：`/resources`。独立于 `QuestionBankPage`。
- 页头固定说明：本页只链外面的组卷/试卷站和指定官方考试栏目；范围初高中数理化生；点开到对方网站，可能要登录或付费；资料版权与对错以对方站为准。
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

改目录必须改本 Spec 与 JSON，并重新核对该 URL。

## 冻结目录（核实于 2026-12-04）

公开页能打开、标题对得上该学段/学科栏目的才进。组卷网部分路径有反爬（JS 挑战或 405），仍收录已确认路径，并标 `needs_login: true`。打不开或不对题的不进。

### 组卷站 `zujuan`

| id | title | site_name | landing_url | stages | subjects | needs_login |
|---|---|---|---|---|---|---|
| jyeoo-junior-math | 初中数学试卷中心 | 菁优网 | `https://www.jyeoo.com/report` | junior | math | true |
| jyeoo-junior-physics | 初中物理试卷中心 | 菁优网 | `https://www.jyeoo.com/physics/report` | junior | physics | true |
| jyeoo-junior-chemistry | 初中化学试卷中心 | 菁优网 | `https://www.jyeoo.com/chemistry/report` | junior | chemistry | true |
| jyeoo-junior-biology | 初中生物试卷中心 | 菁优网 | `https://www.jyeoo.com/bio/report` | junior | biology | true |
| jyeoo-senior-math | 高中数学试卷中心 | 菁优网 | `https://www.jyeoo.com/math2/report` | senior | math | true |
| jyeoo-senior-physics | 高中物理试卷中心 | 菁优网 | `https://www.jyeoo.com/physics2/report` | senior | physics | true |
| jyeoo-senior-chemistry | 高中化学试卷中心 | 菁优网 | `https://www.jyeoo.com/chemistry2/report` | senior | chemistry | true |
| jyeoo-senior-biology | 高中生物试卷中心 | 菁优网 | `https://www.jyeoo.com/bio2/report` | senior | biology | true |
| zxxk-junior-math | 初中数学资料 | 学科网 | `https://sx.zxxk.com/m/js` | junior | math | true |
| xkw-senior-math | 高中数学组卷 | 组卷网 | `https://zujuan.xkw.com/gzsx/` | senior | math | true |
| xkw-senior-physics | 高中物理组卷 | 组卷网 | `https://zujuan.xkw.com/gzwl/` | senior | physics | true |
| 21cnjy-junior-math | 初中数学手动组卷 | 二一组卷网 | `https://zujuan.21cnjy.com/question` | junior | math | true |
| tiku-zujuan-junior | 初中组卷题库导航 | 中小学组卷题库 | `https://tiku.zujuan.com/map/chuzhong` | junior | math, physics, chemistry, biology | true |
| tiku-zujuan-senior | 高中组卷题库导航 | 中小学组卷题库 | `https://tiku.zujuan.com/map/gaozhong` | senior | math, physics, chemistry, biology | true |

未进第一批（核对失败或不是学科落地页）：学科网初中物理知识点页（`wl.zxxk.com/m/kpoints`，不是试卷中心）；组卷网 `zujuan.xkw.com/czsx/`（核对 405）；菁优 `biology/report`（404，生物用 `bio` / `bio2`）。

### 真题栏 `zhenti`

官方栏目多数**不是**分科试卷下载。仍收录，备注必须展示。

| id | title | site_name | landing_url | stages | subjects | needs_login | note |
|---|---|---|---|---|---|---|---|
| neea-gaokao | 普通高等学校招生全国统一考试 | 中国教育考试网 | `https://gaokao.neea.edu.cn/` | senior | math, physics, chemistry, biology | false | 高考官方栏目（大纲/试题评析），不是分科试卷下载 |
| bjeea-zkzz | 中考中招 | 北京教育考试院 | `https://www.bjeea.cn/html/zkzz/` | junior | math, physics, chemistry, biology | false | 北京中招政策与报名，不是试卷下载 |
| bjeea-gkgz | 高考工作 | 北京教育考试院 | `https://www.bjeea.cn/html/gkgz/index.html` | senior | math, physics, chemistry, biology | false | 北京高招工作通知，不是试卷下载 |
| bjeea-hk | 高中学业水平考试 | 北京教育考试院 | `https://www.bjeea.cn/html/hk/` | senior | math, physics, chemistry, biology | false | 北京学考报名与成绩通知，不是试卷下载 |

未进第一批：外省考试院；教育部公文检索（旧政策页三源）；北京考试院无公开的分科真题下载栏。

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
- `kind=zhenti` 只出真题栏四条；`stage=junior&subject=math` 含菁优初中数学与学科网初中数学，不含菁优高中数学。
- 未知 `kind` → `items` 空数组。
- GET 响应 JSON 不含 `body` / `html` / `exam_shift`。
- 不测对方站是否仍 200。

## 怎样算过

1. 顶栏「资料源」进入 `/resources`，无「政策」、无 `/edu-policy`。
2. 三种筛可组合；点开是本表 URL、新标签页。
3. `needs_login` 行为有提示；真题栏备注可见。
4. 题库 / 治理 / 出题链路零改动。
