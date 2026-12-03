# Spec C 政策页（出题尺子 + 三句备课提示）Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 题库旁增加只读「政策」页：三个写死官方栏目、近一年出题尺子条目、每月用现网 DeepSeek 生成三句备课提示；正文不入库；点击打开原文。

**Architecture:** 纯函数过滤与 URL 校验；httpx 拉列表/原文（trafilatura 抽可见文字后立刻丢 HTML）；DeepSeek JSON 三字段写入 `edu_policy_items`；GET 只读快照。不进治理、不改题库。无 APScheduler：lifespan 里一条 asyncio 等到每月 1 日 03:00（上海）且开关打开才刷新。

**Tech Stack:** Python 3.11、FastAPI、SQLAlchemy/SQLite、httpx、trafilatura、langchain-openai ChatOpenAI（`paper_ai._chat` 同配置）、pytest、React 18、TypeScript。

**Spec:** `docs/superpowers/specs/2026-12-03-edu-policy-feed-design.md` v1.1

---

## File map

- Create: `backend/app/services/edu_policy_sources.py` — 三个 `listing_url` / 主机允许名单 / UA。
- Create: `backend/app/services/edu_policy_filter.py` — 日期、尺子词、学段、人教、URL 规范化。
- Create: `backend/app/services/edu_policy_parse.py` — 列表 HTML → 标题/日期/href；原文 HTML → ≤6000 字可见正文。
- Create: `backend/app/services/edu_policy_hints.py` — DeepSeek JSON 三句。
- Create: `backend/app/services/edu_policy_refresh.py` — 按源拉取、复用旧三句、写快照。
- Create: `backend/app/services/edu_policy_schedule.py` — 下次 1 日 03:00。
- Create: `backend/app/api/edu_policy.py` — GET / POST refresh。
- Create: `backend/tests/test_edu_policy_filter.py`
- Create: `backend/tests/test_edu_policy_sources.py`
- Create: `backend/tests/test_edu_policy_parse.py`
- Create: `backend/tests/test_edu_policy_refresh.py`
- Create: `backend/tests/test_edu_policy_api.py`
- Create: `frontend/src/pages/EduPolicyPage.tsx`
- Create: `frontend/src/constants/eduPolicyCopy.ts`
- Create: `frontend/src/constants/eduPolicyCopy.test.ts`
- Modify: `backend/app/db/models.py` — `EduPolicyItem`、`EduPolicyRefreshState`
- Modify: `backend/app/db/migrate.py` — `apply_sqlite_edu_policy_tables`
- Modify: `backend/app/db/init_db.py` — 调用迁移
- Modify: `backend/app/models/schemas.py` — DTO
- Modify: `backend/app/config.py` — `edu_policy_refresh_enabled`
- Modify: `backend/app/main.py` — 路由 + lifespan 调度
- Modify: `frontend/src/layout/WorkspaceShell.tsx` — 导航与路由
- Do not modify governance / question bank / chat agent graph。
- Do not add 第四源、PDF 下载、打开页面调模型。

Windows：在 `backend` 下跑 `python -m pytest tests/test_edu_policy_*.py -v`。前端：`cd frontend` 后 `node --import tsx --test src/constants/eduPolicyCopy.test.ts`（若无 `tsx`，用 `npx tsx --test ...`）。

---

### Task 1: 冻结来源常量表

**Files:**
- Create: `backend/app/services/edu_policy_sources.py`
- Create: `backend/tests/test_edu_policy_sources.py`

- [ ] **Step 1: Write the failing test**

```python
from app.services.edu_policy_sources import POLICY_SOURCES, USER_AGENT, source_by_id


def test_exactly_three_frozen_listing_urls():
    assert [s.source_id for s in POLICY_SOURCES] == [
        "moe-jcb-files",
        "pep-news",
        "bjedu-policy",
    ]
    urls = {s.source_id: s.listing_url for s in POLICY_SOURCES}
    assert urls["moe-jcb-files"] == "https://www.moe.gov.cn/was5/web/search?channelid=239993"
    assert urls["pep-news"] == "https://www.pep.com.cn/rjdt/rjdt/"
    assert urls["bjedu-policy"] == "https://jw.beijing.gov.cn/xxgk/2024zcwj/"
    moe = source_by_id("moe-jcb-files")
    assert "www.moe.gov.cn" in moe.host_allowlist
    assert "hudong.moe.gov.cn" in moe.host_allowlist
    assert "exam-agent-edu-policy/" in USER_AGENT
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_edu_policy_sources.py::test_exactly_three_frozen_listing_urls -v`  
Expected: FAIL `ModuleNotFoundError`

- [ ] **Step 3: Write minimal implementation**

```python
from __future__ import annotations

from dataclasses import dataclass


USER_AGENT = "exam-agent-edu-policy/1.0 (+https://github.com/zhaoyixuanyxz/exam-agent)"


@dataclass(frozen=True)
class PolicySource:
    source_id: str
    name: str
    listing_url: str
    host_allowlist: frozenset[str]
    extra_listing_urls: tuple[str, ...] = ()


POLICY_SOURCES: tuple[PolicySource, ...] = (
    PolicySource(
        source_id="moe-jcb-files",
        name="教育部 · 教育部文件（教材局）",
        listing_url="https://www.moe.gov.cn/was5/web/search?channelid=239993",
        host_allowlist=frozenset({"www.moe.gov.cn", "hudong.moe.gov.cn"}),
    ),
    PolicySource(
        source_id="pep-news",
        name="人民教育出版社 · 人教新闻",
        listing_url="https://www.pep.com.cn/rjdt/rjdt/",
        host_allowlist=frozenset({"www.pep.com.cn"}),
        extra_listing_urls=("https://www.pep.com.cn/rjdt/rjdt/index_1.shtml",),
    ),
    PolicySource(
        source_id="bjedu-policy",
        name="北京市教委 · 政策文件",
        listing_url="https://jw.beijing.gov.cn/xxgk/2024zcwj/",
        host_allowlist=frozenset({"jw.beijing.gov.cn"}),
    ),
)


def source_by_id(source_id: str) -> PolicySource:
    for s in POLICY_SOURCES:
        if s.source_id == source_id:
            return s
    raise KeyError(source_id)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_edu_policy_sources.py::test_exactly_three_frozen_listing_urls -v`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/edu_policy_sources.py backend/tests/test_edu_policy_sources.py
git commit -m "feat: freeze three official edu-policy listing URLs"
```

---

### Task 2: 标题过滤与 URL 校验

**Files:**
- Create: `backend/app/services/edu_policy_filter.py`
- Create: `backend/tests/test_edu_policy_filter.py`

- [ ] **Step 1: Write the failing test**

```python
from datetime import date

from app.services.edu_policy_filter import (
    accept_title,
    canonical_https_url,
    within_365_days,
)


def test_filter_cases():
    today = date(2026, 12, 3)
    assert within_365_days(date(2026, 1, 1), today) is True
    assert within_365_days(date(2025, 12, 1), today) is False
    assert accept_title("小学数学教材修订", "pep-news") is False
    assert accept_title("苏教版初中数学教科书介绍", "pep-news") is False
    assert accept_title("教育部办公厅关于印发2026年中小学教学用书目录的通知", "moe-jcb-files") is True
    assert accept_title("义务教育课程标准（2022年版）修订说明", "moe-jcb-files") is True
    assert accept_title("普通高中学生发展核心素养指导", "moe-jcb-files") is True
    assert accept_title("北京市教育委员会关于2026年义务教育阶段入学工作的意见", "bjedu-policy") is False
    assert accept_title("人教版义务教育教科书启用说明", "pep-news") is True


def test_url_allowlist():
    assert canonical_https_url("https://example.com/a", "pep-news") is None
    u = canonical_https_url("http://www.pep.com.cn/rjdt/x", "pep-news")
    assert u == "https://www.pep.com.cn/rjdt/x"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_edu_policy_filter.py -v`  
Expected: FAIL `ModuleNotFoundError`

- [ ] **Step 3: Write minimal implementation**

```python
from __future__ import annotations

from datetime import date
from urllib.parse import urljoin, urlparse, urlunparse

from app.services.edu_policy_sources import source_by_id

RULER = (
    "课程标准", "课程方案", "教学用书", "用书目录", "教科书",
    "教材选用", "教材", "命题", "学业质量", "核心素养",
)
STAGE = ("义务教育", "普通高中", "初中", "高中", "中小学")
STEM = ("数学", "物理", "化学", "生物", "生物学", "理科")
PEP = ("人教", "人民教育出版社")
OTHER_PUB = ("苏教", "北师大")
RULER_OR_CATALOG = (
    "教学用书目录", "教材选用", "课程标准", "课程方案", "学业质量", "命题",
)


def within_365_days(published: date, today: date) -> bool:
    return (today - published).days <= 365 and (today - published).days >= 0


def accept_title(title: str, source_id: str) -> bool:
    t = title or ""
    if not any(k in t for k in RULER):
        return False
    if not any(k in t for k in STAGE):
        return False
    if "小学" in t and not any(k in t for k in STAGE):
        return False
    if any(p in t for p in OTHER_PUB) and not any(p in t for p in PEP):
        return False
    if any(p in t for p in PEP) and any(s in t for s in STEM):
        return True
    if any(k in t for k in RULER_OR_CATALOG):
        return True
    if source_id == "pep-news":
        return True
    return False


def canonical_https_url(href: str, source_id: str, listing_url: str | None = None) -> str | None:
    raw = (href or "").strip()
    if not raw or raw.startswith("#"):
        return None
    src = source_by_id(source_id)
    base = listing_url or src.listing_url
    abs_u = urljoin(base, raw)
    p = urlparse(abs_u)
    host = (p.hostname or "").lower()
    if host not in src.host_allowlist:
        return None
    scheme = "https"
    path = p.path or "/"
    query = p.query
    return urlunparse((scheme, host, path, "", query, ""))
```

Fix the 小学 clause: STAGE already includes 中小学 which contains 小学 as substring. Spec: 仅「小学」而无初高中口径 → 丢弃. Check 小学 without STAGE tokens except the character overlap.

Use: if `"小学" in t` and not any(k in t for k in ("义务教育", "普通高中", "初中", "高中", "中小学")): return False.

Implement that, not the contradictory `STAGE` check above.

- [ ] **Step 4: Run tests**

Run: `python -m pytest tests/test_edu_policy_filter.py -v`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/edu_policy_filter.py backend/tests/test_edu_policy_filter.py
git commit -m "feat: filter edu-policy titles to exam-ruler and PEP STEM"
```

---

### Task 3: 表结构

**Files:**
- Modify: `backend/app/db/models.py`（文件末尾 `AuditLog` 之后）
- Modify: `backend/app/db/migrate.py`（文件末尾）
- Modify: `backend/app/db/init_db.py`
- Create: `backend/tests/test_edu_policy_models.py`

- [ ] **Step 1: Write the failing test**

```python
from sqlalchemy import inspect

from app.db.models import EduPolicyItem, EduPolicyRefreshState
from app.db.sync_session import sync_engine


def test_edu_policy_tables_exist():
    insp = inspect(sync_engine)
    assert "edu_policy_items" in insp.get_table_names()
    cols = {c["name"] for c in insp.get_columns("edu_policy_items")}
    assert "canonical_url" in cols
    assert "exam_shift" in cols
    assert "body_html" not in cols
    assert "edu_policy_refresh_state" in insp.get_table_names()
    assert EduPolicyItem.__tablename__ == "edu_policy_items"
    assert EduPolicyRefreshState.__tablename__ == "edu_policy_refresh_state"
```

若现网测试用 `sync_session` 引擎名不是 `sync_engine`，打开 `backend/app/db/sync_session.py` 用实际导出的 Engine。没有 TestClient 时先 `from app.main import app` 触发 `init_db`：

```python
from fastapi.testclient import TestClient
from app.main import app

def test_edu_policy_tables_exist():
    with TestClient(app):
        ...
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_edu_policy_models.py -v`  
Expected: FAIL 缺表或缺类

- [ ] **Step 3: Write models + migrate**

`models.py` 追加：

```python
class EduPolicyItem(Base):
    __tablename__ = "edu_policy_items"
    __table_args__ = (UniqueConstraint("canonical_url", name="uq_edu_policy_url"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    source_id: Mapped[str] = mapped_column(String(32), index=True)
    title: Mapped[str] = mapped_column(String(512))
    published_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    canonical_url: Mapped[str] = mapped_column(String(1024), index=True)
    exam_shift: Mapped[str | None] = mapped_column(Text, nullable=True)
    item_mix: Mapped[str | None] = mapped_column(Text, nullable=True)
    tutoring_focus: Mapped[str | None] = mapped_column(Text, nullable=True)
    hints_status: Mapped[str] = mapped_column(String(16), default="unread")
    fetched_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    title_hash: Mapped[str] = mapped_column(String(64), default="")


class EduPolicyRefreshState(Base):
    __tablename__ = "edu_policy_refresh_state"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)  # "global"
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    source_status_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
```

`migrate.py`：

```python
def apply_sqlite_edu_policy_tables(connection: Connection) -> None:
    connection.execute(text(
        """
        CREATE TABLE IF NOT EXISTS edu_policy_items (
            id VARCHAR(36) PRIMARY KEY,
            source_id VARCHAR(32) NOT NULL,
            title VARCHAR(512) NOT NULL,
            published_at DATETIME,
            canonical_url VARCHAR(1024) NOT NULL,
            exam_shift TEXT,
            item_mix TEXT,
            tutoring_focus TEXT,
            hints_status VARCHAR(16) DEFAULT 'unread',
            fetched_at DATETIME,
            title_hash VARCHAR(64) DEFAULT ''
        )
        """
    ))
    connection.execute(text(
        """
        CREATE TABLE IF NOT EXISTS edu_policy_refresh_state (
            id VARCHAR(32) PRIMARY KEY,
            last_success_at DATETIME,
            source_status_json TEXT
        )
        """
    ))
```

`init_db.py`：`from app.db.migrate import ... apply_sqlite_edu_policy_tables`，在 `create_all` 前后各调用一次（与 governance 相同）。

- [ ] **Step 4: Run tests**

Run: `python -m pytest tests/test_edu_policy_models.py -v`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/db/models.py backend/app/db/migrate.py backend/app/db/init_db.py backend/tests/test_edu_policy_models.py
git commit -m "feat: add edu_policy snapshot tables without body storage"
```

---

### Task 4: 列表 HTML 解析与正文抽取

**Files:**
- Create: `backend/app/services/edu_policy_parse.py`
- Create: `backend/tests/test_edu_policy_parse.py`

- [ ] **Step 1: Write the failing test**

```python
from app.services.edu_policy_parse import extract_visible_text, parse_listing_items

LIST = """
<html><body>
<a href="/a.html">义务教育课程标准印发</a><span>2026-04-01</span>
<a href="https://www.pep.com.cn/x">人教版义务教育教科书</a> 2026-05-02
</body></html>
"""

ARTICLE = "<html><body><p>" + ("考查核心素养。" * 50) + "</p><script>secret()</script></body></html>"


def test_parse_listing_and_cap_text():
    rows = parse_listing_items(LIST, "pep-news")
    assert any("义务教育课程标准" in r.title for r in rows)
    text = extract_visible_text(ARTICLE, max_chars=6000)
    assert "secret()" not in text
    assert "核心素养" in text
    assert len(text) <= 6000
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_edu_policy_parse.py -v`  
Expected: FAIL

- [ ] **Step 3: Implement**

用 `html.parser` 收集 `<a href>` 文本；同一节点或随后文本里用正则 `(\\d{4}[-年./]\\d{1,2}[-月./]\\d{1,2})` 取日期。`extract_visible_text` 调 `trafilatura.extract(html, include_comments=False)`，失败则剥标签后空白折叠，再 `[:6000]`。

`parse_listing_items` 返回 `list[ListingRow]`：`title`, `published_at: date | None`, `href`。日期解析失败的行仍返回 `published_at=None`（刷新阶段丢弃）。

- [ ] **Step 4: Run tests** — Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/edu_policy_parse.py backend/tests/test_edu_policy_parse.py
git commit -m "feat: parse official listing HTML and cap visible article text"
```

---

### Task 5: 三句 DeepSeek（不走 agent）

**Files:**
- Create: `backend/app/services/edu_policy_hints.py`
- Create: `backend/tests/test_edu_policy_hints.py`

- [ ] **Step 1: Write the failing test**

```python
from app.services.edu_policy_hints import PolicyHints, generate_policy_hints


def test_generate_hints_parses_json(monkeypatch):
    def fake_invoke(system, human, **kwargs):
        assert "一定考" in system or "禁止" in system
        return '{"exam_shift":"更重情境","item_mix":"少纯记忆","tutoring_focus":"练跨章节应用"}'

    monkeypatch.setattr("app.services.edu_policy_hints.invoke_deepseek", fake_invoke)
    h = generate_policy_hints("义务教育课程标准……核心素养……")
    assert h == PolicyHints(
        exam_shift="更重情境",
        item_mix="少纯记忆",
        tutoring_focus="练跨章节应用",
        status="ok",
    )


def test_generate_hints_on_error(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("llm down")

    monkeypatch.setattr("app.services.edu_policy_hints.invoke_deepseek", boom)
    h = generate_policy_hints("正文")
    assert h.status == "unread"
    assert h.exam_shift is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_edu_policy_hints.py -v`  
Expected: FAIL

- [ ] **Step 3: Implement**

```python
from __future__ import annotations

from dataclasses import dataclass

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from app.services.json_from_llm import parse_pydantic_from_llm_text
from app.services.paper_ai import _chat


HINT_SYSTEM = (
    "你根据给定的官方网页正文，归纳对人教版初高中数理化生辅导有用的命题变化。"
    "只依据正文，禁止编造文号，禁止写「一定考」或「必考」，禁止复述超过一句的原文。"
    "必须只输出 JSON 对象，字段 exam_shift、item_mix、tutoring_focus，每个字符串不超过 80 字。"
    "分别对应：考查尺子如何变；哪类题变多/变少；辅导应多练什么。"
    "若正文未涉及命题变化，三字段都写成「本文未涉及命题变化，请以原文为准」。"
)


class PolicyHintsModel(BaseModel):
    exam_shift: str = Field(max_length=80)
    item_mix: str = Field(max_length=80)
    tutoring_focus: str = Field(max_length=80)


@dataclass
class PolicyHints:
    exam_shift: str | None
    item_mix: str | None
    tutoring_focus: str | None
    status: str  # ok | unread


def invoke_deepseek(system: str, human: str) -> str:
    llm = _chat(max_tokens=400, temperature=0.2)
    msg = llm.invoke([SystemMessage(content=system), HumanMessage(content=human)])
    c = getattr(msg, "content", "")
    return c if isinstance(c, str) else str(c)


def generate_policy_hints(visible_text: str) -> PolicyHints:
    body = (visible_text or "").strip()
    if not body:
        return PolicyHints(None, None, None, "unread")
    try:
        raw = invoke_deepseek(HINT_SYSTEM, body[:6000])
        m = parse_pydantic_from_llm_text(raw, PolicyHintsModel)
        return PolicyHints(m.exam_shift, m.item_mix, m.tutoring_focus, "ok")
    except Exception:
        return PolicyHints(None, None, None, "unread")
```

- [ ] **Step 4: Run tests** — Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/edu_policy_hints.py backend/tests/test_edu_policy_hints.py
git commit -m "feat: generate three tutoring hints via DeepSeek JSON"
```

---

### Task 6: 刷新编排（httpx 可注入、失败保快照、标题未变跳过模型）

**Files:**
- Create: `backend/app/services/edu_policy_refresh.py`
- Create: `backend/tests/test_edu_policy_refresh.py`

- [ ] **Step 1: Write the failing test**

用假 `HttpClient`：第一次列表返回含一条 pep URL 的 HTML；原文 HTML 短正文；`generate_policy_hints` monkeypatch 计数。第二次刷新同一 URL 同一标题，计数仍为 1。第三次列表 500，库中旧行仍在。

```python
from datetime import date, datetime, timezone

from app.db.models import EduPolicyItem
from app.db.sync_session import sync_session
from app.services.edu_policy_refresh import refresh_edu_policy


class FakeResp:
    def __init__(self, status, text, headers=None):
        self.status_code = status
        self.text = text
        self.headers = headers or {"content-type": "text/html"}


class FakeClient:
    def __init__(self, mapping):
        self.mapping = mapping
        self.gets = []

    def get(self, url, **kwargs):
        self.gets.append(url)
        return self.mapping[url]


def test_refresh_reuses_hints_and_keeps_snapshot_on_fail(monkeypatch):
    calls = {"n": 0}

    def fake_hints(text):
        calls["n"] += 1
        from app.services.edu_policy_hints import PolicyHints
        return PolicyHints("a", "b", "c", "ok")

    monkeypatch.setattr("app.services.edu_policy_refresh.generate_policy_hints", fake_hints)
    list_html = '<a href="https://www.pep.com.cn/n1">人教版义务教育教科书</a> 2026-05-01'
    art = "<html><p>课程标准 核心素养</p></html>"
    pep_list = "https://www.pep.com.cn/rjdt/rjdt/"
    pep_p2 = "https://www.pep.com.cn/rjdt/rjdt/index_1.shtml"
    article = "https://www.pep.com.cn/n1"
    mapping = {
        pep_list: FakeResp(200, list_html),
        pep_p2: FakeResp(200, "<html></html>"),
        article: FakeResp(200, art),
        "https://www.moe.gov.cn/was5/web/search?channelid=239993": FakeResp(200, "<html></html>"),
        "https://jw.beijing.gov.cn/xxgk/2024zcwj/": FakeResp(200, "<html></html>"),
    }
    c = FakeClient(mapping)
    refresh_edu_policy(http=c, today=date(2026, 12, 3))
    assert calls["n"] == 1
    refresh_edu_policy(http=c, today=date(2026, 12, 3))
    assert calls["n"] == 1
    mapping[pep_list] = FakeResp(500, "no")
    mapping[pep_p2] = FakeResp(500, "no")
    refresh_edu_policy(http=c, today=date(2026, 12, 3))
    with sync_session() as s:
        rows = s.query(EduPolicyItem).all() if hasattr(s, "query") else s.scalars(
            __import__("sqlalchemy").select(EduPolicyItem)
        ).all()
        assert any(r.canonical_url == article and r.hints_status == "ok" for r in rows)
```

若项目只用 `session.execute(select(...))`，测试与 `test_governance_api.py` 同一写法。`httpx.Client` 协议：实现 `.get(url, timeout=20, headers=..., follow_redirects=True)`。对 `robots.txt`：测试可不请求；实现里若 GET `origin/robots.txt` 且 Disallow 打中列表路径，该源 `skipped_robots`、不抽条目。

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_edu_policy_refresh.py -v`  
Expected: FAIL

- [ ] **Step 3: Implement refresh**

要点：

- `hashlib.sha256(title.encode("utf-8")).hexdigest()`
- 每源独立 try：HTTP 非 200 或解析 0 条且 HTTP 200 → `fetch_failed`，**不删除**该 `source_id` 旧行
- 成功源：计算新 URL 集；删除该源不在新集中的旧行；upsert 新行；若旧行 `title_hash` 相同且 `hints_status==ok` 则拷贝三句，**不** GET 原文、**不**调模型
- 否则 GET 原文（超时 20s，UA 写死），抽正文，`generate_policy_hints`，赋字段；HTML 不写库
- 至少一源 ok → 更新 `last_success_at`；三源皆败 → 不改 `last_success_at`、不删行
- `source_status_json`：`{"moe-jcb-files":"ok","pep-news":"fetch_failed","bjedu-policy":"ok"}`

默认 http：`httpx.Client(headers={"User-Agent": USER_AGENT}, follow_redirects=True, timeout=20.0)`

- [ ] **Step 4: Run tests** — Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/edu_policy_refresh.py backend/tests/test_edu_policy_refresh.py
git commit -m "feat: refresh edu-policy snapshot monthly with reusable hints"
```

---

### Task 7: HTTP API

**Files:**
- Modify: `backend/app/config.py` — `edu_policy_refresh_enabled: bool = False`
- Modify: `backend/app/models/schemas.py` — 文末追加 DTO
- Create: `backend/app/api/edu_policy.py`
- Modify: `backend/app/main.py` — `include_router`
- Create: `backend/tests/test_edu_policy_api.py`

- [ ] **Step 1: Write the failing test**

```python
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.db.models import EduPolicyItem, EduPolicyRefreshState
from app.db.sync_session import sync_session
from app.main import app


def test_get_lists_hints_without_body():
    with TestClient(app) as client:
        with sync_session() as s:
            s.add(
                EduPolicyItem(
                    source_id="pep-news",
                    title="人教版义务教育教科书",
                    published_at=datetime(2026, 5, 1),
                    canonical_url="https://www.pep.com.cn/n1",
                    exam_shift="变了",
                    item_mix="变多情境",
                    tutoring_focus="练应用",
                    hints_status="ok",
                    title_hash="x",
                )
            )
            s.add(EduPolicyRefreshState(id="global", last_success_at=datetime(2026, 12, 1), source_status_json={"pep-news": "ok"}))
            s.commit()
        r = client.get("/api/edu-policy")
        assert r.status_code == 200
        body = r.json()
        assert "body_html" not in str(body)
        assert body["items"][0]["exam_shift"] == "变了"
        assert body["items"][0]["canonical_url"].startswith("https://www.pep.com.cn/")
        assert any(s["listing_url"].endswith("rjdt/") or "rjdt/rjdt" in s["listing_url"] for s in body["sources"])


def test_refresh_404_when_disabled(monkeypatch):
    monkeypatch.setattr("app.api.edu_policy.settings.edu_policy_refresh_enabled", False)
    with TestClient(app) as client:
        assert client.post("/api/edu-policy/refresh").status_code == 404
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_edu_policy_api.py -v`  
Expected: FAIL 404 on GET

- [ ] **Step 3: Implement API**

`EduPolicyItemDTO`：`source_id, source_name, title, published_at, canonical_url, exam_shift, item_mix, tutoring_focus, hints_status`  
`EduPolicySourceDTO`：`source_id, name, listing_url`  
`EduPolicyListResponse`：`items, last_success_at, sources, source_status`

GET 按 `published_at` 降序，不含任何 HTML 正文。POST：`if not settings.edu_policy_refresh_enabled: raise HTTPException(404)`；否则 `refresh_edu_policy()` 再 GET 同结构。

`main.py`：`from app.api.edu_policy import router as edu_policy_router` 然后 `app.include_router(edu_policy_router)`。

- [ ] **Step 4: Run tests** — Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/api/edu_policy.py backend/app/models/schemas.py backend/app/config.py backend/app/main.py backend/tests/test_edu_policy_api.py
git commit -m "feat: expose read-only edu-policy API and gated refresh"
```

---

### Task 8: 每月 1 日 03:00 调度（纯函数 + lifespan）

**Files:**
- Create: `backend/app/services/edu_policy_schedule.py`
- Create: `backend/tests/test_edu_policy_schedule.py`
- Modify: `backend/app/main.py` lifespan

- [ ] **Step 1: Write the failing test**

```python
from datetime import datetime
from zoneinfo import ZoneInfo

from app.services.edu_policy_schedule import next_monthly_run

SH = ZoneInfo("Asia/Shanghai")


def test_next_run_before_and_after_third():
    before = datetime(2026, 12, 1, 2, 0, tzinfo=SH)
    assert next_monthly_run(before) == datetime(2026, 12, 1, 3, 0, tzinfo=SH)
    after = datetime(2026, 12, 1, 3, 1, tzinfo=SH)
    assert next_monthly_run(after) == datetime(2027, 1, 1, 3, 0, tzinfo=SH)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_edu_policy_schedule.py -v`  
Expected: FAIL

- [ ] **Step 3: Implement `next_monthly_run` + lifespan task**

```python
from datetime import datetime
from zoneinfo import ZoneInfo

SH = ZoneInfo("Asia/Shanghai")


def next_monthly_run(now: datetime) -> datetime:
    if now.tzinfo is None:
        now = now.replace(tzinfo=SH)
    now = now.astimezone(SH)
    candidate = now.replace(day=1, hour=3, minute=0, second=0, microsecond=0)
    if now < candidate:
        return candidate
    if now.month == 12:
        return candidate.replace(year=now.year + 1, month=1)
    return candidate.replace(month=now.month + 1)
```

`lifespan` 在 `setup_checkpoint` 之后：`asyncio.create_task(_edu_policy_monthly_loop())`，循环：`if settings.edu_policy_refresh_enabled: await asyncio.sleep(until next_run); refresh_edu_policy()`。测试不跑真睡眠。开关关闭则 sleep 3600 再看开关。

- [ ] **Step 4: Run tests** — Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/edu_policy_schedule.py backend/tests/test_edu_policy_schedule.py backend/app/main.py
git commit -m "feat: schedule edu-policy refresh for the 1st at 03:00 Shanghai"
```

---

### Task 9: 前端政策页

**Files:**
- Create: `frontend/src/constants/eduPolicyCopy.ts`
- Create: `frontend/src/constants/eduPolicyCopy.test.ts`
- Create: `frontend/src/pages/EduPolicyPage.tsx`
- Modify: `frontend/src/layout/WorkspaceShell.tsx`

- [ ] **Step 1: Write the failing test**

```typescript
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { hintLines, UNREAD_HINT } from "./eduPolicyCopy.ts";

describe("hintLines", () => {
  it("uses unread copy when status is unread", () => {
    assert.equal(UNREAD_HINT, "原文暂未能读取，请打开官网");
    const u = hintLines({ hints_status: "unread", exam_shift: null, item_mix: null, tutoring_focus: null });
    assert.deepEqual(u, [UNREAD_HINT, UNREAD_HINT, UNREAD_HINT]);
    const ok = hintLines({
      hints_status: "ok",
      exam_shift: "变了",
      item_mix: "变多",
      tutoring_focus: "多练",
    });
    assert.deepEqual(ok, ["变了", "变多", "多练"]);
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx tsx --test src/constants/eduPolicyCopy.test.ts`  
Expected: FAIL 缺模块

- [ ] **Step 3: Implement copy + page + nav**

`eduPolicyCopy.ts` 导出页头说明、`UNREAD_HINT`、`hintLines`。

`EduPolicyPage.tsx`：`apiGet("/api/edu-policy")`；列表标题与「打开原文」均为 `<a href={canonical_url} target="_blank" rel="noopener noreferrer">`；三句用 `hintLines`；页脚 `上次刷新`；`source_status` 若有非 ok 黄字「官网暂不可达，显示上次成功结果」；空列表仍渲染 `sources[].listing_url`。页面内不得 `fetch` POST refresh，不得渲染 `body_html`。

`WorkspaceShell.tsx`：题库 `NavLink` 之后加「政策」→ `/edu-policy`；`Routes` 增加 `<Route path="/edu-policy" element={<EduPolicyPage />} />`。

- [ ] **Step 4: Run tests + typecheck**

Run: `npx tsx --test src/constants/eduPolicyCopy.test.ts`  
Run: `npm run build` in `frontend`  
Expected: PASS / build OK

- [ ] **Step 5: Commit**

```bash
git add frontend/src/constants/eduPolicyCopy.ts frontend/src/constants/eduPolicyCopy.test.ts frontend/src/pages/EduPolicyPage.tsx frontend/src/layout/WorkspaceShell.tsx
git commit -m "feat: add policy nav page with three tutoring hints and outbound links"
```

---

## Self-review vs spec

| Spec | Task |
|---|---|
| 三冻结 URL | 1 |
| 收录规则 / URL 允许名单 | 2 |
| 无正文存储 | 3、6、7 |
| 列表+原文拉取、6000 字、丢 HTML | 4、6 |
| DeepSeek 三句、失败 unread | 5 |
| 月更、失败保快照、标题未变不调模型 | 6、8 |
| GET 只读、POST 开关、无用户过滤 | 7 |
| 页面三句、外链、页头免责 | 9 |
| 不做 A/B、第四源、打开页调模型 | 文件 map 禁止项 |
