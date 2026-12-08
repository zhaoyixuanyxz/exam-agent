# 外部资料源目录 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 题库旁增加只读「资料源」页：冻 JSON 外链目录，GET 按 kind/学段/学科过滤，一行一个落地页新标签打开；不镜像、不探测、不调模型。

**Architecture:** `resource_directory.json` 为唯一数据源。服务层加载并按筛选项交集过滤（大小写不敏感；未知值返回空列表）。HTTP 仅 GET。前端 `/resources` 三筛 + 外链。顺手卸掉残留政策页（`/edu-policy`、EduPolicy 表/DTO）。不改治理、题库、出题图。

**Tech Stack:** Python 3.11、FastAPI、Pydantic、pytest、React 18、TypeScript。无 httpx、无 lifespan 定时、无 DeepSeek。

**Spec:** `docs/superpowers/specs/2026-12-04-external-resource-directory-design.md`

---

## File map

- Create: `backend/app/data/resource_directory.json` — 冻目录 18 条。
- Create: `backend/app/services/resource_directory.py` — 加载 JSON + `filter_items`。
- Create: `backend/app/api/resource_directory.py` — `GET /api/resource-directory`。
- Create: `backend/tests/test_resource_directory_catalog.py`
- Create: `backend/tests/test_resource_directory_filter.py`
- Create: `backend/tests/test_resource_directory_api.py`
- Create: `frontend/src/pages/ResourceDirectoryPage.tsx`
- Create: `frontend/src/constants/resourceDirectoryCopy.ts`
- Create: `frontend/src/constants/resourceDirectoryCopy.test.ts`
- Modify: `backend/app/models/schemas.py` — 加 ResourceDirectory DTO；删 `EduPolicy*` DTO。
- Modify: `backend/app/main.py` — `include_router` 资料源；不要 edu-policy。
- Modify: `frontend/src/layout/WorkspaceShell.tsx` — 顶栏「资料源」+ `/resources`。
- Modify: `frontend/src/pages/UserGuidePage.tsx` — 政策 FAQ 换成资料源一句。
- Delete: `backend/app/api/edu_policy.py`、`backend/app/services/edu_policy_*.py`、`backend/tests/test_edu_policy_*.py`、`frontend/src/pages/EduPolicyPage.tsx`、`frontend/src/constants/eduPolicyCopy.ts`、`frontend/src/constants/eduPolicyCopy.test.ts`。
- Modify if still present: `backend/app/db/models.py`、`migrate.py`、`init_db.py`、`config.py` — 去掉 EduPolicy 表/开关/调度。
- Do not modify: governance routers、question bank、agent graph。
- Do not add: POST、死链探测、第四真题源、小学、非数理化生。

Windows：`cd backend` 后 `python -m pytest tests/test_resource_directory_*.py -v`。前端：`cd frontend` 后 `npx tsx --test src/constants/resourceDirectoryCopy.test.ts`。

---

### Task 1: 卸掉残留政策模块

**Files:**
- Delete: `backend/app/api/edu_policy.py`
- Delete: `backend/app/services/edu_policy_sources.py`
- Delete: `backend/app/services/edu_policy_filter.py`
- Delete: `backend/app/services/edu_policy_parse.py`
- Delete: `backend/app/services/edu_policy_hints.py`
- Delete: `backend/app/services/edu_policy_refresh.py`
- Delete: `backend/app/services/edu_policy_schedule.py`
- Delete: `backend/tests/test_edu_policy_api.py`
- Delete: `backend/tests/test_edu_policy_filter.py`
- Delete: `backend/tests/test_edu_policy_hints.py`
- Delete: `backend/tests/test_edu_policy_models.py`
- Delete: `backend/tests/test_edu_policy_parse.py`
- Delete: `backend/tests/test_edu_policy_refresh.py`
- Delete: `backend/tests/test_edu_policy_schedule.py`
- Delete: `backend/tests/test_edu_policy_sources.py`
- Delete: `frontend/src/pages/EduPolicyPage.tsx`
- Delete: `frontend/src/constants/eduPolicyCopy.ts`
- Delete: `frontend/src/constants/eduPolicyCopy.test.ts`
- Modify: `backend/app/models/schemas.py` — 删除 `EduPolicyItemDTO`、`EduPolicySourceDTO`、`EduPolicyListResponse`。
- Modify: `backend/app/main.py` — 不得 `include_router` edu-policy。
- Modify: `backend/app/db/models.py`、`migrate.py`、`init_db.py`、`config.py` — 若仍有 `EduPolicyItem` / `EDU_POLICY_REFRESH` / 调度，整段删除。SQLite 已建表可留空表，不要再 create。

- [ ] **Step 1: Write the failing test**

Create `backend/tests/test_resource_directory_api.py` with only this for now (file grows in Task 4):

```python
import importlib

import pytest
from fastapi.testclient import TestClient

from app.main import app


def test_edu_policy_api_module_gone():
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("app.api.edu_policy")


def test_edu_policy_route_404():
    with TestClient(app) as client:
        r = client.get("/api/edu-policy")
        assert r.status_code == 404
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_resource_directory_api.py::test_edu_policy_api_module_gone -v`

Expected: FAIL（模块仍存在，没有 `ModuleNotFoundError`）。

- [ ] **Step 3: Delete leftover files and imports**

Remove every `edu_policy*` file listed above. In `schemas.py` delete the three EduPolicy classes at the file end. In `main.py` remove any `edu_policy` import and `include_router`. In `models.py` / `migrate.py` / `init_db.py` / `config.py` delete EduPolicy symbols and calls. Do not add replacement tables.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_resource_directory_api.py::test_edu_policy_api_module_gone tests/test_resource_directory_api.py::test_edu_policy_route_404 -v`

Expected: PASS。全量 `python -m pytest tests/test_edu_policy_*.py` 应变为「file not found」（文件已删）。其余 tests 不得因缺 EduPolicy DTO 而 ImportError。

- [ ] **Step 5: Commit**

```bash
git add backend/tests/test_resource_directory_api.py backend/app/models/schemas.py backend/app/main.py backend/app/db backend/app/config.py
git add -u backend/app/api/edu_policy.py backend/app/services/edu_policy_*.py backend/tests/test_edu_policy_*.py frontend/src/pages/EduPolicyPage.tsx frontend/src/constants/eduPolicyCopy.ts frontend/src/constants/eduPolicyCopy.test.ts
git commit -m "chore: remove leftover edu-policy module"
```

---

### Task 2: 冻目录 JSON 与加载

**Files:**
- Create: `backend/app/data/resource_directory.json`
- Create: `backend/app/services/resource_directory.py`
- Create: `backend/tests/test_resource_directory_catalog.py`

- [ ] **Step 1: Write the failing test**

```python
from app.services.resource_directory import load_catalog

EXPECTED_IDS = [
    "jyeoo-junior-math",
    "jyeoo-junior-physics",
    "jyeoo-junior-chemistry",
    "jyeoo-junior-biology",
    "jyeoo-senior-math",
    "jyeoo-senior-physics",
    "jyeoo-senior-chemistry",
    "jyeoo-senior-biology",
    "zxxk-junior-math",
    "xkw-senior-math",
    "xkw-senior-physics",
    "21cnjy-junior-math",
    "tiku-zujuan-junior",
    "tiku-zujuan-senior",
    "neea-gaokao",
    "bjeea-zkzz",
    "bjeea-gkgz",
    "bjeea-hk",
]


def test_catalog_ids_and_https():
    items = load_catalog()
    assert [row["id"] for row in items] == EXPECTED_IDS
    assert len(items) == 18
    kinds = {row["kind"] for row in items}
    assert kinds == {"zujuan", "zhenti"}
    for row in items:
        assert row["landing_url"].startswith("https://")
        assert set(row["stages"]) <= {"junior", "senior"}
        assert set(row["subjects"]) <= {"math", "physics", "chemistry", "biology"}
        assert isinstance(row["needs_login"], bool)
        assert "note" in row


def test_catalog_excludes_failed_urls():
    urls = {row["landing_url"] for row in load_catalog()}
    assert "https://zujuan.xkw.com/czsx/" not in urls
    assert "https://www.jyeoo.com/biology/report" not in urls
    assert "https://wl.zxxk.com/m/kpoints" not in urls
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_resource_directory_catalog.py -v`

Expected: FAIL with `ModuleNotFoundError: app.services.resource_directory`。

- [ ] **Step 3: Write JSON + loader**

`backend/app/data/resource_directory.json`（整文件，顺序必须与 `EXPECTED_IDS` 一致）：

```json
[
  {"id":"jyeoo-junior-math","kind":"zujuan","title":"初中数学试卷中心","site_name":"菁优网","landing_url":"https://www.jyeoo.com/report","stages":["junior"],"subjects":["math"],"needs_login":true,"note":""},
  {"id":"jyeoo-junior-physics","kind":"zujuan","title":"初中物理试卷中心","site_name":"菁优网","landing_url":"https://www.jyeoo.com/physics/report","stages":["junior"],"subjects":["physics"],"needs_login":true,"note":""},
  {"id":"jyeoo-junior-chemistry","kind":"zujuan","title":"初中化学试卷中心","site_name":"菁优网","landing_url":"https://www.jyeoo.com/chemistry/report","stages":["junior"],"subjects":["chemistry"],"needs_login":true,"note":""},
  {"id":"jyeoo-junior-biology","kind":"zujuan","title":"初中生物试卷中心","site_name":"菁优网","landing_url":"https://www.jyeoo.com/bio/report","stages":["junior"],"subjects":["biology"],"needs_login":true,"note":""},
  {"id":"jyeoo-senior-math","kind":"zujuan","title":"高中数学试卷中心","site_name":"菁优网","landing_url":"https://www.jyeoo.com/math2/report","stages":["senior"],"subjects":["math"],"needs_login":true,"note":""},
  {"id":"jyeoo-senior-physics","kind":"zujuan","title":"高中物理试卷中心","site_name":"菁优网","landing_url":"https://www.jyeoo.com/physics2/report","stages":["senior"],"subjects":["physics"],"needs_login":true,"note":""},
  {"id":"jyeoo-senior-chemistry","kind":"zujuan","title":"高中化学试卷中心","site_name":"菁优网","landing_url":"https://www.jyeoo.com/chemistry2/report","stages":["senior"],"subjects":["chemistry"],"needs_login":true,"note":""},
  {"id":"jyeoo-senior-biology","kind":"zujuan","title":"高中生物试卷中心","site_name":"菁优网","landing_url":"https://www.jyeoo.com/bio2/report","stages":["senior"],"subjects":["biology"],"needs_login":true,"note":""},
  {"id":"zxxk-junior-math","kind":"zujuan","title":"初中数学资料","site_name":"学科网","landing_url":"https://sx.zxxk.com/m/js","stages":["junior"],"subjects":["math"],"needs_login":true,"note":""},
  {"id":"xkw-senior-math","kind":"zujuan","title":"高中数学组卷","site_name":"组卷网","landing_url":"https://zujuan.xkw.com/gzsx/","stages":["senior"],"subjects":["math"],"needs_login":true,"note":""},
  {"id":"xkw-senior-physics","kind":"zujuan","title":"高中物理组卷","site_name":"组卷网","landing_url":"https://zujuan.xkw.com/gzwl/","stages":["senior"],"subjects":["physics"],"needs_login":true,"note":""},
  {"id":"21cnjy-junior-math","kind":"zujuan","title":"初中数学手动组卷","site_name":"二一组卷网","landing_url":"https://zujuan.21cnjy.com/question","stages":["junior"],"subjects":["math"],"needs_login":true,"note":""},
  {"id":"tiku-zujuan-junior","kind":"zujuan","title":"初中组卷题库导航","site_name":"中小学组卷题库","landing_url":"https://tiku.zujuan.com/map/chuzhong","stages":["junior"],"subjects":["math","physics","chemistry","biology"],"needs_login":true,"note":""},
  {"id":"tiku-zujuan-senior","kind":"zujuan","title":"高中组卷题库导航","site_name":"中小学组卷题库","landing_url":"https://tiku.zujuan.com/map/gaozhong","stages":["senior"],"subjects":["math","physics","chemistry","biology"],"needs_login":true,"note":""},
  {"id":"neea-gaokao","kind":"zhenti","title":"普通高等学校招生全国统一考试","site_name":"中国教育考试网","landing_url":"https://gaokao.neea.edu.cn/","stages":["senior"],"subjects":["math","physics","chemistry","biology"],"needs_login":false,"note":"高考官方栏目（大纲/试题评析），不是分科试卷下载"},
  {"id":"bjeea-zkzz","kind":"zhenti","title":"中考中招","site_name":"北京教育考试院","landing_url":"https://www.bjeea.cn/html/zkzz/","stages":["junior"],"subjects":["math","physics","chemistry","biology"],"needs_login":false,"note":"北京中招政策与报名，不是试卷下载"},
  {"id":"bjeea-gkgz","kind":"zhenti","title":"高考工作","site_name":"北京教育考试院","landing_url":"https://www.bjeea.cn/html/gkgz/index.html","stages":["senior"],"subjects":["math","physics","chemistry","biology"],"needs_login":false,"note":"北京高招工作通知，不是试卷下载"},
  {"id":"bjeea-hk","kind":"zhenti","title":"高中学业水平考试","site_name":"北京教育考试院","landing_url":"https://www.bjeea.cn/html/hk/","stages":["senior"],"subjects":["math","physics","chemistry","biology"],"needs_login":false,"note":"北京学考报名与成绩通知，不是试卷下载"}
]
```

`backend/app/services/resource_directory.py`:

```python
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

_CATALOG_PATH = Path(__file__).resolve().parent.parent / "data" / "resource_directory.json"


@lru_cache(maxsize=1)
def load_catalog() -> list[dict[str, Any]]:
    return json.loads(_CATALOG_PATH.read_text(encoding="utf-8"))
```

Do not fetch URLs. Do not call DeepSeek.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_resource_directory_catalog.py -v`

Expected: PASS。

- [ ] **Step 5: Commit**

```bash
git add backend/app/data/resource_directory.json backend/app/services/resource_directory.py backend/tests/test_resource_directory_catalog.py
git commit -m "feat: freeze outbound resource directory catalog"
```

---

### Task 3: 过滤函数

**Files:**
- Modify: `backend/app/services/resource_directory.py`
- Create: `backend/tests/test_resource_directory_filter.py`

- [ ] **Step 1: Write the failing test**

```python
from app.services.resource_directory import filter_items, load_catalog


def _ids(**kwargs):
    return [row["id"] for row in filter_items(load_catalog(), **kwargs)]


def test_kind_zhenti_four_rows():
    ids = _ids(kind="zhenti")
    assert ids == ["neea-gaokao", "bjeea-zkzz", "bjeea-gkgz", "bjeea-hk"]


def test_junior_math_includes_jyeoo_and_zxxk_excludes_senior():
    ids = set(_ids(stage="junior", subject="math"))
    assert "jyeoo-junior-math" in ids
    assert "zxxk-junior-math" in ids
    assert "jyeoo-senior-math" not in ids


def test_unknown_kind_empty():
    assert _ids(kind="policy") == []


def test_filters_case_insensitive():
    assert _ids(kind="ZHENTI", stage="Junior", subject="MATH")
    assert "bjeea-zkzz" in _ids(kind="ZHENTI", stage="Junior", subject="MATH")


def test_blank_filters_return_all():
    assert len(_ids(kind="", stage=None, subject="  ")) == 18
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_resource_directory_filter.py -v`

Expected: FAIL with `ImportError: cannot import name 'filter_items'`。

- [ ] **Step 3: Write `filter_items`**

Append to `backend/app/services/resource_directory.py`:

```python
def _norm(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip().lower()
    return text or None


def filter_items(
    items: list[dict[str, Any]],
    *,
    kind: str | None = None,
    stage: str | None = None,
    subject: str | None = None,
) -> list[dict[str, Any]]:
    kind_n = _norm(kind)
    stage_n = _norm(stage)
    subject_n = _norm(subject)
    out: list[dict[str, Any]] = []
    for row in items:
        if kind_n is not None and str(row.get("kind", "")).lower() != kind_n:
            continue
        stages = [str(x).lower() for x in row.get("stages") or []]
        subjects = [str(x).lower() for x in row.get("subjects") or []]
        if stage_n is not None and stage_n not in stages:
            continue
        if subject_n is not None and subject_n not in subjects:
            continue
        out.append(row)
    return out
```

Unknown `kind` is just a non-match → empty list. Do not raise.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_resource_directory_filter.py -v`

Expected: PASS。

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/resource_directory.py backend/tests/test_resource_directory_filter.py
git commit -m "feat: filter resource directory by kind stage subject"
```

---

### Task 4: GET `/api/resource-directory`

**Files:**
- Modify: `backend/app/models/schemas.py`
- Create: `backend/app/api/resource_directory.py`
- Modify: `backend/app/main.py`
- Modify: `backend/tests/test_resource_directory_api.py`

- [ ] **Step 1: Write the failing tests** (append to the API test file from Task 1)

```python
FORBIDDEN_KEYS = {"body", "html", "exam_shift", "item_mix", "tutoring_focus"}


def test_get_resource_directory_zhenti():
    with TestClient(app) as client:
        r = client.get("/api/resource-directory", params={"kind": "zhenti"})
        assert r.status_code == 200
        payload = r.json()
        assert set(payload.keys()) == {"items"}
        ids = [row["id"] for row in payload["items"]]
        assert ids == ["neea-gaokao", "bjeea-zkzz", "bjeea-gkgz", "bjeea-hk"]
        blob = r.text
        for key in FORBIDDEN_KEYS:
            assert key not in blob
        for row in payload["items"]:
            assert set(row.keys()) == {
                "id",
                "kind",
                "title",
                "site_name",
                "landing_url",
                "stages",
                "subjects",
                "needs_login",
                "note",
            }


def test_get_unknown_kind_empty_items():
    with TestClient(app) as client:
        r = client.get("/api/resource-directory", params={"kind": "nope"})
        assert r.status_code == 200
        assert r.json() == {"items": []}


def test_post_resource_directory_not_allowed():
    with TestClient(app) as client:
        r = client.post("/api/resource-directory")
        assert r.status_code in (404, 405)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_resource_directory_api.py::test_get_resource_directory_zhenti -v`

Expected: FAIL status 404（路由尚未注册）。

- [ ] **Step 3: Add DTO, router, include**

Append to `backend/app/models/schemas.py`:

```python
class ResourceDirectoryItemDTO(BaseModel):
    id: str
    kind: str
    title: str
    site_name: str
    landing_url: str
    stages: list[str]
    subjects: list[str]
    needs_login: bool
    note: str = ""


class ResourceDirectoryListResponse(BaseModel):
    items: list[ResourceDirectoryItemDTO] = Field(default_factory=list)
```

Create `backend/app/api/resource_directory.py`:

```python
from fastapi import APIRouter, Query

from app.models.schemas import ResourceDirectoryItemDTO, ResourceDirectoryListResponse
from app.services.resource_directory import filter_items, load_catalog

router = APIRouter(prefix="/api/resource-directory", tags=["resource-directory"])


@router.get("", response_model=ResourceDirectoryListResponse)
def list_resource_directory(
    kind: str | None = Query(default=None),
    stage: str | None = Query(default=None),
    subject: str | None = Query(default=None),
) -> ResourceDirectoryListResponse:
    rows = filter_items(load_catalog(), kind=kind, stage=stage, subject=subject)
    return ResourceDirectoryListResponse(
        items=[ResourceDirectoryItemDTO.model_validate(row) for row in rows]
    )
```

In `backend/app/main.py` add:

```python
from app.api.resource_directory import router as resource_directory_router
```

and `app.include_router(resource_directory_router)` next to other routers. Do not add POST. Do not add lifespan jobs.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_resource_directory_api.py -v`

Expected: PASS（含 Task 1 的 404 断言）。

- [ ] **Step 5: Commit**

```bash
git add backend/app/api/resource_directory.py backend/app/models/schemas.py backend/app/main.py backend/tests/test_resource_directory_api.py
git commit -m "feat: add GET /api/resource-directory"
```

---

### Task 5: 「资料源」页与顶栏

**Files:**
- Create: `frontend/src/constants/resourceDirectoryCopy.ts`
- Create: `frontend/src/constants/resourceDirectoryCopy.test.ts`
- Create: `frontend/src/pages/ResourceDirectoryPage.tsx`
- Modify: `frontend/src/layout/WorkspaceShell.tsx`
- Modify: `frontend/src/pages/UserGuidePage.tsx`

Look at `frontend/src/api.ts` (or existing `apiGet`) and copy that import path. Look at `QuestionBankPage.tsx` filter control classes and reuse them; do not restyle 题库.

- [ ] **Step 1: Write the failing copy test**

```typescript
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import {
  LOGIN_HINT,
  PAGE_INTRO,
  PAGE_TITLE,
} from "./resourceDirectoryCopy.ts";

describe("resourceDirectoryCopy", () => {
  it("states outbound only", () => {
    assert.equal(PAGE_TITLE, "资料源");
    assert.match(PAGE_INTRO, /外链/);
    assert.match(PAGE_INTRO, /不镜像/);
    assert.equal(LOGIN_HINT, "打开后可能需要登录或注册");
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `npx tsx --test src/constants/resourceDirectoryCopy.test.ts`

Expected: FAIL cannot find module `resourceDirectoryCopy.ts`。

- [ ] **Step 3: Copy constants + page + nav + guide**

`frontend/src/constants/resourceDirectoryCopy.ts`:

```typescript
export const PAGE_TITLE = "资料源";
export const PAGE_INTRO =
  "收录组卷站和官方真题栏目入口。点开是对方网站，不镜像试题。";
export const LOGIN_HINT = "打开后可能需要登录或注册";
export const KIND_ALL = "全部类型";
export const STAGE_ALL = "全部学段";
export const SUBJECT_ALL = "全部学科";
```

`frontend/src/pages/ResourceDirectoryPage.tsx` — 必须包含：

- `apiGet<{ items: Row[] }>("/api/resource-directory", { kind, stage, subject })`，空筛不要传该 query。
- 三个 `<select>`：kind `zujuan|zhenti`、stage `junior|senior`、subject `math|physics|chemistry|biology`，另有「全部」。
- 每一行：`title`、`site_name`、`<a href={landing_url} target="_blank" rel="noopener noreferrer">打开</a>`。
- `needs_login === true` 时展示 `LOGIN_HINT`。
- `note` 非空时展示 `note`。
- 不要渲染 HTML 正文、不要刷新按钮、不要 POST。

`WorkspaceShell.tsx`：

- `import { ResourceDirectoryPage } from "../pages/ResourceDirectoryPage";`
- 在「题库」`NavLink` 后增加：

```tsx
      <NavLink className={({ isActive }) => navItem(isActive)} to="/resources">
        资料源
      </NavLink>
```

- 路由：`<Route path="/resources" element={<ResourceDirectoryPage />} />`
- 不得保留「政策」或 `/edu-policy`。

`UserGuidePage.tsx`：把「政策列表空」那一行改成「资料源打不开」→「那是对方网站；这里只给入口，不镜像。」页脚版本字符串去掉「政策页」，写成「资料源外链目录」。

- [ ] **Step 4: Run test to verify it passes**

Run: `npx tsx --test src/constants/resourceDirectoryCopy.test.ts`

Expected: PASS。手动打开 `/resources`：顶栏无「政策」；三种筛可组合；外链 `target=_blank`。

- [ ] **Step 5: Commit**

```bash
git add frontend/src/constants/resourceDirectoryCopy.ts frontend/src/constants/resourceDirectoryCopy.test.ts frontend/src/pages/ResourceDirectoryPage.tsx frontend/src/layout/WorkspaceShell.tsx frontend/src/pages/UserGuidePage.tsx
git commit -m "feat: add resources page with outbound directory"
```

---

## Self-review

| Spec 条目 | Task |
|---|---|
| 冻 JSON 18 条 / 核对失败 URL 不进 | Task 2 |
| kind/stage/subject 交集、未知值空列表 | Task 3 |
| GET only、字段白名单、无 body | Task 4 |
| `/resources`、资料源、新标签、登录提示、真题 note | Task 5 |
| 无政策页 / 无 `/edu-policy` | Task 1 + 5 |
| 不探测死链、不镜像、不改治理题库 | 全任务禁止项 |
| UserGuide 一句 | Task 5 |

无 TBD。`load_catalog` / `filter_items` / `ResourceDirectoryItemDTO` 名称前后一致。
