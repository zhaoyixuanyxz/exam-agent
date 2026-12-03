# Spec A 生成物流与进库门禁 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 聊天产物与结构化确认一律进治理待审；题库可用区只投影 `approved` 的 `governance_items`；驳回不删工作台文件。

**Architecture:** 新增 `governance_groups` / `governance_items`。一次工具调用一个 `generation_id` 对应一组。聊天落盘后同事务登记成员；结构化 `rebuild` 后原地更新该卷组且题目行强制 `pending_review`。治理走 `/api/governance/*`；`GET /api/question-bank` 忽略 `review`、主键改为 item id。不实现 Spec B 复刻、不实现 Spec C 政策页。

**Tech Stack:** Python 3.11、FastAPI、SQLAlchemy、SQLite、pytest、React 18、TypeScript。

**Spec:** `docs/superpowers/specs/2026-12-03-governance-intake-gate-design.md`

---

## File map

- Create: `backend/app/services/governance_kinds.py` — kind 常量、artifact.kind → item.kind。
- Create: `backend/app/services/governance_preview.py` — 预览文本（失败返回空串）。
- Create: `backend/app/services/governance_intake.py` — 聊天登记、结构化组同步、存量回填。
- Create: `backend/app/services/governance_review.py` — 通过/驳回、组状态重算。
- Create: `backend/app/services/governance_query.py` — 组列表/详情、可见性。
- Create: `backend/app/api/governance.py` — `/api/governance/*`。
- Create: `backend/tests/test_governance_kinds.py`
- Create: `backend/tests/test_governance_preview.py`
- Create: `backend/tests/test_governance_intake.py`
- Create: `backend/tests/test_governance_review.py`
- Create: `backend/tests/test_governance_api.py`
- Create: `backend/tests/test_question_bank_gate.py`
- Create: `frontend/src/constants/bankKinds.ts`
- Create: `frontend/src/constants/bankKinds.test.ts`
- Modify: `backend/app/db/models.py` — 两张表。
- Modify: `backend/app/db/migrate.py` — `CREATE TABLE IF NOT EXISTS` + 回填入口。
- Modify: `backend/app/db/init_db.py` — 调迁移与回填。
- Modify: `backend/app/models/schemas.py` — 治理 DTO、`BankItemDTO`、列表响应。
- Modify: `backend/app/agent/tools.py` — `generation_id` 写入快照并调用 intake。
- Modify: `backend/app/services/question_assets.py` — rebuild 后 sync 结构化组。
- Modify: `backend/app/services/question_bank_query.py` — 只出 approved items。
- Modify: `backend/app/api/question_bank_v23.py` — 忽略 `review`；id = item id。
- Modify: `backend/app/services/question_patch.py` — 拒绝改 `review_status`。
- Modify: `backend/app/main.py` — include governance router。
- Modify: `frontend/src/pages/GovernancePage.tsx`
- Modify: `frontend/src/pages/QuestionBankPage.tsx`
- Do not modify 复刻、政策页、组织/多租户。
- Do not 自动免审。

pytest 在 `backend/` 下跑。Windows 沿用仓库对 `TEMP`/`TMP` 的约定。

---

### Task 1: kind 常量（无库）

**Files:**
- Create: `backend/app/services/governance_kinds.py`
- Create: `backend/tests/test_governance_kinds.py`

- [ ] **Step 1: Write the failing test**

```python
from app.services.governance_kinds import (
    KIND_KNOWLEDGE,
    KIND_PRACTICE_Q,
    KIND_PRACTICE_A,
    KIND_STRUCTURED,
    SOURCE_CHAT,
    SOURCE_STRUCTURED,
    artifact_kind_to_item_kind,
    structured_generation_id,
)

def test_artifact_kind_map():
    assert artifact_kind_to_item_kind("knowledge_pdf") == KIND_KNOWLEDGE
    assert artifact_kind_to_item_kind("pdf_question") == KIND_PRACTICE_Q
    assert artifact_kind_to_item_kind("pdf_answer") == KIND_PRACTICE_A
    assert artifact_kind_to_item_kind("markdown") is None

def test_structured_generation_id_stable():
    assert structured_generation_id("paper-a", 3) == "paper-a:3"

def test_source_constants():
    assert SOURCE_CHAT == "chat_generation"
    assert SOURCE_STRUCTURED == "structured_confirm"
    assert KIND_STRUCTURED == "structured_question"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_governance_kinds.py -v`

Expected: FAIL `ModuleNotFoundError: app.services.governance_kinds`

- [ ] **Step 3: Write minimal implementation**

`backend/app/services/governance_kinds.py`:

```python
from __future__ import annotations

KIND_KNOWLEDGE = "knowledge_explainer"
KIND_PRACTICE_Q = "practice_questions"
KIND_PRACTICE_A = "practice_answers"
KIND_STRUCTURED = "structured_question"

BANK_KINDS = (KIND_STRUCTURED, KIND_KNOWLEDGE, KIND_PRACTICE_Q, KIND_PRACTICE_A)

SOURCE_CHAT = "chat_generation"
SOURCE_STRUCTURED = "structured_confirm"

STATUS_PENDING = "pending_review"
STATUS_PARTIAL = "partial"
STATUS_APPROVED = "approved"
STATUS_REJECTED = "rejected"
STATUS_MISSING = "missing"

_ARTIFACT_TO_ITEM = {
    "knowledge_pdf": KIND_KNOWLEDGE,
    "pdf_question": KIND_PRACTICE_Q,
    "pdf_answer": KIND_PRACTICE_A,
}


def artifact_kind_to_item_kind(artifact_kind: str) -> str | None:
    return _ARTIFACT_TO_ITEM.get((artifact_kind or "").strip())


def structured_generation_id(paper_id: str, structured_version: int) -> str:
    return f"{paper_id}:{int(structured_version)}"
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_governance_kinds.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/governance_kinds.py backend/tests/test_governance_kinds.py
git commit -m "feat: add governance item kind constants for intake gate."
```

---

### Task 2: ORM 表 + SQLite 建表迁移

**Files:**
- Modify: `backend/app/db/models.py`（在 `Artifact` 类之后插入两表）
- Modify: `backend/app/db/migrate.py`（文件末尾追加）
- Modify: `backend/app/db/init_db.py`
- Create: `backend/tests/test_governance_tables.py`

- [ ] **Step 1: Write the failing test**

```python
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text

from app.main import app
from app.db.sync_session import sync_session


def test_governance_tables_exist():
    with TestClient(app):
        with sync_session() as s:
            insp = inspect(s.bind)
            assert insp.has_table("governance_groups")
            assert insp.has_table("governance_items")
            cols_g = {c["name"] for c in insp.get_columns("governance_groups")}
            cols_i = {c["name"] for c in insp.get_columns("governance_items")}
            assert "generation_id" in cols_g
            assert "question_asset_id" in cols_i
            s.execute(
                text(
                    "INSERT INTO governance_groups "
                    "(id, source, status, conversation_id, paper_id, generation_id) "
                    "VALUES ('g1','chat_generation','pending_review','c1','p1','gen-1')"
                )
            )
            s.commit()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_governance_tables.py -v`

Expected: FAIL `has_table("governance_groups")` is False

- [ ] **Step 3: Write models + migrate + init**

在 `backend/app/db/models.py` 的 `Artifact` 类后追加：

```python
class GovernanceGroup(Base):
    __tablename__ = "governance_groups"
    __table_args__ = (
        UniqueConstraint("source", "generation_id", name="uq_gov_group_source_generation"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    source: Mapped[str] = mapped_column(String(32), index=True)
    status: Mapped[str] = mapped_column(String(32), default="pending_review", index=True)
    conversation_id: Mapped[str] = mapped_column(String(36), ForeignKey("conversations.id"), index=True)
    paper_id: Mapped[str] = mapped_column(String(36), ForeignKey("exam_papers.id"), index=True)
    knowledge_point_key: Mapped[str | None] = mapped_column(String(256), nullable=True)
    generation_id: Mapped[str] = mapped_column(String(128), index=True)
    reject_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    config_snapshot_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    items: Mapped[list["GovernanceItem"]] = relationship(back_populates="group")


class GovernanceItem(Base):
    __tablename__ = "governance_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    group_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("governance_groups.id"), index=True
    )
    kind: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(32), default="pending_review", index=True)
    artifact_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("artifacts.id"), nullable=True, index=True
    )
    question_asset_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("question_assets.id"), nullable=True, index=True
    )
    preview_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    reject_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    group: Mapped["GovernanceGroup"] = relationship(back_populates="items")
```

`backend/app/db/migrate.py` 末尾：

```python
def apply_sqlite_governance_tables(connection: Connection) -> None:
    connection.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS governance_groups (
                id VARCHAR(36) PRIMARY KEY,
                source VARCHAR(32) NOT NULL,
                status VARCHAR(32) DEFAULT 'pending_review',
                conversation_id VARCHAR(36) NOT NULL,
                paper_id VARCHAR(36) NOT NULL,
                knowledge_point_key VARCHAR(256),
                generation_id VARCHAR(128) NOT NULL,
                reject_reason TEXT,
                config_snapshot_json TEXT,
                created_at DATETIME,
                updated_at DATETIME
            )
            """
        )
    )
    connection.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS governance_items (
                id VARCHAR(36) PRIMARY KEY,
                group_id VARCHAR(36) NOT NULL,
                kind VARCHAR(64) NOT NULL,
                status VARCHAR(32) DEFAULT 'pending_review',
                artifact_id VARCHAR(36),
                question_asset_id VARCHAR(36),
                preview_text TEXT,
                reject_reason TEXT,
                created_at DATETIME,
                updated_at DATETIME
            )
            """
        )
    )
    connection.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_gov_group_source_generation "
            "ON governance_groups(source, generation_id)"
        )
    )
```

`init_db.py`：import `apply_sqlite_governance_tables`，在 anthology 迁移之后 `await conn.run_sync(apply_sqlite_governance_tables)`。`create_all` 会在新库建表；该函数保证旧库也能建。

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_governance_tables.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/db/models.py backend/app/db/migrate.py backend/app/db/init_db.py backend/tests/test_governance_tables.py
git commit -m "feat: add governance group and item tables."
```

---

### Task 3: 预览文本（失败为空）

**Files:**
- Create: `backend/app/services/governance_preview.py`
- Create: `backend/tests/test_governance_preview.py`

- [ ] **Step 1: Write the failing test**

```python
from app.services.governance_preview import (
    preview_from_knowledge_json,
    preview_from_question_asset,
    preview_from_practice_json,
)

def test_knowledge_preview_uses_point_names():
    raw = {
        "theme_title": "一元方程",
        "knowledge_points": [{"key": "k1", "name": "移项", "summary": "把项换边"}],
        "mappings": [],
    }
    text = preview_from_knowledge_json(raw)
    assert "一元方程" in text
    assert "移项" in text

def test_knowledge_preview_bad_json_empty():
    assert preview_from_knowledge_json(None) == ""
    assert preview_from_knowledge_json({"nope": 1}) == ""

def test_structured_preview_joins_stem_options_answer():
    text = preview_from_question_asset(
        stem="1+1=?",
        options=["2", "3"],
        answer="2",
    )
    assert "1+1=?" in text
    assert "2" in text

def test_practice_json_preview():
    data = {"questions": [{"stem": "计算", "answer": "4"}]}
    q = preview_from_practice_json(data, answers=False)
    a = preview_from_practice_json(data, answers=True)
    assert "计算" in q
    assert "4" in a
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_governance_preview.py -v`

Expected: FAIL import

- [ ] **Step 3: Write implementation**

```python
from __future__ import annotations

from typing import Any


def preview_from_knowledge_json(raw: Any) -> str:
    if not isinstance(raw, dict):
        return ""
    try:
        title = str(raw.get("theme_title") or "").strip()
        lines = [title] if title else []
        for kp in raw.get("knowledge_points") or []:
            if not isinstance(kp, dict):
                continue
            name = str(kp.get("name") or kp.get("key") or "").strip()
            summary = str(kp.get("summary") or "").strip()
            if name:
                lines.append(name)
            if summary:
                lines.append(summary)
        return "\n".join(lines).strip()[:20_000]
    except Exception:
        return ""


def preview_from_question_asset(
    *,
    stem: str | None,
    options: list[str] | None,
    answer: str | None,
) -> str:
    parts = [str(stem or "").strip()]
    for o in options or []:
        if str(o).strip():
            parts.append(str(o).strip())
    if answer:
        parts.append(str(answer).strip())
    return "\n".join(p for p in parts if p)[:20_000]


def preview_from_practice_json(raw: Any, *, answers: bool) -> str:
    if not isinstance(raw, dict):
        return ""
    try:
        lines: list[str] = []
        for q in raw.get("questions") or []:
            if not isinstance(q, dict):
                continue
            stem = str(q.get("stem") or "").strip()
            if stem:
                lines.append(stem)
            if answers:
                ans = str(q.get("answer") or "").strip()
                if ans:
                    lines.append(ans)
        return "\n".join(lines).strip()[:20_000]
    except Exception:
        return ""
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_governance_preview.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/governance_preview.py backend/tests/test_governance_preview.py
git commit -m "feat: add governance preview text helpers."
```

---

### Task 4: 聊天落盘登记组

**Files:**
- Create: `backend/app/services/governance_intake.py`
- Create: `backend/tests/test_governance_intake.py`

- [ ] **Step 1: Write the failing test**

在 `test_governance_intake.py`：

```python
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.models import Artifact, Conversation, ExamPaper, GovernanceGroup, GovernanceItem
from app.db.sync_session import sync_session
from app.main import app
from app.services.governance_kinds import KIND_PRACTICE_A, KIND_PRACTICE_Q, SOURCE_CHAT, STATUS_MISSING
from app.services.governance_intake import record_chat_generation


def _paper(client: TestClient) -> tuple[str, str]:
    cid = client.post("/api/conversations").json()["conversation_id"]
    with sync_session() as s:
        p = ExamPaper(conversation_id=cid, source_type="test", display_name="卷甲")
        s.add(p)
        s.commit()
        return cid, p.id


def test_practice_qa_one_group_two_items():
    with TestClient(app) as client:
        cid, pid = _paper(client)
        with sync_session() as s:
            p = s.get(ExamPaper, pid)
            arts = []
            for kind, path in (("pdf_question", "/tmp/q.pdf"), ("pdf_answer", "/tmp/a.pdf")):
                a = Artifact(
                    paper_id=pid,
                    kind=kind,
                    path=path,
                    knowledge_point_key="kp1",
                    display_name=kind,
                    config_snapshot_json={"generation_id": "gen-1", "output_mode": "questions_and_answers"},
                )
                s.add(a)
                arts.append(a)
            s.flush()
            gid = record_chat_generation(
                s,
                paper=p,
                generation_id="gen-1",
                artifacts=arts,
                intended_kinds=(KIND_PRACTICE_Q, KIND_PRACTICE_A),
                knowledge_point_key="kp1",
                snapshot={"output_mode": "questions_and_answers"},
            )
            s.commit()
        with sync_session() as s:
            g = s.get(GovernanceGroup, gid)
            assert g.source == SOURCE_CHAT
            assert g.conversation_id == cid
            items = list(s.scalars(select(GovernanceItem).where(GovernanceItem.group_id == gid)))
            kinds = {i.kind: i.status for i in items}
            assert kinds[KIND_PRACTICE_Q] == "pending_review"
            assert kinds[KIND_PRACTICE_A] == "pending_review"


def test_questions_only_marks_answer_missing():
    with TestClient(app) as client:
        _cid, pid = _paper(client)
        with sync_session() as s:
            p = s.get(ExamPaper, pid)
            a = Artifact(paper_id=pid, kind="pdf_question", path="/tmp/q.pdf", knowledge_point_key="kp1")
            s.add(a)
            s.flush()
            gid = record_chat_generation(
                s,
                paper=p,
                generation_id="gen-qo",
                artifacts=[a],
                intended_kinds=(KIND_PRACTICE_Q, KIND_PRACTICE_A),
                knowledge_point_key="kp1",
                snapshot={"output_mode": "questions_only"},
            )
            s.commit()
        with sync_session() as s:
            items = list(s.scalars(select(GovernanceItem).where(GovernanceItem.group_id == gid)))
            by = {i.kind: i.status for i in items}
            assert by[KIND_PRACTICE_Q] == "pending_review"
            assert by[KIND_PRACTICE_A] == STATUS_MISSING
            assert all(i.artifact_id is None for i in items if i.kind == KIND_PRACTICE_A)


def test_same_generation_updates_not_second_group():
    with TestClient(app) as client:
        _cid, pid = _paper(client)
        with sync_session() as s:
            p = s.get(ExamPaper, pid)
            a1 = Artifact(paper_id=pid, kind="pdf_question", path="/tmp/q1.pdf", knowledge_point_key="kp1")
            s.add(a1)
            s.flush()
            g1 = record_chat_generation(
                s, paper=p, generation_id="gen-u", artifacts=[a1],
                intended_kinds=(KIND_PRACTICE_Q,), knowledge_point_key="kp1", snapshot={},
            )
            a2 = Artifact(paper_id=pid, kind="pdf_question", path="/tmp/q2.pdf", knowledge_point_key="kp1")
            s.add(a2)
            s.flush()
            g2 = record_chat_generation(
                s, paper=p, generation_id="gen-u", artifacts=[a2],
                intended_kinds=(KIND_PRACTICE_Q,), knowledge_point_key="kp1", snapshot={},
            )
            s.commit()
            assert g1 == g2
            n = s.scalar(select(GovernanceGroup).where(GovernanceGroup.generation_id == "gen-u"))
            groups = list(s.scalars(select(GovernanceGroup).where(GovernanceGroup.generation_id == "gen-u")))
            assert len(groups) == 1
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_governance_intake.py::test_practice_qa_one_group_two_items -v`

Expected: FAIL import `record_chat_generation`

- [ ] **Step 3: Implement `record_chat_generation`**

`governance_intake.py` 先只实现聊天路径（结构化函数下一步再加，本任务文件里先占 `sync_structured_group` 空实现会让后续测试失败，因此本任务 **不要** 导出未完成的结构化函数）。

```python
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Iterable, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Artifact, ExamPaper, GovernanceGroup, GovernanceItem
from app.services.governance_kinds import (
    SOURCE_CHAT,
    STATUS_MISSING,
    STATUS_PENDING,
    artifact_kind_to_item_kind,
)
from app.services.governance_preview import preview_from_knowledge_json, preview_from_practice_json


def record_chat_generation(
    session: Session,
    *,
    paper: ExamPaper,
    generation_id: str,
    artifacts: Sequence[Artifact],
    intended_kinds: Iterable[str],
    knowledge_point_key: str | None,
    snapshot: dict[str, Any] | None,
) -> str:
    gid = (generation_id or "").strip()
    if not gid:
        raise ValueError("generation_id required")
    now = datetime.utcnow()
    group = session.scalar(
        select(GovernanceGroup).where(
            GovernanceGroup.source == SOURCE_CHAT,
            GovernanceGroup.generation_id == gid,
        )
    )
    if group is None:
        group = GovernanceGroup(
            id=str(uuid.uuid4()),
            source=SOURCE_CHAT,
            status=STATUS_PENDING,
            conversation_id=paper.conversation_id,
            paper_id=paper.id,
            knowledge_point_key=(knowledge_point_key or None),
            generation_id=gid,
            config_snapshot_json=dict(snapshot or {}),
            created_at=now,
            updated_at=now,
        )
        session.add(group)
        session.flush()
    else:
        group.updated_at = now
        if snapshot:
            group.config_snapshot_json = {**(group.config_snapshot_json or {}), **snapshot}

    existing = {
        it.kind: it
        for it in session.scalars(
            select(GovernanceItem).where(GovernanceItem.group_id == group.id)
        ).all()
    }
    by_item_kind: dict[str, Artifact] = {}
    for art in artifacts:
        ik = artifact_kind_to_item_kind(art.kind)
        if ik:
            by_item_kind[ik] = art

    intended = list(dict.fromkeys(intended_kinds))
    for kind in intended:
        art = by_item_kind.get(kind)
        row = existing.get(kind)
        if row is None:
            row = GovernanceItem(
                id=str(uuid.uuid4()),
                group_id=group.id,
                kind=kind,
                status=STATUS_PENDING if art is not None else STATUS_MISSING,
                created_at=now,
                updated_at=now,
            )
            session.add(row)
            existing[kind] = row
        if art is not None:
            row.artifact_id = art.id
            row.status = STATUS_PENDING
            row.preview_text = _preview_for_chat(paper, kind)
        else:
            if row.status != STATUS_APPROVED:
                row.status = STATUS_MISSING
                row.artifact_id = None
        row.updated_at = now
    session.flush()
    return group.id


def _preview_for_chat(paper: ExamPaper, kind: str) -> str:
    from app.services.governance_kinds import KIND_KNOWLEDGE, KIND_PRACTICE_A, KIND_PRACTICE_Q

    if kind == KIND_KNOWLEDGE:
        return preview_from_knowledge_json(paper.knowledge_analysis_json)
    if kind in (KIND_PRACTICE_Q, KIND_PRACTICE_A):
        return preview_from_practice_json(None, answers=(kind == KIND_PRACTICE_A))
    return ""
```

说明：练习 JSON 旁路文件本任务不解析（预览可空，规格允许）。后续若磁盘有 `practice_*.json` 再接到 `_preview_for_chat`，不是本任务范围。

- [ ] **Step 4: Run tests**

Run: `python -m pytest tests/test_governance_intake.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/governance_intake.py backend/tests/test_governance_intake.py
git commit -m "feat: register chat artifacts into governance groups."
```

---

### Task 5: 结构化确认同步组（重建后一律 pending）

**Files:**
- Modify: `backend/app/services/governance_intake.py`
- Modify: `backend/tests/test_governance_intake.py`
- Modify: `backend/app/services/question_assets.py`

- [ ] **Step 1: Write the failing test**

追加到 `test_governance_intake.py`：

```python
from app.db.models import QuestionAsset
from app.services.governance_intake import sync_structured_group
from app.services.governance_kinds import KIND_STRUCTURED, SOURCE_STRUCTURED, structured_generation_id


def test_sync_structured_group_one_item_per_question():
    with TestClient(app) as client:
        cid = client.post("/api/conversations").json()["conversation_id"]
        parsed = {
            "title": "t",
            "sections": [{
                "title": "一",
                "questions": [
                    {"order_index": 1, "qtype": "单选", "stem": "题1", "options": ["A"], "blocks": []},
                    {"order_index": 2, "qtype": "填空", "stem": "题2", "options": [], "blocks": []},
                ],
            }],
        }
        with sync_session() as s:
            p = ExamPaper(
                conversation_id=cid,
                source_type="test",
                display_name="卷甲",
                structured_confirm_status="confirmed",
                structured_version=1,
                parsed_json=parsed,
                alignment_json={"subject": "数学", "grade_min": "初二", "grade_max": "初二"},
            )
            s.add(p)
            s.commit()
            pid = p.id
        from app.services.question_assets import rebuild_question_assets_for_paper_id
        n = rebuild_question_assets_for_paper_id(pid)
        assert n == 2
        with sync_session() as s:
            p = s.get(ExamPaper, pid)
            gid = sync_structured_group(s, paper=p)
            s.commit()
            items = list(s.scalars(select(GovernanceItem).where(GovernanceItem.group_id == gid)))
            assert len(items) == 2
            assert all(i.kind == KIND_STRUCTURED for i in items)
            assert all(i.status == "pending_review" for i in items)
            assets = list(s.scalars(select(QuestionAsset).where(QuestionAsset.paper_id == pid)))
            assert all(a.review_status == "pending_review" for a in assets)
            g = s.get(GovernanceGroup, gid)
            assert g.source == SOURCE_STRUCTURED
            assert g.generation_id == structured_generation_id(pid, 1)


def test_sync_structured_group_inplace_same_generation():
    with TestClient(app) as client:
        cid = client.post("/api/conversations").json()["conversation_id"]
        parsed = {
            "title": "t",
            "sections": [{
                "title": "一",
                "questions": [
                    {"order_index": 1, "qtype": "单选", "stem": "题1", "options": ["A"], "blocks": []},
                ],
            }],
        }
        with sync_session() as s:
            p = ExamPaper(
                conversation_id=cid, source_type="test",
                structured_confirm_status="confirmed", structured_version=1,
                parsed_json=parsed,
                alignment_json={"subject": "数学", "grade_min": "初一", "grade_max": "初一"},
            )
            s.add(p)
            s.commit()
            pid = p.id
        from app.services.question_assets import rebuild_question_assets_for_paper_id
        rebuild_question_assets_for_paper_id(pid)
        with sync_session() as s:
            p = s.get(ExamPaper, pid)
            g1 = sync_structured_group(s, paper=p)
            g2 = sync_structured_group(s, paper=p)
            s.commit()
            assert g1 == g2
            groups = list(
                s.scalars(
                    select(GovernanceGroup).where(
                        GovernanceGroup.paper_id == pid,
                        GovernanceGroup.source == SOURCE_STRUCTURED,
                    )
                )
            )
            assert len(groups) == 1
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_governance_intake.py::test_sync_structured_group_one_item_per_question -v`

Expected: FAIL import `sync_structured_group`

- [ ] **Step 3: Implement `sync_structured_group` and call it from rebuild**

`sync_structured_group`：

1. `generation_id = structured_generation_id(paper.id, paper.structured_version)`
2. 查找或插入 `SOURCE_STRUCTURED` 组；`status=pending_review`；`reject_reason=None`；snapshot 可写 `alignment_json` 摘要。
3. 删除该组旧 `GovernanceItem` 行。
4. 对该卷该 version 的每个 `QuestionAsset`：`review_status=pending_review`，插入 item（`kind=structured_question`，`preview_text` 用 `preview_from_question_asset`）。
5. 返回 `group.id`。

在 `rebuild_question_assets_for_paper_sync` 末尾、`return len(payloads)` 前：

```python
from app.services.governance_intake import sync_structured_group
sync_structured_group(session, paper=paper)
```

`rebuild` 删除旧 `QuestionAsset` 时，先删指向这些 asset 的 `GovernanceItem`（FK），或 `sync` 在 rebuild 插入新行之后跑（此时旧 asset 已删）。若 FK 在 delete asset 时报错：在 `question_assets.py` 的 `delete(QuestionAsset)` **之前** 删除 `GovernanceItem` where `question_asset_id in to_del`。

- [ ] **Step 4: Run tests**

Run: `python -m pytest tests/test_governance_intake.py -v`

Expected: PASS。另跑 `python -m pytest tests/test_multi_paper_analysis.py::test_confirm_syncs_question_assets_and_multi_paper_analysis -v` 应仍 PASS（confirm 仍写题目行）。

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/governance_intake.py backend/app/services/question_assets.py backend/tests/test_governance_intake.py
git commit -m "feat: sync structured confirm into a pending governance group."
```

---

### Task 6: 通过 / 驳回与组状态

**Files:**
- Create: `backend/app/services/governance_review.py`
- Create: `backend/tests/test_governance_review.py`

- [ ] **Step 1: Write the failing test**

```python
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.models import Artifact, ExamPaper, GovernanceGroup, GovernanceItem, QuestionAsset
from app.db.sync_session import sync_session
from app.main import app
from app.services.governance_intake import record_chat_generation, sync_structured_group
from app.services.governance_kinds import KIND_PRACTICE_A, KIND_PRACTICE_Q, KIND_STRUCTURED, STATUS_APPROVED, STATUS_MISSING, STATUS_REJECTED
from app.services.governance_review import (
    approve_group,
    approve_item,
    recompute_group_status,
    reject_group,
    reject_item,
)
from app.services.question_assets import rebuild_question_assets_for_paper_id


def _cid_pid():
    with TestClient(app) as client:
        cid = client.post("/api/conversations").json()["conversation_id"]
    with sync_session() as s:
        p = ExamPaper(conversation_id=cid, source_type="test", display_name="卷")
        s.add(p)
        s.commit()
        return cid, p.id


def test_approve_chat_group_skips_missing():
    _cid, pid = _cid_pid()
    with sync_session() as s:
        p = s.get(ExamPaper, pid)
        a = Artifact(paper_id=pid, kind="pdf_question", path="/tmp/q.pdf", knowledge_point_key="k")
        s.add(a)
        s.flush()
        gid = record_chat_generation(
            s, paper=p, generation_id="g-m", artifacts=[a],
            intended_kinds=(KIND_PRACTICE_Q, KIND_PRACTICE_A),
            knowledge_point_key="k", snapshot={},
        )
        approve_group(s, group_id=gid)
        s.commit()
        g = s.get(GovernanceGroup, gid)
        assert g.status == STATUS_APPROVED
        items = list(s.scalars(select(GovernanceItem).where(GovernanceItem.group_id == gid)))
        by = {i.kind: i.status for i in items}
        assert by[KIND_PRACTICE_Q] == STATUS_APPROVED
        assert by[KIND_PRACTICE_A] == STATUS_MISSING


def test_reject_chat_keeps_artifact_row():
    _cid, pid = _cid_pid()
    with sync_session() as s:
        p = s.get(ExamPaper, pid)
        a = Artifact(paper_id=pid, kind="pdf_question", path="/tmp/keep.pdf", knowledge_point_key="k")
        s.add(a)
        s.flush()
        aid = a.id
        gid = record_chat_generation(
            s, paper=p, generation_id="g-r", artifacts=[a],
            intended_kinds=(KIND_PRACTICE_Q,), knowledge_point_key="k", snapshot={},
        )
        reject_group(s, group_id=gid, reason="题干错")
        s.commit()
        g = s.get(GovernanceGroup, gid)
        assert g.status == STATUS_REJECTED
        assert g.reject_reason == "题干错"
        assert s.get(Artifact, aid) is not None
        assert s.get(Artifact, aid).path == "/tmp/keep.pdf"


def test_reject_group_requires_reason():
    _cid, pid = _cid_pid()
    with sync_session() as s:
        p = s.get(ExamPaper, pid)
        a = Artifact(paper_id=pid, kind="pdf_question", path="/tmp/q.pdf")
        s.add(a)
        s.flush()
        gid = record_chat_generation(
            s, paper=p, generation_id="g-nr", artifacts=[a],
            intended_kinds=(KIND_PRACTICE_Q,), knowledge_point_key=None, snapshot={},
        )
        with pytest.raises(ValueError):
            reject_group(s, group_id=gid, reason="  ")


def test_structured_partial_and_item_reject():
    with TestClient(app) as client:
        cid = client.post("/api/conversations").json()["conversation_id"]
        parsed = {
            "title": "t",
            "sections": [{
                "title": "一",
                "questions": [
                    {"order_index": 1, "qtype": "单选", "stem": "题1", "options": ["A"], "blocks": []},
                    {"order_index": 2, "qtype": "填空", "stem": "题2", "options": [], "blocks": []},
                ],
            }],
        }
        with sync_session() as s:
            p = ExamPaper(
                conversation_id=cid, source_type="test",
                structured_confirm_status="confirmed", structured_version=1,
                parsed_json=parsed,
                alignment_json={"subject": "数学", "grade_min": "初二", "grade_max": "初二"},
            )
            s.add(p)
            s.commit()
            pid = p.id
        rebuild_question_assets_for_paper_id(pid)
        with sync_session() as s:
            p = s.get(ExamPaper, pid)
            gid = sync_structured_group(s, paper=p)
            items = list(s.scalars(select(GovernanceItem).where(GovernanceItem.group_id == gid)))
            items.sort(key=lambda i: i.id)
            approve_item(s, item_id=items[0].id)
            reject_item(s, item_id=items[1].id, reason="超纲")
            s.commit()
            g = s.get(GovernanceGroup, gid)
            assert g.status == "partial"
            qa0 = s.get(QuestionAsset, items[0].question_asset_id)
            qa1 = s.get(QuestionAsset, items[1].question_asset_id)
            assert qa0.review_status == STATUS_APPROVED
            assert qa1.review_status == STATUS_REJECTED
```

另测：对 `missing` 调 `approve_item` 抛 `ValueError`；聊天组成员调 `approve_item` 抛 `ValueError`。

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_governance_review.py::test_approve_chat_group_skips_missing -v`

Expected: FAIL import

- [ ] **Step 3: Implement review helpers**

`recompute_group_status(group, items)`：

- 忽略 `missing` 后看其余：全 approved → approved；全 rejected → rejected；有 pending 且（有 approved 或 rejected）→ partial；全 pending → pending_review；approved+rejected 无 pending → partial。

`approve_group`：聊天或结构化：非 missing → approved，同步 `QuestionAsset.review_status`（仅 structured）。幂等。

`reject_group`：reason strip 非空否则 `ValueError("请填写驳回原因")`；非 missing → rejected。

`approve_item` / `reject_item`：仅 `kind==structured_question`；missing → `ValueError`；聊天 kind → `ValueError("聊天组请整组审核")`。

- [ ] **Step 4: Run tests**

Run: `python -m pytest tests/test_governance_review.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/governance_review.py backend/tests/test_governance_review.py
git commit -m "feat: approve and reject governance groups without deleting files."
```

---

### Task 7: 治理 HTTP API

**Files:**
- Modify: `backend/app/models/schemas.py`
- Create: `backend/app/services/governance_query.py`
- Create: `backend/app/api/governance.py`
- Modify: `backend/app/main.py`
- Create: `backend/tests/test_governance_api.py`

- [ ] **Step 1: Write the failing test**

```python
from fastapi.testclient import TestClient

from app.db.models import Artifact, ExamPaper
from app.db.sync_session import sync_session
from app.main import app
from app.services.governance_intake import record_chat_generation
from app.services.governance_kinds import KIND_PRACTICE_Q


def test_list_default_pending_and_detail_has_trace():
    with TestClient(app) as client:
        cid = client.post("/api/conversations").json()["conversation_id"]
        with sync_session() as s:
            p = ExamPaper(conversation_id=cid, source_type="test", display_name="卷甲")
            s.add(p)
            s.commit()
            pid = p.id
            a = Artifact(paper_id=pid, kind="pdf_question", path="/tmp/q.pdf", knowledge_point_key="kp1")
            s.add(a)
            s.flush()
            record_chat_generation(
                s, paper=p, generation_id="api-1", artifacts=[a],
                intended_kinds=(KIND_PRACTICE_Q,), knowledge_point_key="kp1",
                snapshot={"difficulty": "medium"},
            )
            s.commit()
        lst = client.get("/api/governance/groups")
        assert lst.status_code == 200
        body = lst.json()
        assert body["total"] >= 1
        gid = body["items"][0]["id"]
        assert body["items"][0]["status"] in ("pending_review", "partial")
        d = client.get(f"/api/governance/groups/{gid}")
        assert d.status_code == 200
        det = d.json()
        assert det["conversation_id"] == cid
        assert det["paper_id"] == pid
        assert det["knowledge_point_key"] == "kp1"
        assert det["config_snapshot"]["difficulty"] == "medium"
        assert det["items"][0]["kind"] == KIND_PRACTICE_Q
        ap = client.post(f"/api/governance/groups/{gid}/approve")
        assert ap.status_code == 200
        lst2 = client.get("/api/governance/groups")
        ids = [x["id"] for x in lst2.json()["items"]]
        assert gid not in ids
        lst3 = client.get("/api/governance/groups", params={"status": "approved"})
        assert gid in [x["id"] for x in lst3.json()["items"]]


def test_reject_400_without_reason():
    with TestClient(app) as client:
        cid = client.post("/api/conversations").json()["conversation_id"]
        with sync_session() as s:
            p = ExamPaper(conversation_id=cid, source_type="test")
            s.add(p)
            s.commit()
            a = Artifact(paper_id=p.id, kind="pdf_question", path="/tmp/q.pdf")
            s.add(a)
            s.flush()
            gid = record_chat_generation(
                s, paper=p, generation_id="api-2", artifacts=[a],
                intended_kinds=(KIND_PRACTICE_Q,), knowledge_point_key=None, snapshot={},
            )
            s.commit()
        r = client.post(f"/api/governance/groups/{gid}/reject", json={"reason": "  "})
        assert r.status_code == 400
```

再写：`POST /api/governance/items/{id}/approve` 对聊天成员 → 400。

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_governance_api.py::test_list_default_pending_and_detail_has_trace -v`

Expected: FAIL 404 on `/api/governance/groups`

- [ ] **Step 3: Implement API**

schemas（追加）：

```python
class GovernanceItemDTO(BaseModel):
    id: str
    kind: str
    status: str
    preview_text: str = ""
    download_url: str = ""
    reject_reason: str | None = None
    artifact_id: str | None = None
    question_asset_id: str | None = None

class GovernanceGroupListItem(BaseModel):
    id: str
    source: str
    status: str
    paper_id: str
    paper_name: str = ""
    knowledge_point_key: str | None = None
    kinds_summary: list[str] = Field(default_factory=list)
    created_at: str | None = None

class GovernanceGroupListResponse(BaseModel):
    items: list[GovernanceGroupListItem] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 20

class GovernanceGroupDetail(GovernanceGroupListItem):
    conversation_id: str
    generation_id: str
    config_snapshot: dict[str, Any] = Field(default_factory=dict)
    reject_reason: str | None = None
    items: list[GovernanceItemDTO] = Field(default_factory=list)

class GovernanceRejectBody(BaseModel):
    reason: str = ""
```

`download_url`：复用 `chat._artifact_url` 逻辑（抽到 `app/services/artifact_url.py` 若为避免循环导入；否则在 `governance_query.py` 复制 8 行 `export-files` 相对路径）。

`GET /api/governance/groups`：`status` 缺省过滤 `pending_review` **或** `partial`（SQL `in_`）。可选 `source`、`paper_id`、分页。

`POST .../approve` `POST .../reject` `POST /api/governance/items/{id}/approve|reject` 调 Task 6 函数，`ValueError` → 400 中文。

`main.py`: `app.include_router(governance_router)`。

默认用户头与题库相同。

- [ ] **Step 4: Run tests**

Run: `python -m pytest tests/test_governance_api.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/models/schemas.py backend/app/services/governance_query.py backend/app/api/governance.py backend/app/main.py backend/tests/test_governance_api.py
git commit -m "feat: add governance queue HTTP API."
```

---

### Task 8: 工具落盘写入 generation_id 并登记

**Files:**
- Modify: `backend/app/agent/tools.py`（`store_drafted_practice`、`_replace_knowledge_pdf_artifact`、`generate_chunk_practice_pdf*` / `run_knowledge_analysis` 入口）
- Modify: `backend/tests/test_governance_intake.py` 或新建 `backend/tests/test_governance_tool_hook.py`

不要真跑 PDF 渲染。测法：抽一层可单测的包装，或在 `store_drafted_practice` 里对已存在文件的路径短测。更稳：把「add artifacts + intake」提成 `commit_practice_artifacts(...)`，工具调用它。

- [ ] **Step 1: Write the failing test**

```python
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.models import Artifact, ExamPaper, GovernanceGroup
from app.db.sync_session import sync_session
from app.main import app
from app.services.governance_kinds import SOURCE_CHAT
from app.agent.tools import commit_practice_artifacts


def test_commit_practice_artifacts_sets_generation_and_group(tmp_path):
    q = tmp_path / "q.pdf"
    a = tmp_path / "a.pdf"
    q.write_bytes(b"%PDF")
    a.write_bytes(b"%PDF")
    with TestClient(app) as client:
        cid = client.post("/api/conversations").json()["conversation_id"]
        with sync_session() as s:
            p = ExamPaper(conversation_id=cid, source_type="test")
            s.add(p)
            s.commit()
            pid = p.id
            p = s.get(ExamPaper, pid)
            gen = commit_practice_artifacts(
                s,
                paper=p,
                knowledge_point_key="kp1",
                question_path=q,
                answer_path=a,
                output_mode="questions_and_answers",
                display_q="练习",
                display_a="答案",
                source_tool="generate_chunk_practice_pdf",
                snapshot={"difficulty": "medium"},
                generation_id="fixed-gen",
            )
            s.commit()
            assert gen == "fixed-gen"
            arts = list(s.scalars(select(Artifact).where(Artifact.paper_id == pid)))
            assert {x.kind for x in arts} == {"pdf_question", "pdf_answer"}
            assert all((x.config_snapshot_json or {}).get("generation_id") == "fixed-gen" for x in arts)
            g = s.scalar(select(GovernanceGroup).where(GovernanceGroup.generation_id == "fixed-gen"))
            assert g is not None
            assert g.source == SOURCE_CHAT
```

`questions_only`：`answer_path=None` → 答案 missing。

知识 PDF：`commit_knowledge_artifact(session, paper, pdf_path, generation_id)` 只在文件存在时登记 `knowledge_explainer`；intended_kinds 仅说明。

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_governance_tool_hook.py -v`

Expected: FAIL import `commit_practice_artifacts`

- [ ] **Step 3: Implement hooks and call from existing functions**

在 `store_drafted_practice`：生成 `generation_id = str(uuid.uuid4())`（若 `config_extra` 已带则用已有），写入 `base_snap["generation_id"]`，`session.add` Artifact 后 `session.flush()`，再 `record_chat_generation`。`questions_only` 时 `intended_kinds=(KIND_PRACTICE_Q, KIND_PRACTICE_A)`。

在 `run_knowledge_analysis`：`outcome == "stored"` 且 `_replace_knowledge_pdf_artifact` 之后 flush，再 `record_chat_generation`（`intended_kinds=(KIND_KNOWLEDGE,)`，`knowledge_point_key=None`）。给 knowledge artifact 的 snapshot 写入 `generation_id`。

渲染失败路径 **不得** 调用 record。

- [ ] **Step 4: Run tests**

Run: `python -m pytest tests/test_governance_tool_hook.py tests/test_governance_intake.py -v`

Expected: PASS。现有 `tests/test_knowledge_pdf.py` 若断言 artifact 条数，跑一遍确认未破。

- [ ] **Step 5: Commit**

```bash
git add backend/app/agent/tools.py backend/tests/test_governance_tool_hook.py
git commit -m "feat: enqueue governance items when chat PDFs are stored."
```

---

### Task 9: 题库强制只出已通过（忽略 review 参数）

**Files:**
- Modify: `backend/app/models/schemas.py` — `BankItemDTO`、`QuestionBankListResponse.items`
- Modify: `backend/app/services/question_bank_query.py`
- Modify: `backend/app/api/question_bank_v23.py`
- Create: `backend/tests/test_question_bank_gate.py`

- [ ] **Step 1: Write the failing test**

```python
from fastapi.testclient import TestClient

from app.db.models import ExamPaper
from app.db.sync_session import sync_session
from app.main import app
from app.services.governance_review import approve_item
from app.services.question_assets import rebuild_question_assets_for_paper_id
from sqlalchemy import select
from app.db.models import GovernanceItem


def _confirmed_paper(client, n=2):
    cid = client.post("/api/conversations").json()["conversation_id"]
    qs = [
        {"order_index": i, "qtype": "填空", "stem": f"题{i}", "options": [], "blocks": []}
        for i in range(1, n + 1)
    ]
    parsed = {"title": "t", "sections": [{"title": "一", "questions": qs}]}
    with sync_session() as s:
        p = ExamPaper(
            conversation_id=cid, source_type="test", display_name="卷甲",
            structured_confirm_status="pending", structured_version=1,
            parsed_json=parsed,
            alignment_json={"subject": "数学", "grade_min": "初二", "grade_max": "初二"},
        )
        s.add(p)
        s.commit()
        return cid, p.id


def test_confirm_not_in_bank_until_approve():
    with TestClient(app) as client:
        cid, pid = _confirmed_paper(client)
        r = client.post(f"/api/conversations/{cid}/papers/{pid}/structured/confirm")
        assert r.status_code == 200
        bank = client.get("/api/question-bank")
        assert bank.status_code == 200
        assert bank.json()["total"] == 0
        sneaky = client.get("/api/question-bank", params={"review": "pending_review"})
        assert sneaky.json()["total"] == 0
        with sync_session() as s:
            items = list(s.scalars(select(GovernanceItem).where(GovernanceItem.kind == "structured_question")))
            items.sort(key=lambda x: x.id)
            approve_item(s, item_id=items[0].id)
            s.commit()
            iid = items[0].id
        bank2 = client.get("/api/question-bank")
        assert bank2.json()["total"] == 1
        assert bank2.json()["items"][0]["id"] == iid
        assert bank2.json()["items"][0]["kind"] == "structured_question"
        d = client.get(f"/api/question-bank/{iid}")
        assert d.status_code == 200
        with sync_session() as s:
            pending = list(
                s.scalars(
                    select(GovernanceItem.id).where(
                        GovernanceItem.kind == "structured_question",
                        GovernanceItem.status == "pending_review",
                    )
                )
            )
        hidden = client.get(f"/api/question-bank/{pending[0]}")
        assert hidden.status_code == 404
```

`test_kind_filter_practice`：登记练习组、通过后 `?kind=practice_questions` 能看到，默认 kind 看不到练习。

`test_alignment_save_does_not_approve`：confirm 后 PATCH 对齐（现有 `post_paper_alignment`），题目仍不在题库。

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_question_bank_gate.py::test_confirm_not_in_bank_until_approve -v`

Expected: FAIL `total == 0`（当前 confirm 后题库有题）

- [ ] **Step 3: Implement bank projection**

`BankItemDTO` 字段：`id, kind, group_id, stem, title, subject_label, grade_label, source_paper_name, qtype, review_status, preview_text, download_url, sibling_ids, question_asset_id, created_at`。

`list_bank_items(session, user, kind=KIND_STRUCTURED, **filters)`：

- join `GovernanceItem` status=`approved` 且 kind=参数（缺省 structured_question）。
- structured：join QuestionAsset，沿用科目锁定数理化生、关键词打 stem。
- 聊天 kind：用 group.snapshot / paper.alignment 取科目；不在四科则排除。
- **不要**读取客户端 `review`。

详情：按 item id load，非 approved → None。

`GET /api/question-bank/{id}` 404「未在可用区」。

列表响应改 `items: list[BankItemDTO]`。旧前端字段 `stem` 保留（聊天 kind 用 display_name 填 stem）。

- [ ] **Step 4: Run tests**

Run: `python -m pytest tests/test_question_bank_gate.py -v`

Expected: PASS。若有其它测试打 `/api/question-bank` 并假定未审可见，一并改为先 approve 或改断言。全搜 `question-bank` 测试后修到绿。

- [ ] **Step 5: Commit**

```bash
git add backend/app/models/schemas.py backend/app/services/question_bank_query.py backend/app/api/question_bank_v23.py backend/tests/test_question_bank_gate.py
git commit -m "feat: expose only approved governance items in the question bank."
```

---

### Task 10: PATCH 不得改审核；id 为 item id

**Files:**
- Modify: `backend/app/services/question_patch.py`
- Modify: `backend/app/api/question_bank_v23.py`
- Modify: `backend/tests/test_question_bank_gate.py`

- [ ] **Step 1: Write the failing test**

```python
def test_patch_rejects_review_status_and_requires_approved_item():
    with TestClient(app) as client:
        cid, pid = _confirmed_paper(client, n=1)
        client.post(f"/api/conversations/{cid}/papers/{pid}/structured/confirm")
        with sync_session() as s:
            item = s.scalars(select(GovernanceItem)).first()
            iid = item.id
        bad = client.patch(f"/api/question-bank/{iid}", json={"review_status": "approved"})
        assert bad.status_code in (400, 404)
        with sync_session() as s:
            approve_item(s, item_id=iid)
            s.commit()
        bad2 = client.patch(f"/api/question-bank/{iid}", json={"review_status": "pending_review"})
        assert bad2.status_code == 400
        ok = client.patch(f"/api/question-bank/{iid}", json={"answer": "42"})
        assert ok.status_code == 200
        assert "42" in (ok.json().get("stem") or ok.json().get("preview_text") or "") or ok.json().get("question_asset_id")
```

对未通过 item PATCH → 404。

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_question_bank_gate.py::test_patch_rejects_review_status_and_requires_approved_item -v`

Expected: FAIL（当前 PATCH 用 asset id 且允许 review_status）

- [ ] **Step 3: Minimal implementation**

`apply_question_patch`：若 `body.review_status is not None`：`raise ValueError("审核状态请在治理台修改")`。

API：先 load `GovernanceItem`；非 approved 或非 structured_question → 404/400；再 load asset 做纠错。`ValueError` → 400。

- [ ] **Step 4: Run tests**

Run: `python -m pytest tests/test_question_bank_gate.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/question_patch.py backend/app/api/question_bank_v23.py backend/tests/test_question_bank_gate.py
git commit -m "fix: stop question-bank PATCH from changing review status."
```

---

### Task 11: 存量回填（全部待审）

**Files:**
- Modify: `backend/app/services/governance_intake.py` — `backfill_legacy_governance`
- Modify: `backend/app/db/migrate.py` 或 `init_db.py` 启动时调用一次
- Modify: `backend/tests/test_governance_intake.py`

- [ ] **Step 1: Write the failing test**

```python
def test_backfill_assets_and_artifacts_pending():
    with TestClient(app) as client:
        cid = client.post("/api/conversations").json()["conversation_id"]
        parsed = {
            "title": "t",
            "sections": [{
                "title": "一",
                "questions": [
                    {"order_index": 1, "qtype": "填空", "stem": "旧题", "options": [], "blocks": []},
                ],
            }],
        }
        with sync_session() as s:
            p = ExamPaper(
                conversation_id=cid, source_type="test", display_name="旧卷",
                structured_confirm_status="confirmed", structured_version=1,
                parsed_json=parsed,
                alignment_json={"subject": "数学", "grade_min": "初一", "grade_max": "初一"},
            )
            s.add(p)
            s.flush()
            from app.db.models import QuestionAsset
            qa = QuestionAsset(
                conversation_id=cid, paper_id=p.id, structured_version=1,
                question_order=1, stem="旧题", review_status="approved",
                subject_label="数学", grade_label="初一",
            )
            art = Artifact(paper_id=p.id, kind="knowledge_pdf", path="/tmp/k.pdf")
            s.add_all([qa, art])
            s.commit()
            pid, qid, aid = p.id, qa.id, art.id
        from app.services.governance_intake import backfill_legacy_governance
        with sync_session() as s:
            backfill_legacy_governance(s)
            s.commit()
            qa = s.get(QuestionAsset, qid)
            assert qa.review_status == "pending_review"
            from app.db.models import GovernanceGroup, GovernanceItem
            assert s.scalar(select(GovernanceItem).where(GovernanceItem.question_asset_id == qid))
            gchat = s.scalar(
                select(GovernanceGroup).where(
                    GovernanceGroup.source == "chat_generation",
                    GovernanceGroup.generation_id == aid,
                )
            )
            assert gchat is not None
        bank = client.get("/api/question-bank")
        assert bank.json()["total"] == 0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_governance_intake.py::test_backfill_assets_and_artifacts_pending -v`

Expected: FAIL import 或 total != 0

- [ ] **Step 3: Implement backfill**

- 所有 `question_assets.review_status` 写成 `pending_review`。
- 每个已确认卷 `sync_structured_group`。
- 每个 `knowledge_pdf`/`pdf_question`/`pdf_answer` 若还没有 item 指向该 `artifact_id`：`generation_id=artifact.id`，按 kind 建聊天组（练习题与答案 **不要** 因同考点合并，规格：每个 artifact 一次伪 generation）。
- `init_db` 在迁移后 `run_sync` 调 backfill（幂等：已有 item 的 artifact 跳过）。

- [ ] **Step 4: Run tests**

Run: `python -m pytest tests/test_governance_intake.py::test_backfill_assets_and_artifacts_pending tests/test_question_bank_gate.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/governance_intake.py backend/app/db/init_db.py backend/tests/test_governance_intake.py
git commit -m "feat: backfill legacy bank rows into pending governance groups."
```

---

### Task 12: 治理页

**Files:**
- Modify: `frontend/src/pages/GovernancePage.tsx`

无前端组件单测框架覆盖页面；本任务用类型对齐 API。手动：`npm run build` 在 `frontend/`。

- [ ] **Step 1: 按 API 重写页面**

- `apiGet("/api/governance/groups")` 默认待审。
- source 筛选：全部 / 聊天 / 结构化。
- 点组：`apiGet("/api/governance/groups/"+id)`，成员预览 `MathText` + 若有 `download_url` 则 `<a href>` 下载。
- 聊天组：通过 → `apiPost(.../approve)`；驳回 → `window.prompt("驳回原因")` 空则中止，再 POST `{reason}`。
- 结构化组：顶部本卷全部通过/驳回；每题通过/驳回。
- 空态：「暂无待审组」。

- [ ] **Step 2: Build**

Run: `npm run build`（`frontend/`）

Expected: 编译成功

- [ ] **Step 3: Commit**

```bash
git add frontend/src/pages/GovernancePage.tsx
git commit -m "feat: review governance groups on the governance page."
```

---

### Task 13: 题库可用区类型筛选

**Files:**
- Create: `frontend/src/constants/bankKinds.ts`
- Create: `frontend/src/constants/bankKinds.test.ts`
- Modify: `frontend/src/pages/QuestionBankPage.tsx`

- [ ] **Step 1: Write the failing test**

```typescript
import { describe, expect, it } from "vitest";
import { BANK_KIND_OPTIONS, defaultBankKind } from "./bankKinds";

describe("bankKinds", () => {
  it("defaults to structured questions", () => {
    expect(defaultBankKind).toBe("structured_question");
  });
  it("lists four kinds", () => {
    expect(BANK_KIND_OPTIONS.map((o) => o.value)).toEqual([
      "structured_question",
      "knowledge_explainer",
      "practice_questions",
      "practice_answers",
    ]);
  });
});
```

（若项目用的是 vitest 以外的跑法，看 `frontend/package.json` 的 `test` 脚本，用同一 runner。）

- [ ] **Step 2: Run test to verify it fails**

Expected: FAIL cannot find module

- [ ] **Step 3: Implement constants + page**

```typescript
export const defaultBankKind = "structured_question" as const;
export const BANK_KIND_OPTIONS = [
  { value: "structured_question", label: "题目" },
  { value: "knowledge_explainer", label: "考点说明" },
  { value: "practice_questions", label: "练习题" },
  { value: "practice_answers", label: "答案" },
] as const;
```

题库页：`kind` 下拉，请求带 `kind`。详情展示 `preview_text`/`stem`、同组 `sibling_ids` 链接（点了切选中项）。不渲染复刻按钮。去掉「去治理台纠错」或改为「去治理」（未审货不在本页）。

- [ ] **Step 4: Run frontend tests + build**

Run: 看 `package.json`，例如 `npx vitest run src/constants/bankKinds.test.ts`；`npm run build`

Expected: PASS / 编译成功

- [ ] **Step 5: Commit**

```bash
git add frontend/src/constants/bankKinds.ts frontend/src/constants/bankKinds.test.ts frontend/src/pages/QuestionBankPage.tsx
git commit -m "feat: filter the question bank usable shelf by approved kind."
```

---

### Task 14: 规格验收回归

**Files:** 只跑测试，必要时补 `backend/tests/test_question_bank_gate.py` 缺口。

对照规格测试 1–8：

| # | 覆盖 |
|---|---|
| 1 聊天进待审、题库没有 | Task 8 + 9 |
| 2 通过后可见、驳回不可见、文件仍在 | Task 6 + 9 |
| 3 questions_only 可通过、答案不进可用区 | Task 4 + 6 + 9 |
| 4 确认后 pending、单题/整卷通过 | Task 5 + 7 + 9 |
| 5 `review=` 无效 | Task 9 |
| 6 rebuild/对齐不批准 | Task 5 + 9 |
| 7 存量回填 | Task 11 |
| 8 追溯字段 | Task 7 |

- [ ] **Step 1: Run the suite**

Run:

```
python -m pytest tests/test_governance_kinds.py tests/test_governance_tables.py tests/test_governance_preview.py tests/test_governance_intake.py tests/test_governance_review.py tests/test_governance_api.py tests/test_governance_tool_hook.py tests/test_question_bank_gate.py tests/test_multi_paper_analysis.py tests/test_anthology_split_api.py -v
```

Expected: PASS。失败则只修本计划范围内的断言/FK，不顺手做 B/C。

- [ ] **Step 2: Commit only if tests required extra fixtures**

```bash
git add backend/tests
git commit -m "test: cover governance intake gate acceptance cases."
```

无变更则跳过 commit。

---

## Self-review

**Spec coverage**

- 组/成员模型、唯一 `(source, generation_id)` → Task 2
- 聊天 generation 绑定、缺件 missing、不同调用不合并 → Task 4、8
- 整卷说明与按考点练习默认不同组 → Task 8（两个 commit 函数）
- 结构化重建一律 pending、原地更新组 → Task 5
- 通过/驳回、聊天整组、结构化可单题、missing 不挡、不删文件 → Task 6
- 治理 API 与默认待审列表、追溯 → Task 7
- 题库强制 approved、kind 筛选、item id、忽略 review → Task 9–10
- 存量待审 → Task 11
- 治理/题库页、无复刻 → Task 12–13
- 刻意不做 B/C、免审、组织重做 → 文件地图已排除

**Placeholders:** 无 TBD。练习 JSON 预览允许空（规格允许抽失败）。

**Types:** `KIND_*` / `SOURCE_*` / `STATUS_*` 全程用 `governance_kinds.py`。题库主键全程 `governance_items.id`。
