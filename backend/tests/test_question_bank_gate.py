import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.models import Artifact, ExamPaper, GovernanceGroup, GovernanceItem
from app.db.sync_session import sync_session
from app.main import app

from app.services.governance_intake import record_chat_generation
from app.services.governance_kinds import KIND_KNOWLEDGE, KIND_PRACTICE_Q, KIND_STRUCTURED
from app.services.governance_review import approve_group, approve_item


def _confirmed_paper(client, n=2):
    cid = client.post("/api/conversations").json()["conversation_id"]
    qs = [
        {"order_index": i, "qtype": "填空", "stem": f"题{i}", "options": [], "blocks": []}
        for i in range(1, n + 1)
    ]
    parsed = {"title": "t", "sections": [{"title": "一", "questions": qs}]}
    with sync_session() as s:
        p = ExamPaper(
            conversation_id=cid,
            source_type="test",
            display_name="卷甲",
            structured_confirm_status="pending",
            structured_version=1,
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
        bank = client.get("/api/question-bank", params={"conversation_id": cid})
        assert bank.status_code == 200
        assert bank.json()["total"] == 0
        sneaky = client.get(
            "/api/question-bank",
            params={"conversation_id": cid, "review": "pending_review"},
        )
        assert sneaky.json()["total"] == 0
        with sync_session() as s:
            items = list(
                s.scalars(
                    select(GovernanceItem)
                    .join(GovernanceGroup, GovernanceItem.group_id == GovernanceGroup.id)
                    .where(
                        GovernanceGroup.paper_id == pid,
                        GovernanceItem.kind == "structured_question",
                    )
                )
            )
            items.sort(key=lambda x: x.id)
            approve_item(s, item_id=items[0].id)
            s.commit()
            iid = items[0].id
        bank2 = client.get("/api/question-bank", params={"conversation_id": cid})
        assert bank2.json()["total"] == 1
        assert bank2.json()["items"][0]["id"] == iid
        assert bank2.json()["items"][0]["kind"] == "structured_question"
        d = client.get(f"/api/question-bank/{iid}")
        assert d.status_code == 200
        detail = d.json()
        assert detail["group_knowledge_point_key"] is None
        assert detail["paper_knowledge_point_keys"] == []
        with sync_session() as s:
            pending = list(
                s.scalars(
                    select(GovernanceItem.id)
                    .join(GovernanceGroup, GovernanceItem.group_id == GovernanceGroup.id)
                    .where(
                        GovernanceGroup.paper_id == pid,
                        GovernanceItem.kind == "structured_question",
                        GovernanceItem.status == "pending_review",
                    )
                )
            )
        hidden = client.get(f"/api/question-bank/{pending[0]}")
        assert hidden.status_code == 404


def test_bank_detail_exposes_paper_knowledge_keys_for_explainer():
    with TestClient(app) as client:
        cid = client.post("/api/conversations").json()["conversation_id"]
        ka = {
            "theme_title": "主题",
            "knowledge_points": [
                {"key": "kp_a", "name": "A", "summary": "sa"},
                {"key": "kp_b", "name": "B", "summary": "sb"},
            ],
            "mappings": [],
        }
        explainer_iid: str | None = None
        with sync_session() as s:
            p = ExamPaper(
                conversation_id=cid,
                source_type="test",
                display_name="卷",
                alignment_json={"subject": "数学", "grade_min": "初二", "grade_max": "初二"},
                knowledge_analysis_json=ka,
            )
            s.add(p)
            s.flush()
            art = Artifact(paper_id=p.id, kind="knowledge_pdf", path="/tmp/k.pdf")
            s.add(art)
            s.flush()
            gid = record_chat_generation(
                s,
                paper=p,
                generation_id=f"gen-explainer-bank-{uuid.uuid4().hex[:12]}",
                artifacts=[art],
                intended_kinds=(KIND_KNOWLEDGE,),
                knowledge_point_key=None,
                snapshot={},
            )
            approve_group(s, group_id=gid)
            explainer_iid = next(
                i.id
                for i in s.scalars(
                    select(GovernanceItem).where(GovernanceItem.group_id == gid)
                )
                if i.kind == KIND_KNOWLEDGE
            )
            s.commit()

        assert explainer_iid is not None
        d = client.get(f"/api/question-bank/{explainer_iid}")
        assert d.status_code == 200
        body = d.json()
        assert body["kind"] == "knowledge_explainer"
        assert body["group_knowledge_point_key"] is None
        assert body["paper_knowledge_point_keys"] == ["kp_a", "kp_b"]


def test_kind_filter_practice():
    with TestClient(app) as client:
        cid = client.post("/api/conversations").json()["conversation_id"]
        practice_iid: str | None = None
        with sync_session() as s:
            p = ExamPaper(
                conversation_id=cid,
                source_type="test",
                display_name="卷甲",
                alignment_json={"subject": "数学", "grade_min": "初二", "grade_max": "初二"},
            )
            s.add(p)
            s.flush()
            art = Artifact(
                paper_id=p.id,
                kind="pdf_question",
                path="/tmp/q.pdf",
                knowledge_point_key="kp1",
                display_name="练习卷",
            )
            s.add(art)
            s.flush()
            gid = record_chat_generation(
                s,
                paper=p,
                generation_id="gen-bank-practice",
                artifacts=[art],
                intended_kinds=(KIND_PRACTICE_Q,),
                knowledge_point_key="kp1",
                snapshot={},
            )
            approve_group(s, group_id=gid)
            practice_iid = next(
                i.id
                for i in s.scalars(
                    select(GovernanceItem).where(GovernanceItem.group_id == gid)
                )
                if i.kind == KIND_PRACTICE_Q
            )
            s.commit()

        default_bank = client.get("/api/question-bank")
        assert all(
            i.get("kind") == "structured_question" for i in default_bank.json().get("items", [])
        )
        practice = client.get(
            "/api/question-bank",
            params={"kind": "practice_questions", "conversation_id": cid},
        )
        assert practice.status_code == 200
        assert practice.json()["total"] == 1
        assert practice.json()["items"][0]["kind"] == "practice_questions"
        assert practice.json()["items"][0]["id"] == practice_iid
        assert practice_iid is not None
        detail = client.get(f"/api/question-bank/{practice_iid}")
        assert detail.status_code == 200
        body = detail.json()
        assert body["id"] == practice_iid
        assert body["kind"] == "practice_questions"


def test_patch_rejects_review_status_and_requires_approved_item():
    with TestClient(app) as client:
        cid, pid = _confirmed_paper(client, n=1)
        client.post(f"/api/conversations/{cid}/papers/{pid}/structured/confirm")
        with sync_session() as s:
            iid = s.scalars(
                select(GovernanceItem.id)
                .join(GovernanceGroup, GovernanceItem.group_id == GovernanceGroup.id)
                .where(
                    GovernanceGroup.paper_id == pid,
                    GovernanceItem.kind == KIND_STRUCTURED,
                )
            ).first()
            assert iid is not None
        bad = client.patch(f"/api/question-bank/{iid}", json={"review_status": "approved"})
        assert bad.status_code in (400, 404)
        with sync_session() as s:
            approve_item(s, item_id=iid)
            s.commit()
        bad2 = client.patch(f"/api/question-bank/{iid}", json={"review_status": "pending_review"})
        assert bad2.status_code == 400
        ok = client.patch(f"/api/question-bank/{iid}", json={"answer": "42"})
        assert ok.status_code == 200
        assert (
            "42" in (ok.json().get("stem") or ok.json().get("preview_text") or "")
            or ok.json().get("question_asset_id")
            or ok.json().get("answer") == "42"
        )


def test_alignment_save_does_not_approve():
    with TestClient(app) as client:
        cid, pid = _confirmed_paper(client)
        client.post(f"/api/conversations/{cid}/papers/{pid}/structured/confirm")
        align = client.post(
            f"/api/conversations/{cid}/papers/{pid}/alignment",
            json={"grade": "初二", "subject": "数学", "type_counts": {"填空": 2}},
        )
        assert align.status_code == 200
        bank = client.get("/api/question-bank", params={"conversation_id": cid})
        assert bank.json()["total"] == 0


def test_bank_detail_exposes_question_knowledge_point_name():
    from app.db.models import KnowledgePointCanonical, QuestionAsset
    from app.models.schemas import QuestionAssetPatchRequest
    from app.services.question_patch import apply_question_patch

    with TestClient(app) as client:
        cid, pid = _confirmed_paper(client, n=1)
        client.post(f"/api/conversations/{cid}/papers/{pid}/structured/confirm")
        with sync_session() as s:
            iid = s.scalars(
                select(GovernanceItem.id)
                .join(GovernanceGroup, GovernanceItem.group_id == GovernanceGroup.id)
                .where(
                    GovernanceGroup.paper_id == pid,
                    GovernanceItem.kind == KIND_STRUCTURED,
                )
            ).first()
            qa = s.scalar(select(QuestionAsset).where(QuestionAsset.paper_id == pid))
            kpc = KnowledgePointCanonical(
                id=str(uuid.uuid4()),
                standard_key="kp_named",
                name="有理数",
                subject="数学",
            )
            s.add(kpc)
            s.flush()
            approve_item(s, item_id=iid)
            apply_question_patch(
                s,
                qa=qa,
                body=QuestionAssetPatchRequest(knowledge_point_ids=[kpc.id]),
                actor_user_id="u1",
            )
            s.commit()
        det = client.get(f"/api/question-bank/{iid}")
        assert det.status_code == 200
        body = det.json()
        assert body.get("question_knowledge_point_keys") == ["kp_named"]
        assert body.get("question_knowledge_point_name") == "有理数"


def test_patch_unknown_kp_returns_chinese_400():
    with TestClient(app) as client:
        cid, pid = _confirmed_paper(client, n=1)
        client.post(f"/api/conversations/{cid}/papers/{pid}/structured/confirm")
        with sync_session() as s:
            iid = s.scalars(
                select(GovernanceItem.id)
                .join(GovernanceGroup, GovernanceItem.group_id == GovernanceGroup.id)
                .where(
                    GovernanceGroup.paper_id == pid,
                    GovernanceItem.kind == KIND_STRUCTURED,
                )
            ).first()
            approve_item(s, item_id=iid)
            s.commit()
        r = client.patch(
            f"/api/question-bank/{iid}",
            json={"knowledge_point_ids": ["no-such-canonical"]},
        )
        assert r.status_code == 400
        assert "不在列表里" in r.text
        assert "{\"detail\"" not in (r.json().get("detail") or "")


def test_post_knowledge_point_name_empty_catalog():
    with TestClient(app) as client:
        cid, pid = _confirmed_paper(client, n=1)
        client.post(f"/api/conversations/{cid}/papers/{pid}/structured/confirm")
        with sync_session() as s:
            iid = s.scalars(
                select(GovernanceItem.id)
                .join(GovernanceGroup, GovernanceItem.group_id == GovernanceGroup.id)
                .where(
                    GovernanceGroup.paper_id == pid,
                    GovernanceItem.kind == KIND_STRUCTURED,
                )
            ).first()
            approve_item(s, item_id=iid)
            s.commit()
        r = client.post(
            f"/api/question-bank/{iid}/knowledge-point",
            json={"name": "二次根式"},
        )
        assert r.status_code == 200
        body = r.json()
        assert body.get("question_knowledge_point_name") == "二次根式"
        assert body.get("question_knowledge_point_keys")


def test_post_knowledge_point_generate_injected(monkeypatch):
    from app.services import bank_kp_assign as mod

    monkeypatch.setattr(
        mod,
        "default_generate_kp_name",
        lambda **_: "二次根式",
    )
    with TestClient(app) as client:
        cid, pid = _confirmed_paper(client, n=1)
        client.post(f"/api/conversations/{cid}/papers/{pid}/structured/confirm")
        with sync_session() as s:
            iid = s.scalars(
                select(GovernanceItem.id)
                .join(GovernanceGroup, GovernanceItem.group_id == GovernanceGroup.id)
                .where(
                    GovernanceGroup.paper_id == pid,
                    GovernanceItem.kind == KIND_STRUCTURED,
                )
            ).first()
            approve_item(s, item_id=iid)
            s.commit()
        r = client.post(
            f"/api/question-bank/{iid}/knowledge-point",
            json={"generate": True},
        )
        assert r.status_code == 200
        assert r.json().get("question_knowledge_point_name") == "二次根式"


def test_post_knowledge_point_blank_name_400():
    with TestClient(app) as client:
        cid, pid = _confirmed_paper(client, n=1)
        client.post(f"/api/conversations/{cid}/papers/{pid}/structured/confirm")
        with sync_session() as s:
            iid = s.scalars(
                select(GovernanceItem.id)
                .join(GovernanceGroup, GovernanceItem.group_id == GovernanceGroup.id)
                .where(
                    GovernanceGroup.paper_id == pid,
                    GovernanceItem.kind == KIND_STRUCTURED,
                )
            ).first()
            approve_item(s, item_id=iid)
            s.commit()
        r = client.post(
            f"/api/question-bank/{iid}/knowledge-point",
            json={"name": "  "},
        )
        assert r.status_code == 400
        assert "请写下考点名字" in r.text