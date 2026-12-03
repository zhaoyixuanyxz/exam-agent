from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.agent.tools import commit_practice_artifacts
from app.db.models import Artifact, ExamPaper, GovernanceGroup, GovernanceItem
from app.db.sync_session import sync_session
from app.main import app
from app.services.governance_kinds import KIND_PRACTICE_Q
from app.services.governance_intake import record_chat_generation
from app.services.governance_review import approve_group, approve_item, reject_item
from app.services.question_assets import rebuild_question_assets_for_paper_id
from app.services.storage import export_dir_for_conversation


def test_approved_practice_path_not_overwritten_by_second_generation(tmp_path: Path):
    q1 = tmp_path / "practice_kp1_aabbccdd.pdf"
    a1 = tmp_path / "practice_kp1_aabbccdd_answers.pdf"
    q2 = tmp_path / "practice_kp1_11223344.pdf"
    a2 = tmp_path / "practice_kp1_11223344_answers.pdf"
    q1.write_bytes(b"%PDF-gen1-q")
    a1.write_bytes(b"%PDF-gen1-a")
    q2.write_bytes(b"%PDF-gen2-q")
    a2.write_bytes(b"%PDF-gen2-a")

    first_item_id: str | None = None
    with TestClient(app) as client:
        cid = client.post("/api/conversations").json()["conversation_id"]
        with sync_session() as s:
            p = ExamPaper(
                conversation_id=cid,
                source_type="test",
                alignment_json={"subject": "数学", "grade_min": "初二", "grade_max": "初二"},
            )
            s.add(p)
            s.commit()
            pid = p.id
            p = s.get(ExamPaper, pid)
            commit_practice_artifacts(
                s,
                paper=p,
                knowledge_point_key="kp1",
                question_path=q1,
                answer_path=a1,
                output_mode="questions_and_answers",
                display_q="练习1",
                display_a="答案1",
                source_tool="test",
                snapshot={},
                generation_id="gen-one-aaaa-bbbb-cccc-dddddddd",
            )
            g1 = s.scalar(
                select(GovernanceGroup).where(GovernanceGroup.generation_id == "gen-one-aaaa-bbbb-cccc-dddddddd")
            )
            assert g1 is not None
            approve_group(s, group_id=g1.id)
            first_item_id = s.scalars(
                select(GovernanceItem.id).where(
                    GovernanceItem.group_id == g1.id,
                    GovernanceItem.kind == KIND_PRACTICE_Q,
                )
            ).first()
            p = s.get(ExamPaper, pid)
            commit_practice_artifacts(
                s,
                paper=p,
                knowledge_point_key="kp1",
                question_path=q2,
                answer_path=a2,
                output_mode="questions_and_answers",
                display_q="练习2",
                display_a="答案2",
                source_tool="test",
                snapshot={},
                generation_id="gen-two-1111-2222-3333-44444444",
            )
            s.commit()

        assert first_item_id is not None
        bank = client.get("/api/question-bank", params={"kind": "practice_questions"})
        assert bank.status_code == 200
        items = bank.json()["items"]
        assert len(items) == 1
        assert items[0]["id"] == first_item_id
        with sync_session() as s:
            item = s.get(GovernanceItem, first_item_id)
            art = s.get(Artifact, item.artifact_id) if item else None
            gen2_art = s.scalar(
                select(Artifact).where(Artifact.path == q2.as_posix())
            )
            assert art is not None
            assert gen2_art is not None
            assert art.path == q1.as_posix()
            assert art.path != gen2_art.path

        client.delete(f"/api/conversations/{cid}")


def test_default_list_excludes_partial_without_pending_members():
    with TestClient(app) as client:
        cid = client.post("/api/conversations").json()["conversation_id"]
        parsed = {
            "title": "t",
            "sections": [
                {
                    "title": "一",
                    "questions": [
                        {"order_index": 1, "qtype": "单选", "stem": "题1", "options": ["A"], "blocks": []},
                        {"order_index": 2, "qtype": "填空", "stem": "题2", "options": [], "blocks": []},
                    ],
                }
            ],
        }
        with sync_session() as s:
            p = ExamPaper(
                conversation_id=cid,
                source_type="test",
                structured_confirm_status="confirmed",
                structured_version=1,
                parsed_json=parsed,
                alignment_json={"subject": "数学", "grade_min": "初二", "grade_max": "初二"},
            )
            s.add(p)
            s.commit()
            pid = p.id
        rebuild_question_assets_for_paper_id(pid)
        with sync_session() as s:
            items = list(
                s.scalars(
                    select(GovernanceItem)
                    .join(GovernanceGroup, GovernanceItem.group_id == GovernanceGroup.id)
                    .where(GovernanceGroup.paper_id == pid)
                ).all()
            )
            items.sort(key=lambda i: i.id)
            gid = items[0].group_id
            approve_item(s, item_id=items[0].id)
            reject_item(s, item_id=items[1].id, reason="超纲")
            s.commit()
            g = s.get(GovernanceGroup, gid)
            assert g is not None
            assert g.status == "partial"

        lst = client.get("/api/governance/groups")
        assert lst.status_code == 200
        assert gid not in [x["id"] for x in lst.json()["items"]]
        lst_partial = client.get("/api/governance/groups", params={"status": "partial"})
        assert gid in [x["id"] for x in lst_partial.json()["items"]]


def test_delete_artifact_removes_approved_chat_bank_item():
    with TestClient(app) as client:
        cid = client.post("/api/conversations").json()["conversation_id"]
        pdf = export_dir_for_conversation(cid) / "practice_kp_x_12345678.pdf"
        pdf.write_bytes(b"%PDF")
        item_id: str | None = None
        art_id: str | None = None
        with sync_session() as s:
            p = ExamPaper(
                conversation_id=cid,
                source_type="test",
                alignment_json={"subject": "数学", "grade_min": "初二", "grade_max": "初二"},
            )
            s.add(p)
            s.flush()
            art = Artifact(
                paper_id=p.id,
                kind="pdf_question",
                path=pdf.as_posix(),
                knowledge_point_key="kp_x",
            )
            s.add(art)
            s.flush()
            gid = record_chat_generation(
                s,
                paper=p,
                generation_id="del-art-gen",
                artifacts=[art],
                intended_kinds=(KIND_PRACTICE_Q,),
                knowledge_point_key="kp_x",
                snapshot={},
            )
            approve_group(s, group_id=gid)
            item_id = s.scalars(
                select(GovernanceItem.id).where(
                    GovernanceItem.group_id == gid,
                    GovernanceItem.kind == KIND_PRACTICE_Q,
                )
            ).first()
            art_id = art.id
            s.commit()

        assert item_id and art_id
        assert client.get(f"/api/question-bank/{item_id}").status_code == 200
        rd = client.delete(f"/api/conversations/{cid}/artifacts/{art_id}")
        assert rd.status_code == 200
        assert client.get(f"/api/question-bank/{item_id}").status_code == 404
        bank = client.get("/api/question-bank", params={"kind": "practice_questions"})
        assert all(i["id"] != item_id for i in bank.json().get("items", []))


def test_delete_conversation_removes_approved_chat_bank_item():
    with TestClient(app) as client:
        cid = client.post("/api/conversations").json()["conversation_id"]
        item_id: str | None = None
        with sync_session() as s:
            p = ExamPaper(
                conversation_id=cid,
                source_type="test",
                alignment_json={"subject": "数学", "grade_min": "初二", "grade_max": "初二"},
            )
            s.add(p)
            s.flush()
            art = Artifact(
                paper_id=p.id,
                kind="pdf_question",
                path="/tmp/conv-del-q.pdf",
                knowledge_point_key="kp_z",
            )
            s.add(art)
            s.flush()
            gid = record_chat_generation(
                s,
                paper=p,
                generation_id="del-conv-gen",
                artifacts=[art],
                intended_kinds=(KIND_PRACTICE_Q,),
                knowledge_point_key="kp_z",
                snapshot={},
            )
            approve_group(s, group_id=gid)
            item_id = s.scalars(
                select(GovernanceItem.id).where(
                    GovernanceItem.group_id == gid,
                    GovernanceItem.kind == KIND_PRACTICE_Q,
                )
            ).first()
            s.commit()

        assert item_id
        assert client.get(f"/api/question-bank/{item_id}").status_code == 200
        dr = client.delete(f"/api/conversations/{cid}")
        assert dr.status_code == 200
        assert client.get(f"/api/question-bank/{item_id}").status_code == 404