# Spec B 题库复刻 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 题库可用详情上三条短接口：相似题、整份说明出一卷（考点个数=题数）、单考点自定义题量；产物经 Spec A 的 `chat_generation` 进治理待审，不进可用区。

**Architecture:** 纯函数抽出思路/考点/近重复；`RemixJob` 表管异步与并发；生成走现有 `generate_practice_set`，合成一份 `PracticeSet` 后渲染 PDF，调用 `commit_practice_artifacts` → `record_chat_generation`。`remix_kind=explainer_paper` 时组 `knowledge_point_key` 为空。前端只在可用详情按 kind 显示对应按钮。

**Tech Stack:** Python 3.11、FastAPI、SQLAlchemy、SQLite、pytest、React 18、TypeScript、node:test。

**Spec:** `docs/superpowers/specs/2026-12-03-bank-remix-design.md`

---

## File map

- Create: `backend/app/services/remix_text.py` — 【思路】抽取、题干规范化、相似度、指纹。
- Create: `backend/app/services/remix_knowledge.py` — 从 `knowledge_analysis_json` 按出现顺序去重考点。
- Create: `backend/app/services/remix_jobs.py` — 建任务、并发锁、超时、查询。
- Create: `backend/app/services/remix_persist.py` — PracticeSet → PDF → `commit_practice_artifacts`。
- Create: `backend/app/services/remix_run.py` — 三条路径校验与生成（mock 友好）。
- Create: `backend/tests/test_remix_text.py`
- Create: `backend/tests/test_remix_knowledge.py`
- Create: `backend/tests/test_remix_jobs.py`
- Create: `backend/tests/test_remix_persist.py`
- Create: `backend/tests/test_remix_run.py`
- Create: `backend/tests/test_remix_api.py`
- Create: `frontend/src/utils/remixUi.ts`
- Create: `frontend/src/utils/remixUi.test.ts`
- Modify: `backend/app/db/models.py` — `RemixJob`。
- Modify: `backend/app/db/migrate.py` — `apply_sqlite_remix_jobs`。
- Modify: `backend/app/db/init_db.py` — 调用迁移。
- Modify: `backend/app/models/schemas.py` — 请求/任务 DTO；`BankItemDTO` 增加 `group_knowledge_point_key`、`paper_knowledge_point_keys`。
- Modify: `backend/app/services/question_bank_query.py` — DTO 填这两个字段。
- Modify: `backend/app/agent/tools.py` — `commit_practice_artifacts` 的 `knowledge_point_key` 改为 `str | None`。
- Modify: `backend/app/services/paper_ai.py` — `generate_practice_set(..., extra_instructions="")`。
- Modify: `backend/app/api/question_bank_v23.py` — 三个 POST + GET job。
- Modify: `frontend/src/pages/QuestionBankPage.tsx` — 按钮、轮询、跳治理。
- Do not 新开 source/kind；不写 Spec C；不把练习拆成 `structured_question`。

pytest 在 `backend/` 下跑。Windows 保留仓库对临时目录的约定。

---

### Task 1: 思路抽取与近重复

**Files:**
- Create: `backend/app/services/remix_text.py`
- Create: `backend/tests/test_remix_text.py`

- [ ] **Step 1: Write the failing test**

```python
from app.services.remix_text import (
    extract_approach_text,
    normalize_stem,
    stem_too_similar,
    content_fingerprint,
)

def test_extract_labeled_approach():
    raw = "【思路】先垂径再勾股。\n【解答】略\n【相关知识点】圆"
    assert extract_approach_text(raw) == "先垂径再勾股。"

def test_extract_first_paragraph_without_label():
    assert extract_approach_text("入口是配方。\n\n后面是解答") == "入口是配方。"

def test_extract_empty_rejected():
    assert extract_approach_text("   ") is None
    assert extract_approach_text(None) is None

def test_normalize_and_similar():
    a = normalize_stem("已知　Ａ＝１")
    b = normalize_stem("已知 A=1")
    assert a == b
    assert stem_too_similar("圆的半径为5，求面积", "圆的半径为5，求面积") is True
    assert stem_too_similar("圆的半径为5，求面积", "一艘船以每小时12千米航行") is False

def test_fingerprint_stable():
    assert content_fingerprint("题干", ["A", "B"]) == content_fingerprint("题干", ["A", "B"])
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_remix_text.py -v`（在 `backend/`）

Expected: FAIL import error `remix_text`

- [ ] **Step 3: Write minimal implementation**

`backend/app/services/remix_text.py`:

```python
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from difflib import SequenceMatcher

_FW = str.maketrans("０１２３４５６７８９ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺａｂｃｄｅｆｇｈｉｊｋｌｍｎｏｐｑｒｓｔｕｖｗｘｙｚ",
                    "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz")

def extract_approach_text(explanation: str | None) -> str | None:
    raw = (explanation or "").replace("\r\n", "\n").strip()
    if not raw:
        return None
    m = re.search(r"【思路】\s*(.*?)(?=\n【|\Z)", raw, flags=re.S)
    if m:
        text = m.group(1).strip()
        return text or None
    first = re.split(r"\n\s*\n", raw, maxsplit=1)[0]
    first = re.split(r"\n【解答】", first, maxsplit=1)[0].strip()
    return first or None

def normalize_stem(stem: str) -> str:
    s = unicodedata.normalize("NFKC", stem or "")
    s = s.translate(_FW)
    s = re.sub(r"\s+", "", s)
    return s

def stem_too_similar(a: str, b: str, *, threshold: float = 0.8) -> bool:
    na, nb = normalize_stem(a), normalize_stem(b)
    if not na or not nb:
        return False
    return SequenceMatcher(None, na, nb).ratio() >= threshold

def content_fingerprint(stem: str, options: list[str] | None = None) -> str:
    norm = f"{(stem or '').strip()}\n{json.dumps(list(options or []), ensure_ascii=True)}"
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:32]
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_remix_text.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/remix_text.py backend/tests/test_remix_text.py
git commit -m "feat: extract remix approach text and near-duplicate stems."
```

---

### Task 2: 说明上的有序考点

**Files:**
- Create: `backend/app/services/remix_knowledge.py`
- Create: `backend/tests/test_remix_knowledge.py`

- [ ] **Step 1: Write the failing test**

```python
from app.db.models import ExamPaper
from app.services.remix_knowledge import ordered_knowledge_point_keys

def test_order_and_dedupe():
    paper = ExamPaper(
        conversation_id="c",
        source_type="test",
        knowledge_analysis_json={
            "theme_title": "t",
            "knowledge_points": [
                {"key": "kp_a", "name": "A", "summary": "sa"},
                {"key": "kp_b", "name": "B", "summary": "sb"},
                {"key": "kp_a", "name": "A2", "summary": "sa2"},
            ],
            "mappings": [],
        },
    )
    assert ordered_knowledge_point_keys(paper) == ["kp_a", "kp_b"]

def test_empty_when_missing():
    paper = ExamPaper(conversation_id="c", source_type="test")
    assert ordered_knowledge_point_keys(paper) == []
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_remix_knowledge.py -v`

Expected: FAIL import

- [ ] **Step 3: Write minimal implementation**

```python
from __future__ import annotations

from app.db.models import ExamPaper
from app.models.schemas import KnowledgeAnalysisResult


def ordered_knowledge_point_keys(paper: ExamPaper) -> list[str]:
    raw = paper.knowledge_analysis_json
    if not raw or not isinstance(raw, dict):
        return []
    try:
        ka = KnowledgeAnalysisResult.model_validate(raw)
    except Exception:
        return []
    out: list[str] = []
    seen: set[str] = set()
    for kp in ka.knowledge_points:
        key = (kp.key or "").strip()
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(key)
    return out


def knowledge_items_in_order(paper: ExamPaper):
    keys = ordered_knowledge_point_keys(paper)
    raw = paper.knowledge_analysis_json or {}
    by = {}
    try:
        ka = KnowledgeAnalysisResult.model_validate(raw)
    except Exception:
        return []
    for kp in ka.knowledge_points:
        by.setdefault(kp.key, kp)
    return [by[k] for k in keys if k in by]
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_remix_knowledge.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/remix_knowledge.py backend/tests/test_remix_knowledge.py
git commit -m "feat: list unique knowledge keys from explainer paper analysis."
```

---

### Task 3: RemixJob 表

**Files:**
- Modify: `backend/app/db/models.py`（`GovernanceItem` 类之后追加）
- Modify: `backend/app/db/migrate.py`
- Modify: `backend/app/db/init_db.py`
- Create: `backend/app/services/remix_jobs.py`
- Create: `backend/tests/test_remix_jobs.py`

- [ ] **Step 1: Write the failing test**

```python
from datetime import datetime, timedelta

from app.db.models import RemixJob
from app.db.sync_session import sync_session
from app.main import app
from fastapi.testclient import TestClient
from app.services.remix_jobs import (
    create_running_job,
    fail_if_running,
    get_job,
    mark_failed,
    mark_succeeded,
    expire_stale_jobs,
)

def test_create_and_conflict():
    with TestClient(app):
        with sync_session() as s:
            j = create_running_job(s, source_item_id="it1", remix_kind="similar_question")
            s.commit()
            assert j.status == "running"
            assert fail_if_running(s, "it1") is True
            mark_succeeded(s, j.id, governance_group_id="g1")
            s.commit()
            assert fail_if_running(s, "it1") is False
            got = get_job(s, j.id)
            assert got.status == "succeeded"
            assert got.governance_group_id == "g1"

def test_expire_stale():
    with TestClient(app):
        with sync_session() as s:
            j = create_running_job(s, source_item_id="it2", remix_kind="explainer_paper")
            j.created_at = datetime.utcnow() - timedelta(minutes=11)
            s.commit()
            n = expire_stale_jobs(s, minutes=10)
            s.commit()
            assert n == 1
            assert get_job(s, j.id).status == "failed"
            assert "超时" in (get_job(s, j.id).message or "")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_remix_jobs.py -v`

Expected: FAIL `RemixJob` missing

- [ ] **Step 3: Write minimal implementation**

In `backend/app/db/models.py` after `GovernanceItem`:

```python
class RemixJob(Base):
    __tablename__ = "remix_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    source_item_id: Mapped[str] = mapped_column(String(36), index=True)
    remix_kind: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(32), default="running", index=True)
    governance_group_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
```

`migrate.py` 增加：

```python
def apply_sqlite_remix_jobs(connection: Connection) -> None:
    connection.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS remix_jobs (
                id VARCHAR(36) PRIMARY KEY,
                source_item_id VARCHAR(36) NOT NULL,
                remix_kind VARCHAR(64) NOT NULL,
                status VARCHAR(32) DEFAULT 'running',
                governance_group_id VARCHAR(36),
                message TEXT,
                created_at DATETIME,
                updated_at DATETIME
            )
            """
        )
    )
```

`init_db.py`：import `apply_sqlite_remix_jobs`，在两次 `apply_sqlite_governance_tables` 旁各调用一次（与现网迁移风格一致，至少 `create_all` 之后调用一次即可）。

`remix_jobs.py`:

```python
from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import RemixJob

MSG_TIMEOUT = "生成超时，未入库"
MSG_BUSY = "已有复刻进行中"


def create_running_job(session: Session, *, source_item_id: str, remix_kind: str) -> RemixJob:
    row = RemixJob(
        id=str(uuid.uuid4()),
        source_item_id=source_item_id,
        remix_kind=remix_kind,
        status="running",
    )
    session.add(row)
    session.flush()
    return row


def fail_if_running(session: Session, source_item_id: str) -> bool:
    expire_stale_jobs(session)
    row = session.scalar(
        select(RemixJob).where(
            RemixJob.source_item_id == source_item_id,
            RemixJob.status == "running",
        )
    )
    return row is not None


def get_job(session: Session, job_id: str) -> RemixJob | None:
    expire_stale_jobs(session)
    return session.get(RemixJob, job_id)


def mark_succeeded(session: Session, job_id: str, *, governance_group_id: str) -> None:
    row = session.get(RemixJob, job_id)
    if row is None:
        return
    row.status = "succeeded"
    row.governance_group_id = governance_group_id
    row.message = None
    row.updated_at = datetime.utcnow()


def mark_failed(session: Session, job_id: str, message: str) -> None:
    row = session.get(RemixJob, job_id)
    if row is None:
        return
    row.status = "failed"
    row.message = message
    row.updated_at = datetime.utcnow()


def expire_stale_jobs(session: Session, minutes: int = 10) -> int:
    cutoff = datetime.utcnow() - timedelta(minutes=minutes)
    rows = list(
        session.scalars(
            select(RemixJob).where(
                RemixJob.status == "running",
                RemixJob.created_at < cutoff,
            )
        )
    )
    for row in rows:
        row.status = "failed"
        row.message = MSG_TIMEOUT
        row.updated_at = datetime.utcnow()
    return len(rows)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_remix_jobs.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/db/models.py backend/app/db/migrate.py backend/app/db/init_db.py backend/app/services/remix_jobs.py backend/tests/test_remix_jobs.py
git commit -m "feat: add remix job table for async bank generation."
```

---

### Task 4: 练习落盘允许空考点

**Files:**
- Modify: `backend/app/agent/tools.py`（`commit_practice_artifacts`）
- Modify: `backend/tests/test_governance_intake.py`（追加一测）或 Create: `backend/tests/test_remix_persist.py` 的第一支（本任务只测 intake）

Spec：`explainer_paper` 组 `knowledge_point_key` 为空。现函数注解是 `knowledge_point_key: str`。

- [ ] **Step 1: Write the failing test**

在 `backend/tests/test_governance_intake.py` 末尾：

```python
def test_practice_intake_allows_empty_kp(tmp_path):
    from pathlib import Path
    from app.agent.tools import commit_practice_artifacts
    from app.db.models import Artifact, ExamPaper, GovernanceGroup
    q = tmp_path / "q.pdf"
    a = tmp_path / "a.pdf"
    q.write_bytes(b"%PDF")
    a.write_bytes(b"%PDF")
    with TestClient(app):
        with sync_session() as s:
            p = ExamPaper(conversation_id="c-empty-kp", source_type="test")
            s.add(p)
            s.commit()
            s.refresh(p)
            gid = commit_practice_artifacts(
                s,
                paper=p,
                knowledge_point_key=None,
                question_path=q,
                answer_path=a,
                output_mode="questions_and_answers",
                display_q="练习",
                display_a="答案",
                source_tool="bank_remix",
                snapshot={"remix_kind": "explainer_paper"},
            )
            s.commit()
            g = s.scalar(
                select(GovernanceGroup).where(GovernanceGroup.generation_id == gid)
            )
            assert g is not None
            assert g.knowledge_point_key is None
            arts = list(s.scalars(select(Artifact).where(Artifact.paper_id == p.id)))
            assert all(x.knowledge_point_key is None for x in arts)
```

（`TestClient` / `sync_session` / `select` 已在该文件顶部导入；若无 `app` 则 `from app.main import app`。）

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_governance_intake.py::test_practice_intake_allows_empty_kp -v`

Expected: FAIL type/constraint or None 被写成空串以外的错误；若现码把 `None` 当 key 仍能插入，断言 `is None` 失败时再改赋值。

- [ ] **Step 3: Write minimal implementation**

`commit_practice_artifacts` 签名改为 `knowledge_point_key: str | None`。函数体内：

```python
kp = (knowledge_point_key or "").strip() or None
```

Artifact 与 `record_chat_generation(..., knowledge_point_key=kp)` 都用 `kp`。

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_governance_intake.py::test_practice_intake_allows_empty_kp -v`

Expected: PASS。再跑 `pytest tests/test_governance_intake.py -v` 防回归。

- [ ] **Step 5: Commit**

```bash
git add backend/app/agent/tools.py backend/tests/test_governance_intake.py
git commit -m "feat: allow empty knowledge key on chat practice governance groups."
```

---

### Task 5: generate_practice_set 附加锁题指令

**Files:**
- Modify: `backend/app/services/paper_ai.py` — `generate_practice_set` 与 `build_practice_system_prompt`
- Modify: `backend/tests/test_paper_ai_hints.py`（追加）

- [ ] **Step 1: Write the failing test**

```python
from app.services.paper_ai import build_practice_system_prompt

def test_extra_instructions_appended():
    sys = build_practice_system_prompt(
        knowledge_point_name="垂径",
        n_use=3,
        subject="数学",
        grade_range="初三",
        difficulty="medium",
        qtype_constraint="填空",
        allowed_qtypes=["填空"],
        include_figures=False,
        no_fig_rule="",
        paper_ctx="",
        extra_instructions="【复刻锁】考法必须是：先垂径再勾股。禁止照抄原题。",
    )
    assert "【复刻锁】" in sys
    assert "先垂径再勾股" in sys
```

若 `build_practice_system_prompt` 尚无 `extra_instructions`，测试会在调用时报 unexpected kwarg——这就是失败。

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_paper_ai_hints.py::test_extra_instructions_appended -v`

Expected: FAIL TypeError unexpected keyword

- [ ] **Step 3: Write minimal implementation**

`build_practice_system_prompt` 增加 `extra_instructions: str = ""`，在返回字符串末尾、schema 之前拼接 `extra_instructions`（空则不加）。

`generate_practice_set` 增加 `extra_instructions: str = ""` 并传给 `build_practice_system_prompt`。

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_paper_ai_hints.py::test_extra_instructions_appended -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/paper_ai.py backend/tests/test_paper_ai_hints.py
git commit -m "feat: pass remix lock instructions into practice generation prompt."
```

---

### Task 6: PracticeSet 落盘

**Files:**
- Create: `backend/app/services/remix_persist.py`
- Create: `backend/tests/test_remix_persist.py`

- [ ] **Step 1: Write the failing test**

```python
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.models import ExamPaper, GovernanceGroup, GovernanceItem
from app.db.sync_session import sync_session
from app.main import app
from app.models.schemas import PracticeQuestion, PracticeSet
from app.services.governance_kinds import KIND_PRACTICE_A, KIND_PRACTICE_Q
from app.services.remix_persist import persist_practice_set


def _set():
    q = PracticeQuestion(
        order_index=1,
        qtype="填空",
        stem="新题干",
        options=[],
        answer_outline="【思路】a\n【解答】b\n【相关知识点】c",
    )
    return PracticeSet(knowledge_point_key="kp_a", knowledge_point_name="A", questions=[q])


def test_persist_creates_pending_group(tmp_path, monkeypatch):
    def fake_render(practice, path, **kwargs):
        Path(path).write_bytes(b"%PDF")

    with TestClient(app):
        with sync_session() as s:
            p = ExamPaper(conversation_id="c-persist", source_type="test", display_name="卷")
            s.add(p)
            s.commit()
            s.refresh(p)
            with patch("app.services.remix_persist.render_practice_pdf", side_effect=fake_render), patch(
                "app.services.remix_persist.render_answer_pdf", side_effect=fake_render
            ):
                gid = persist_practice_set(
                    s,
                    paper=p,
                    practice=_set(),
                    knowledge_point_key="kp_a",
                    snapshot={"remix_kind": "similar_question", "count": 1},
                    display_title="数学 · A · 复刻练习",
                )
                s.commit()
            g = s.scalar(select(GovernanceGroup).where(GovernanceGroup.generation_id == gid))
            assert g.status == "pending_review"
            kinds = {
                it.kind
                for it in s.scalars(select(GovernanceItem).where(GovernanceItem.group_id == g.id))
            }
            assert kinds == {KIND_PRACTICE_Q, KIND_PRACTICE_A}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_remix_persist.py -v`

Expected: FAIL import

- [ ] **Step 3: Write minimal implementation**

```python
from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.agent.tools import commit_practice_artifacts
from app.db.models import ExamPaper
from app.models.schemas import PracticeSet
from app.services.pdf_render import render_answer_pdf, render_practice_pdf
from app.services.storage import export_dir_for_conversation


def persist_practice_set(
    session: Session,
    *,
    paper: ExamPaper,
    practice: PracticeSet,
    knowledge_point_key: str | None,
    snapshot: dict[str, Any],
    display_title: str,
) -> str:
    out_dir = export_dir_for_conversation(paper.conversation_id)
    out_dir.mkdir(parents=True, exist_ok=True)
    gid = str(uuid.uuid4())
    snap = {**snapshot, "generation_id": gid}
    safe = "remix_" + gid[:8]
    q_path = out_dir / f"{safe}.pdf"
    a_path = out_dir / f"{safe}_answers.pdf"
    render_practice_pdf(practice, q_path, title=display_title, include_answers=False, include_figures=True)
    render_answer_pdf(practice, a_path, title=display_title, include_figures=True)
    commit_practice_artifacts(
        session,
        paper=paper,
        knowledge_point_key=knowledge_point_key,
        question_path=q_path,
        answer_path=a_path,
        output_mode="questions_and_answers",
        display_q=display_title,
        display_a=display_title.replace("练习", "参考答案") if "练习" in display_title else display_title + " · 答案",
        source_tool="bank_remix",
        snapshot=snap,
        generation_id=gid,
    )
    return gid
```

核对 `render_practice_pdf` / `render_answer_pdf` 真实关键字参数，与 `tools.py` 里调用保持一致；缺的用默认。

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_remix_persist.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/remix_persist.py backend/tests/test_remix_persist.py
git commit -m "feat: persist remix practice set as pending chat governance group."
```

---

### Task 7: 三条生成路径（服务层）

**Files:**
- Create: `backend/app/services/remix_run.py`
- Create: `backend/tests/test_remix_run.py`

错误文案必须与规格逐字一致：

- `只能复刻已审核的内容`
- `请从对应的题目或说明发起`
- `请先补考点再复刻`
- `请先把解析补成思路、解答、相关知识点`
- `题数由考点个数决定，不能手改`
- `这份卷包含多个考点，请从考点说明整卷重出`
- `已有复刻进行中`
- `与来源题过于接近，未入库`
- `生成失败，未入库`

- [ ] **Step 1: Write the failing tests**

`test_remix_run.py` 用 `TestClient(app)` 建库，手工插入已通过的 `GovernanceItem`（可抄 `test_question_bank_gate.py` 的 confirm+approve，或直接 `approve_item`）。对 `generate_practice_set` 与 `persist_practice_set` 打桩。

至少覆盖：

1. `kind` 不符 → `ValueError("请从对应的题目或说明发起")`（服务层用 `RemixError` 带 `http_status`）。
2. 结构化题无【思路】 → 400 文案。
3. 相似题：桩返回 3 道新题干，组 pending，可用列表仍 1。
4. 桩返回与来源几乎相同的题干 → `RemixJobFailed("与来源题过于接近，未入库")`，无新组。
5. 说明 2 个考点：桩被调用 2 次各 1 道，合成 2 道；请求对象若含 count 由 API 层测。
6. 说明 0 考点 → 400 补考点。
7. `practice_questions` 且组 key 为空 → 409 多考点文案。
8. 单考点练习：count=2，组 key 继承。

`RemixError`：`status_code: int`, `message: str`。任务内失败（近重复）用 `RemixJobFailed`，API 已建 job 则标 failed 而非 HTTP 400。

校验（HTTP 层之前）抛 `RemixError`；生成失败抛 `RemixJobFailed`。

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_remix_run.py -v`

Expected: FAIL import `remix_run`

- [ ] **Step 3: Write minimal implementation**

`remix_run.py` 要点：

```python
class RemixError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code

class RemixJobFailed(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message
```

`load_approved_item(session, user, item_id)` 复用 `load_approved_bank_item`；None → `RemixError("只能复刻已审核的内容", 409)`。

`assert_kind(item, expected)` 不符 → 409 `请从对应的题目或说明发起`。

**相似题** `run_similar(session, user, item_id, count)`：
- kind 必须 `structured_question`
- count clamp 在 API 做；这里若 count 不在 1–10 也 400
- 加载 `QuestionAsset`；`knowledge_point_keys_json` 空 → `请先补考点再复刻`
- `extract_approach_text(qa.explanation)` 空 → 思路文案
- `include_figures` = 题干或选项含 `如图` / `如下图` / `右图`
- `extra_instructions` 含 approach、禁止照抄、必须换情景数字、题型锁定 `qa.qtype`
- 调 `generate_practice_set(name, summary, subject, grade, n=count, include_figures=..., difficulty=qa.difficulty or "medium", allowed_qtypes=[qa.qtype] if qa.qtype else None, extra_instructions=...)`
- 题数不是 count → `RemixJobFailed("生成失败，未入库")`
- 每道：`content_fingerprint` 对来源；`stem_too_similar` 对来源与组内
- `persist_practice_set(..., knowledge_point_key=keys[0], snapshot={remix_kind, source_item_id, approach_text, count, ...})`
- 返回 `generation_id`；调用方再查 `GovernanceGroup.id`

考点名：有 key 时从 paper 的 analysis 找 name，否则用 key。

**说明出卷** `run_explainer_paper(session, user, item_id, difficulty, include_figures)`：
- kind `knowledge_explainer`
- `knowledge_items_in_order(paper)`；空 → 补考点
- 对每个 kp 调 `generate_practice_set(..., n=1, extra_instructions="本题必须只考该考点，题面不得照抄原卷。")`
- 合成 `PracticeSet`，`order_index` 1..N；长度不是 N → 失败
- 近重复：同卷 `question_assets` 中 `knowledge_point_keys_json` 含该 key 的题干
- persist `knowledge_point_key=None`，snapshot `remix_kind=explainer_paper`, `knowledge_point_keys`, `count=N`

**单考点** `run_practice(...)`：
- kind `practice_questions`
- 组 `knowledge_point_key` 空 → 409 多考点文案
- 生成 n=count，persist 该 key

`source_stems_for_kp(session, paper_id, kp_key)`：查该卷 `QuestionAsset`。

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_remix_run.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/remix_run.py backend/tests/test_remix_run.py
git commit -m "feat: run bank remix similar, explainer paper, and single-kp paths."
```

---

### Task 8: HTTP API

**Files:**
- Modify: `backend/app/models/schemas.py`
- Modify: `backend/app/api/question_bank_v23.py`
- Create: `backend/tests/test_remix_api.py`

- [ ] **Step 1: Write the failing test**

```python
from fastapi.testclient import TestClient
from app.main import app

def test_explainer_rejects_count_field():
    with TestClient(app) as client:
        r = client.post(
            "/api/question-bank/not-a-real-id/remix-explainer-paper",
            json={"difficulty": "medium", "include_figures": True, "count": 3},
        )
        assert r.status_code == 400
        assert "题数由考点个数决定" in r.text
```

未实现路由时 404，也算失败。

再写：pending item 409；job GET 形状 `{job_id,status,governance_group_id,message}`；第二次 running 409 `已有复刻进行中`（对同一 item 打桩 `run_*` 为 sleep 或卡住 running 行）。

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_remix_api.py -v`

Expected: FAIL 404

- [ ] **Step 3: Write minimal implementation**

schemas：

```python
class RemixSimilarRequest(BaseModel):
    count: int = Field(3, ge=1, le=10)

class RemixExplainerRequest(BaseModel):
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    include_figures: bool = True
    count: int | None = None

    @model_validator(mode="after")
    def no_count(self):
        if self.count is not None:
            raise ValueError("题数由考点个数决定，不能手改")
        return self

class RemixPracticeRequest(BaseModel):
    count: int = Field(5, ge=1, le=10)
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    include_figures: bool = True

class RemixJobDTO(BaseModel):
    job_id: str
    status: str
    governance_group_id: str | None = None
    message: str | None = None
```

Pydantic `ValueError` 在 FastAPI 里变成 422。规格要 400。在 explainer 路由里若 `"count" in body` 直接 400，或用 `Request` 读 raw JSON：

```python
payload = await request.json()  # 同步路由则 body: dict
if "count" in payload:
    raise HTTPException(400, "题数由考点个数决定，不能手改")
```

用同步路由 + `body: dict` 对 explainer 最省事。

三个 POST：先 `fail_if_running` → 409；`create_running_job`；`BackgroundTasks.add_task(_execute, job_id, kind, ...)`；立刻返回 running。

`_execute`：新 `sync_session`，调对应 `run_*`，成功 `mark_succeeded`，`RemixError` 也标 failed（校验本应在 enqueue 前做完）。

**校验同步做完再 enqueue**：路由里先 `run_*` 的「只校验」或拆 `validate_similar(...)`。更简单：路由内 try `run_similar` **同步执行**（测试可过；10 题可能慢）。规格要异步。

推荐：路由 `validate_*` 同步（抛 RemixError → HTTP）；通过后建 job + BackgroundTasks 调 `run_*`。把 `remix_run` 拆 `validate_similar` / `generate_similar` 以免校验打两次 LLM。Task 7 若未拆，本任务拆：

- `validate_similar(...) -> RemixContext`
- `generate_from_context(ctx) -> generation_id`

GET `/api/question-bank/remix-jobs/{job_id}`：注意静态路径要注册在 `/{asset_id}` **会抢路由**。必须把 `remix-jobs` 放在 `/{asset_id}` 之前，或用前缀 `/api/question-bank/remix-jobs/{job_id}` 单独路由且在文件中写在 `/{asset_id}` 上面。

```python
@router.get("/question-bank/remix-jobs/{job_id}", response_model=RemixJobDTO)
def get_remix_job(...):
    ...

@router.post("/question-bank/{item_id}/remix-similar", response_model=RemixJobDTO)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_remix_api.py tests/test_question_bank_gate.py -v`

Expected: PASS（题库详情未被 remix-jobs 路径误伤）

- [ ] **Step 5: Commit**

```bash
git add backend/app/models/schemas.py backend/app/api/question_bank_v23.py backend/tests/test_remix_api.py
git commit -m "feat: expose bank remix endpoints and job polling."
```

---

### Task 9: 题库 DTO 给按钮用的字段

**Files:**
- Modify: `backend/app/models/schemas.py` — `BankItemDTO`
- Modify: `backend/app/services/question_bank_query.py` — `_bank_item_dto`
- Modify: `backend/tests/test_question_bank_gate.py`（断言新字段存在即可，有则补一条）

- [ ] **Step 1: Write the failing test**

对已通过的说明组，详情 JSON 含 `group_knowledge_point_key`（null）和 `paper_knowledge_point_keys`（分析里的 key 列表）。给结构化题也可为空列表。

- [ ] **Step 2: Run test to verify it fails**

Expected: 响应无该字段（Pydantic 默认空则要断言说明卷 keys 非空，分析 JSON 要写进 paper）

- [ ] **Step 3: Write minimal implementation**

`BankItemDTO` 增加：

```python
group_knowledge_point_key: str | None = None
paper_knowledge_point_keys: list[str] = Field(default_factory=list)
```

`_bank_item_dto`：

```python
from app.services.remix_knowledge import ordered_knowledge_point_keys
...
group_knowledge_point_key=(group.knowledge_point_key if group else None),
paper_knowledge_point_keys=ordered_knowledge_point_keys(paper) if paper else [],
```

- [ ] **Step 4: Run tests**

Run: `pytest tests/test_question_bank_gate.py tests/test_remix_api.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/models/schemas.py backend/app/services/question_bank_query.py backend/tests/test_question_bank_gate.py
git commit -m "feat: expose knowledge keys on bank items for remix buttons."
```

---

### Task 10: 前端按钮逻辑（无页面）

**Files:**
- Create: `frontend/src/utils/remixUi.ts`
- Create: `frontend/src/utils/remixUi.test.ts`

- [ ] **Step 1: Write the failing test**

```typescript
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { remixActionForItem } from "./remixUi.ts";

describe("remixActionForItem", () => {
  it("similar on structured questions", () => {
    assert.equal(remixActionForItem({ kind: "structured_question" }), "similar");
  });
  it("explainer paper when keys exist", () => {
    assert.equal(
      remixActionForItem({ kind: "knowledge_explainer", paper_knowledge_point_keys: ["a"] }),
      "explainer",
    );
    assert.equal(
      remixActionForItem({ kind: "knowledge_explainer", paper_knowledge_point_keys: [] }),
      "none",
    );
  });
  it("practice only with single kp", () => {
    assert.equal(
      remixActionForItem({
        kind: "practice_questions",
        group_knowledge_point_key: "kp",
      }),
      "practice",
    );
    assert.equal(
      remixActionForItem({ kind: "practice_questions", group_knowledge_point_key: null }),
      "none",
    );
  });
  it("no remix on answers", () => {
    assert.equal(remixActionForItem({ kind: "practice_answers" }), "none");
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `npx --yes tsx --test src/utils/remixUi.test.ts`（在 `frontend/`）

Expected: FAIL cannot find module

- [ ] **Step 3: Write minimal implementation**

```typescript
export type RemixAction = "similar" | "explainer" | "practice" | "none";

export function remixActionForItem(item: {
  kind: string;
  group_knowledge_point_key?: string | null;
  paper_knowledge_point_keys?: string[];
}): RemixAction {
  if (item.kind === "structured_question") return "similar";
  if (item.kind === "knowledge_explainer") {
    return (item.paper_knowledge_point_keys || []).length > 0 ? "explainer" : "none";
  }
  if (item.kind === "practice_questions") {
    return item.group_knowledge_point_key ? "practice" : "none";
  }
  return "none";
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `npx --yes tsx --test src/utils/remixUi.test.ts`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/utils/remixUi.ts frontend/src/utils/remixUi.test.ts
git commit -m "feat: choose bank remix action from item kind and keys."
```

---

### Task 11: 题库详情接入

**Files:**
- Modify: `frontend/src/pages/QuestionBankPage.tsx`
- Modify: `frontend/src/api/client.ts` 仅当需要 `apiGet` 轮询（已有 `apiPost`）

- [ ] **Step 1: Write the failing check**

无组件测试。本步先改页面。手动验收清单写在 Step 4。先确认当前详情只有「去治理」，没有复刻按钮。

- [ ] **Step 2: 这步不跑 pytest**

页面还没改时跳过。

- [ ] **Step 3: Write implementation**

`BankItemDTO` 类型加上 `group_knowledge_point_key`、`paper_knowledge_point_keys`。

详情区 `remixActionForItem(sel)`：

- `similar`：数字 1–10 默认 3 + 按钮「复刻相似题」→ `POST /api/question-bank/${id}/remix-similar` `{count}`。
- `explainer`：只读「将生成 N 道，每个考点一道」+ 难度 select + 配图 checkbox + 「按说明出一份新卷」→ `remix-explainer-paper`，body **不准带 count**。
- `practice`：数量默认 5 + 难度 + 配图 + 「按此考点出题」。
- `none`：不渲染按钮。`knowledge_explainer` 且 N=0 时可显示灰字「请先补考点再复刻」。

提交后每 1.5s `GET /api/question-bank/remix-jobs/${jobId}`，最多 10 分钟。`succeeded` → `navigate(\`/governance?group=${governance_group_id}\`)`（若治理页暂不读 query，至少 `navigate("/governance")` 并 `sessionStorage` 记下 group id；**优先**给 `GovernancePage` 读 `?group=` 高亮，改动保持最小：读 search params 若匹配则自动选中该组）。`failed` 显示 `message`。running 时禁用按钮。

治理页 `GovernancePage.tsx`：`useSearchParams`，若 `group` 有值且列表含该 id，设为当前选中。没有该组则忽略。这不是新审核能力。

- [ ] **Step 4: 验证**

Run: `npx --yes tsx --test src/utils/remixUi.test.ts` 与 `cd backend && pytest tests/test_remix_api.py tests/test_remix_run.py tests/test_question_bank_gate.py -v`

前端：`npx tsc -b --pretty false`（`frontend/`）无类型错误。

- [ ] **Step 5: Commit**

```bash
git add frontend/src/pages/QuestionBankPage.tsx frontend/src/pages/GovernancePage.tsx
git commit -m "feat: add bank remix controls and jump to the pending governance group."
```

---

### Task 12: 回归

- [ ] **Step 1: 全量相关测试**

Run:

```
pytest tests/test_remix_text.py tests/test_remix_knowledge.py tests/test_remix_jobs.py tests/test_remix_persist.py tests/test_remix_run.py tests/test_remix_api.py tests/test_governance_intake.py tests/test_question_bank_gate.py tests/test_paper_ai_hints.py -v
```

Expected: PASS

- [ ] **Step 2: 对照规格清单**

- 未审 409，可用列表在成功后、通过前不变
- 说明出卷无 count，N 对 N 题，一组两成员
- 单考点空 key 409
- 近重复零入库
- 同 item 并发 409
- 跳治理不跳可用库

- [ ] **Step 3: Commit 若有修**

无修则不空提交。

---

## Self-review

1. **Spec coverage:** 三条入口、异步 job、快照字段、空 kp 放行、错误文案、DTO 给前端、治理跳转均有任务。未做「把练习拆回结构化题」（刻意不做）。
2. **Placeholders:** 无 TBD。`render_*` 关键字以 `tools.py` 现调用为准，实现时对齐。
3. **Types:** `RemixJob` 状态 `running|succeeded|failed`；`remix_kind` 为 `similar_question|explainer_paper|knowledge_practice`；item id 均为 `governance_items.id`。
