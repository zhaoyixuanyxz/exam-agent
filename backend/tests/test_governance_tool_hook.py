from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.agent.tools import commit_knowledge_artifact, commit_practice_artifacts
from app.db.models import Artifact, ExamPaper, GovernanceGroup, GovernanceItem
from app.db.sync_session import sync_session
from app.main import app
from app.services.governance_kinds import (
    KIND_KNOWLEDGE,
    KIND_PRACTICE_A,
    KIND_PRACTICE_Q,
    SOURCE_CHAT,
    STATUS_MISSING,
)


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


def test_commit_practice_artifacts_questions_only_marks_answer_missing(tmp_path):
    q = tmp_path / "q.pdf"
    q.write_bytes(b"%PDF")
    with TestClient(app) as client:
        cid = client.post("/api/conversations").json()["conversation_id"]
        with sync_session() as s:
            p = ExamPaper(conversation_id=cid, source_type="test")
            s.add(p)
            s.commit()
            pid = p.id
            p = s.get(ExamPaper, pid)
            commit_practice_artifacts(
                s,
                paper=p,
                knowledge_point_key="kp1",
                question_path=q,
                answer_path=None,
                output_mode="questions_only",
                display_q="练习",
                display_a="答案",
                source_tool="generate_chunk_practice_pdf",
                snapshot={"output_mode": "questions_only"},
                generation_id="gen-qo-hook",
            )
            s.commit()
            arts = list(s.scalars(select(Artifact).where(Artifact.paper_id == pid)))
            assert {x.kind for x in arts} == {"pdf_question"}
            g = s.scalar(select(GovernanceGroup).where(GovernanceGroup.generation_id == "gen-qo-hook"))
            items = list(s.scalars(select(GovernanceItem).where(GovernanceItem.group_id == g.id)))
            by = {i.kind: i.status for i in items}
            assert by[KIND_PRACTICE_Q] == "pending_review"
            assert by[KIND_PRACTICE_A] == STATUS_MISSING


def test_commit_knowledge_artifact_registers_group(tmp_path):
    pdf = tmp_path / "knowledge.pdf"
    pdf.write_bytes(b"%PDF")
    with TestClient(app) as client:
        cid = client.post("/api/conversations").json()["conversation_id"]
        with sync_session() as s:
            p = ExamPaper(conversation_id=cid, source_type="test")
            s.add(p)
            s.commit()
            pid = p.id
            p = s.get(ExamPaper, pid)
            gen = commit_knowledge_artifact(
                s,
                paper=p,
                pdf_path=pdf,
                generation_id="know-gen-1",
            )
            s.commit()
            assert gen == "know-gen-1"
            art = s.scalar(
                select(Artifact).where(
                    Artifact.paper_id == pid,
                    Artifact.kind == "knowledge_pdf",
                )
            )
            assert art is not None
            assert (art.config_snapshot_json or {}).get("generation_id") == "know-gen-1"
            g = s.scalar(select(GovernanceGroup).where(GovernanceGroup.generation_id == "know-gen-1"))
            assert g is not None
            assert g.source == SOURCE_CHAT
            items = list(s.scalars(select(GovernanceItem).where(GovernanceItem.group_id == g.id)))
            assert len(items) == 1
            assert items[0].kind == KIND_KNOWLEDGE


def test_commit_knowledge_artifact_skips_missing_file(tmp_path):
    pdf = tmp_path / "missing.pdf"
    with TestClient(app) as client:
        cid = client.post("/api/conversations").json()["conversation_id"]
        with sync_session() as s:
            p = ExamPaper(conversation_id=cid, source_type="test")
            s.add(p)
            s.commit()
            p = s.get(ExamPaper, p.id)
            gen = commit_knowledge_artifact(
                s,
                paper=p,
                pdf_path=pdf,
                generation_id="know-missing",
            )
            assert gen is None
            assert s.scalar(select(GovernanceGroup).where(GovernanceGroup.generation_id == "know-missing")) is None