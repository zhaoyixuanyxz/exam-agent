from pathlib import Path
from unittest.mock import patch
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db.models import AppUser, Artifact, ExamPaper, GovernanceGroup, GovernanceItem, QuestionAsset
from app.db.sync_session import sync_session
from app.db.v23_ids import DEFAULT_USER_ID
from app.main import app
from app.models.schemas import PracticeQuestion, PracticeSet
from app.services.governance_intake import record_chat_generation, sync_structured_group
from app.services.governance_kinds import KIND_KNOWLEDGE, KIND_PRACTICE_Q, KIND_STRUCTURED
from app.services.governance_review import approve_group, approve_item
from app.services.question_assets import rebuild_question_assets_for_paper_id
from app.services.remix_run import (
    RemixError,
    RemixJobFailed,
    run_explainer_paper,
    run_practice,
    run_similar,
)


def _default_user(session) -> AppUser:
    u = session.get(AppUser, DEFAULT_USER_ID)
    assert u is not None
    return u


def _kp_analysis(*keys: tuple[str, str]):
  # keys as (key, name) pairs
    kps = [{"key": k, "name": n, "summary": f"s-{n}"} for k, n in keys]
    return {"theme_title": "主题", "knowledge_points": kps, "mappings": []}


def _approved_structured(
    client,
    *,
    stem="来源题干独一无二",
    explanation="【思路】先画图\n【解答】等于5\n【相关知识点】勾股",
    kp_keys=None,
):
    if kp_keys is None:
        kp_keys = ["kp_a"]
    cid = client.post("/api/conversations").json()["conversation_id"]
    parsed = {
        "title": "t",
        "sections": [{
            "title": "一",
            "questions": [
                {
                    "order_index": 1,
                    "qtype": "填空",
                    "stem": stem,
                    "options": [],
                    "blocks": [],
                    "explanation": explanation,
                },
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
            knowledge_analysis_json=_kp_analysis(("kp_a", "考点A")),
        )
        s.add(p)
        s.commit()
        pid = p.id
    rebuild_question_assets_for_paper_id(pid)
    with sync_session() as s:
        p = s.get(ExamPaper, pid)
        gid = sync_structured_group(s, paper=p)
        qa = s.scalar(
            select(QuestionAsset).where(
                QuestionAsset.paper_id == pid, QuestionAsset.question_order == 1
            )
        )
        qa.explanation = explanation
        qa.knowledge_point_keys_json = list(kp_keys)
        qa.difficulty = "medium"
        qa.subject_label = "数学"
        qa.grade_label = "初二"
        s.add(qa)
        item = s.scalar(
            select(GovernanceItem).where(
                GovernanceItem.group_id == gid, GovernanceItem.question_asset_id == qa.id
            )
        )
        approve_item(s, item_id=item.id)
        s.commit()
        return cid, pid, item.id, qa.id


def _approved_explainer(client, *, with_kps=True):
    cid = client.post("/api/conversations").json()["conversation_id"]
    ka = _kp_analysis(("kp_a", "A"), ("kp_b", "B")) if with_kps else {"theme_title": "t", "knowledge_points": [], "mappings": []}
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
            generation_id=f"gen-explainer-{uuid.uuid4().hex[:12]}",
            artifacts=[art],
            intended_kinds=(KIND_KNOWLEDGE,),
            knowledge_point_key=None,
            snapshot={},
        )
        approve_group(s, group_id=gid)
        iid = next(
            i.id
            for i in s.scalars(select(GovernanceItem).where(GovernanceItem.group_id == gid))
            if i.kind == KIND_KNOWLEDGE
        )
        s.commit()
        return p.id, iid


def _approved_practice(client, *, kp_key: str | None = "kp_a", count_stub=1):
    cid = client.post("/api/conversations").json()["conversation_id"]
    with sync_session() as s:
        p = ExamPaper(
            conversation_id=cid,
            source_type="test",
            display_name="卷",
            alignment_json={"subject": "数学", "grade_min": "初二", "grade_max": "初二"},
            knowledge_analysis_json=_kp_analysis(("kp_a", "考点A")),
        )
        s.add(p)
        s.flush()
        art = Artifact(paper_id=p.id, kind="pdf_question", path="/tmp/q.pdf", knowledge_point_key=kp_key)
        s.add(art)
        s.flush()
        gid = record_chat_generation(
            s,
            paper=p,
            generation_id=f"gen-practice-{uuid.uuid4().hex[:12]}",
            artifacts=[art],
            intended_kinds=(KIND_PRACTICE_Q,),
            knowledge_point_key=kp_key,
            snapshot={},
        )
        approve_group(s, group_id=gid)
        iid = next(
            i.id
            for i in s.scalars(select(GovernanceItem).where(GovernanceItem.group_id == gid))
            if i.kind == KIND_PRACTICE_Q
        )
        s.commit()
        return p.id, iid


def _fake_render(practice, path, **kwargs):
    Path(path).write_bytes(b"%PDF")


def _questions(n: int, stem_prefix: str) -> PracticeSet:
    qs = [
        PracticeQuestion(
            order_index=i,
            qtype="填空",
            stem=f"{stem_prefix}{i}@{uuid.uuid4().hex[:6]}",
            options=[],
            answer_outline="【思路】x\n【解答】y\n【相关知识点】z",
        )
        for i in range(1, n + 1)
    ]
    return PracticeSet(knowledge_point_key="kp_a", knowledge_point_name="考点A", questions=qs)


def test_kind_mismatch_raises_remix_error():
    with TestClient(app) as client:
        _approved_structured(client)
        _, explainer_iid = _approved_explainer(client)
        with sync_session() as s:
            user = _default_user(s)
            with pytest.raises(RemixError) as exc:
                run_similar(s, user, explainer_iid, count=3)
            assert exc.value.message == "请从对应的题目或说明发起"
            assert exc.value.status_code == 409


def test_similar_missing_keys_still_400():
    with TestClient(app) as client:
        _, _, item_id, _ = _approved_structured(client, kp_keys=[])
        with sync_session() as s:
            user = _default_user(s)
            with pytest.raises(RemixError) as exc:
                run_similar(s, user, item_id, count=1)
            assert exc.value.message == "请先补考点再复刻"
            assert exc.value.status_code == 400


def test_structured_missing_approach_runs_without_method_lock():
    with TestClient(app) as client:
        _, _, item_id, _ = _approved_structured(client, explanation="")
        captured: dict = {}

        def fake_gen(*args, **kwargs):
            captured["extra"] = kwargs.get("extra_instructions") or ""
            return _questions(kwargs.get("n", 1), "新题")

        with patch("app.services.remix_run.generate_practice_set", side_effect=fake_gen), patch(
            "app.services.remix_persist.render_practice_pdf", side_effect=_fake_render
        ), patch("app.services.remix_persist.render_answer_pdf", side_effect=_fake_render):
            with sync_session() as s:
                user = _default_user(s)
                run_similar(s, user, item_id, count=1)
                s.commit()
        extra = captured.get("extra") or ""
        assert "考法必须是" not in extra
        assert "禁止照抄原题" in extra
        assert "填空" in extra


def test_similar_with_approach_locks_method():
    with TestClient(app) as client:
        _, _, item_id, _ = _approved_structured(
            client, explanation="【思路】先配方再开方\n【解答】1\n【相关知识点】二次根式"
        )
        captured: dict = {}

        def fake_gen(*args, **kwargs):
            captured["extra"] = kwargs.get("extra_instructions") or ""
            return _questions(kwargs.get("n", 1), "新题")

        with patch("app.services.remix_run.generate_practice_set", side_effect=fake_gen), patch(
            "app.services.remix_persist.render_practice_pdf", side_effect=_fake_render
        ), patch("app.services.remix_persist.render_answer_pdf", side_effect=_fake_render):
            with sync_session() as s:
                user = _default_user(s)
                run_similar(s, user, item_id, count=1)
                s.commit()
        extra = captured.get("extra") or ""
        assert "考法必须是：先配方再开方" in extra


def test_similar_success_does_not_create_governance_group():
    with TestClient(app) as client:
        cid, _, item_id, _ = _approved_structured(client)
        n_before = None
        with sync_session() as s:
            n_before = s.scalar(select(func.count()).select_from(GovernanceGroup))

        def fake_gen(*args, **kwargs):
            return _questions(kwargs.get("n", 3), "新题")

        with patch("app.services.remix_run.generate_practice_set", side_effect=fake_gen), patch(
            "app.services.remix_persist.render_practice_pdf", side_effect=_fake_render
        ), patch("app.services.remix_persist.render_answer_pdf", side_effect=_fake_render):
            with sync_session() as s:
                user = _default_user(s)
                out = run_similar(s, user, item_id, count=3)
                s.commit()
        assert isinstance(out, dict)
        assert len(out.get("questions") or []) == 3
        assert (out.get("questions") or [])[0].get("stem")
        assert (out.get("practice_download_url") or "").startswith("/export-files/")
        assert (out.get("answer_download_url") or "").startswith("/export-files/")
        assert out.get("remix_kind") == "similar_question"
        with sync_session() as s:
            n_after = s.scalar(select(func.count()).select_from(GovernanceGroup))
        assert n_after == n_before
        bank = client.get("/api/question-bank", params={"conversation_id": cid})
        assert bank.json()["total"] == 1


def test_similar_too_close_fails_without_new_group():
    with TestClient(app) as client:
        stem = "来源题干独一无二"
        _, _, item_id, _ = _approved_structured(client, stem=stem)

        def fake_gen(*args, **kwargs):
            return PracticeSet(
                knowledge_point_key="kp_a",
                knowledge_point_name="A",
                questions=[
                    PracticeQuestion(
                        order_index=1,
                        qtype="填空",
                        stem=stem,
                        options=[],
                        answer_outline="【思路】x\n【解答】y\n【相关知识点】z",
                    )
                ],
            )

        with patch("app.services.remix_run.generate_practice_set", side_effect=fake_gen):
            with sync_session() as s:
                user = _default_user(s)
                n_groups = s.scalar(select(func.count()).select_from(GovernanceGroup))
                with pytest.raises(RemixJobFailed) as exc:
                    run_similar(s, user, item_id, count=1)
                assert exc.value.message == "与来源题过于接近，未入库"
                n_after = s.scalar(select(func.count()).select_from(GovernanceGroup))
                assert n_after == n_groups


def test_explainer_two_kps_calls_generate_twice():
    with TestClient(app) as client:
        _, iid = _approved_explainer(client, with_kps=True)
        calls = []

        def fake_gen(name, summary, subject, grade_range, n=1, **kwargs):
            calls.append((name, n, kwargs.get("extra_instructions", "")))
            key = "kp_a" if len(calls) == 1 else "kp_b"
            return PracticeSet(
                knowledge_point_key=key,
                knowledge_point_name=name,
                questions=[
                    PracticeQuestion(
                        order_index=1,
                        qtype="填空",
                        stem=f"整卷题{len(calls)}独特@{uuid.uuid4().hex[:8]}",
                        options=[],
                        answer_outline="【思路】a\n【解答】b\n【相关知识点】c",
                    )
                ],
            )

        with patch("app.services.remix_run.generate_practice_set", side_effect=fake_gen), patch(
            "app.services.remix_persist.render_practice_pdf", side_effect=_fake_render
        ), patch("app.services.remix_persist.render_answer_pdf", side_effect=_fake_render):
            with sync_session() as s:
                user = _default_user(s)
                out = run_explainer_paper(s, user, iid, difficulty="medium", include_figures=False)
                s.commit()
        assert len(calls) == 2
        assert isinstance(out, dict)
        assert out.get("remix_kind") == "explainer_paper"
        assert len(out.get("questions") or []) == 2
        assert (out.get("practice_download_url") or "").startswith("/export-files/")
        assert all(c[1] == 1 for c in calls)
        assert "本题必须只考该考点" in calls[0][2]


def test_explainer_no_kps_raises():
    with TestClient(app) as client:
        _, iid = _approved_explainer(client, with_kps=False)
        with sync_session() as s:
            user = _default_user(s)
            with pytest.raises(RemixError) as exc:
                run_explainer_paper(s, user, iid, difficulty="medium", include_figures=True)
            assert exc.value.message == "请先补考点再复刻"


def test_practice_multi_kp_group_rejected():
    with TestClient(app) as client:
        _, iid = _approved_practice(client, kp_key=None)
        with sync_session() as s:
            user = _default_user(s)
            with pytest.raises(RemixError) as exc:
                run_practice(s, user, iid, count=2, difficulty="medium", include_figures=False)
            assert exc.value.message == "这份卷包含多个考点，请从考点说明整卷重出"
            assert exc.value.status_code == 409


def test_practice_single_kp_count_two():
    with TestClient(app) as client:
        _, iid = _approved_practice(client, kp_key="kp_a")
        captured = {}

        def fake_gen(name, summary, subject, grade_range, n=10, **kwargs):
            captured["n"] = n
            captured["difficulty"] = kwargs.get("difficulty")
            captured["include_figures"] = kwargs.get("include_figures")
            return _questions(n, "练习")

        with patch("app.services.remix_run.generate_practice_set", side_effect=fake_gen), patch(
            "app.services.remix_persist.render_practice_pdf", side_effect=_fake_render
        ), patch("app.services.remix_persist.render_answer_pdf", side_effect=_fake_render):
            with sync_session() as s:
                user = _default_user(s)
                out = run_practice(s, user, iid, count=2, difficulty="hard", include_figures=False)
                s.commit()
        assert captured["n"] == 2
        assert captured.get("difficulty") == "hard"
        assert captured.get("include_figures") is False
        assert isinstance(out, dict)
        assert out.get("remix_kind") == "knowledge_practice"
        assert len(out.get("questions") or []) == 2
        assert (out.get("practice_download_url") or "").startswith("/export-files/")


def test_similar_rejects_wrong_qtype_or_thin_outline():
    with TestClient(app) as client:
        _, _, item_id, _ = _approved_structured(client)

        def fake_wrong_type(*args, **kwargs):
            return PracticeSet(
                knowledge_point_key="kp_a",
                knowledge_point_name="A",
                questions=[
                    PracticeQuestion(
                        order_index=1,
                        qtype="简答",
                        stem=f"另题型@{uuid.uuid4().hex[:8]}",
                        options=[],
                        answer_outline="【思路】x\n【解答】y\n【相关知识点】z",
                    )
                ],
            )

        with patch("app.services.remix_run.generate_practice_set", side_effect=fake_wrong_type):
            with sync_session() as s:
                user = _default_user(s)
                with pytest.raises(RemixJobFailed) as exc:
                    run_similar(s, user, item_id, count=1)
                assert exc.value.message == "生成失败，未入库"

        def fake_thin(*args, **kwargs):
            return PracticeSet(
                knowledge_point_key="kp_a",
                knowledge_point_name="A",
                questions=[
                    PracticeQuestion(
                        order_index=1,
                        qtype="填空",
                        stem=f"无三段@{uuid.uuid4().hex[:8]}",
                        options=[],
                        answer_outline="答案是 3",
                    )
                ],
            )

        with patch("app.services.remix_run.generate_practice_set", side_effect=fake_thin):
            with sync_session() as s:
                user = _default_user(s)
                with pytest.raises(RemixJobFailed) as exc:
                    run_similar(s, user, item_id, count=1)
                assert exc.value.message == "生成失败，未入库"


def test_similar_figures_from_image_ref_block():
    with TestClient(app) as client:
        cid = client.post("/api/conversations").json()["conversation_id"]
        parsed = {
            "title": "t",
            "sections": [{
                "title": "一",
                "questions": [{
                    "order_index": 1,
                    "qtype": "填空",
                    "stem": "读图填空无如图字样",
                    "options": [],
                    "blocks": [{"type": "image_ref", "ref": "figs/a.png"}],
                    "explanation": "【思路】先读图\n【解答】4\n【相关知识点】函数",
                }],
            }],
        }
        with sync_session() as s:
            p = ExamPaper(
                conversation_id=cid,
                source_type="test",
                display_name="图卷",
                structured_confirm_status="confirmed",
                structured_version=1,
                parsed_json=parsed,
                alignment_json={"subject": "数学", "grade_min": "初二", "grade_max": "初二"},
                knowledge_analysis_json=_kp_analysis(("kp_a", "考点A")),
            )
            s.add(p)
            s.commit()
            pid = p.id
        rebuild_question_assets_for_paper_id(pid)
        with sync_session() as s:
            p = s.get(ExamPaper, pid)
            gid = sync_structured_group(s, paper=p)
            qa = s.scalar(
                select(QuestionAsset).where(
                    QuestionAsset.paper_id == pid, QuestionAsset.question_order == 1
                )
            )
            qa.explanation = "【思路】先读图\n【解答】4\n【相关知识点】函数"
            qa.knowledge_point_keys_json = ["kp_a"]
            qa.difficulty = "medium"
            s.add(qa)
            item = s.scalar(
                select(GovernanceItem).where(
                    GovernanceItem.group_id == gid, GovernanceItem.question_asset_id == qa.id
                )
            )
            approve_item(s, item_id=item.id)
            s.commit()
            item_id = item.id
        captured = {}

        def fake_gen(*args, **kwargs):
            captured["include_figures"] = kwargs.get("include_figures")
            return _questions(1, "配图题")

        with patch("app.services.remix_run.generate_practice_set", side_effect=fake_gen), patch(
            "app.services.remix_persist.render_practice_pdf", side_effect=_fake_render
        ), patch("app.services.remix_persist.render_answer_pdf", side_effect=_fake_render):
            with sync_session() as s:
                user = _default_user(s)
                run_similar(s, user, item_id, count=1)
                s.commit()
        assert captured.get("include_figures") is True


def test_practice_does_not_compare_exam_stems_when_preview_empty():
    with TestClient(app) as client:
        cid, pid, _, _ = _approved_structured(client, stem="来源题干独一无二")
        with sync_session() as s:
            p = s.get(ExamPaper, pid)
            art = Artifact(paper_id=p.id, kind="pdf_question", path="/tmp/q.pdf", knowledge_point_key="kp_a")
            s.add(art)
            s.flush()
            gid = record_chat_generation(
                s,
                paper=p,
                generation_id=f"gen-practice-{uuid.uuid4().hex[:12]}",
                artifacts=[art],
                intended_kinds=(KIND_PRACTICE_Q,),
                knowledge_point_key="kp_a",
                snapshot={},
            )
            approve_group(s, group_id=gid)
            iid = next(
                i.id
                for i in s.scalars(select(GovernanceItem).where(GovernanceItem.group_id == gid))
                if i.kind == KIND_PRACTICE_Q
            )
            s.commit()

        def fake_gen(*args, **kwargs):
            return PracticeSet(
                knowledge_point_key="kp_a",
                knowledge_point_name="考点A",
                questions=[
                    PracticeQuestion(
                        order_index=1,
                        qtype="填空",
                        stem="来源题干独一无二",
                        options=[],
                        answer_outline="【思路】x\n【解答】y\n【相关知识点】z",
                    )
                ],
            )

        with patch("app.services.remix_run.generate_practice_set", side_effect=fake_gen), patch(
            "app.services.remix_persist.render_practice_pdf", side_effect=_fake_render
        ), patch("app.services.remix_persist.render_answer_pdf", side_effect=_fake_render):
            with sync_session() as s:
                user = _default_user(s)
                out = run_practice(s, user, iid, count=1, difficulty="medium", include_figures=False)
                s.commit()
        assert isinstance(out, dict)
        assert len(out.get("questions") or []) == 1


def test_practice_compares_preview_stems():
    with TestClient(app) as client:
        _, iid = _approved_practice(client, kp_key="kp_a")
        with sync_session() as s:
            item = s.get(GovernanceItem, iid)
            item.preview_text = "预览里的原练习题干甲"
            s.commit()

        def fake_gen(*args, **kwargs):
            return PracticeSet(
                knowledge_point_key="kp_a",
                knowledge_point_name="考点A",
                questions=[
                    PracticeQuestion(
                        order_index=1,
                        qtype="填空",
                        stem="预览里的原练习题干甲",
                        options=[],
                        answer_outline="【思路】x\n【解答】y\n【相关知识点】z",
                    )
                ],
            )

        with patch("app.services.remix_run.generate_practice_set", side_effect=fake_gen):
            with sync_session() as s:
                user = _default_user(s)
                with pytest.raises(RemixJobFailed) as exc:
                    run_practice(s, user, iid, count=1, difficulty="medium", include_figures=False)
                assert exc.value.message == "与来源题过于接近，未入库"


def test_bank_item_has_similar_approach_flag():
    with TestClient(app) as client:
        _, _, with_id, _ = _approved_structured(
            client, explanation="【思路】先画图\n【解答】1\n【相关知识点】勾股"
        )
        _, _, empty_id, _ = _approved_structured(client, explanation="")
        got = client.get(f"/api/question-bank/{with_id}")
        empty = client.get(f"/api/question-bank/{empty_id}")
        assert got.status_code == 200
        assert got.json().get("has_similar_approach") is True
        assert empty.status_code == 200
        assert empty.json().get("has_similar_approach") is False


def test_bank_detail_latest_remix_is_newest_success():
    with TestClient(app) as client:
        _, _, item_id, _ = _approved_structured(client)

        def fake_gen(n=1, stem="A", **kwargs):
            return _questions(kwargs.get("n", n), stem)

        def run_once(prefix: str, n: int):
            def fg(*args, **kwargs):
                return fake_gen(n=kwargs.get("n", n), stem=prefix)

            with patch("app.services.remix_run.generate_practice_set", side_effect=fg), patch(
                "app.services.remix_persist.render_practice_pdf", side_effect=_fake_render
            ), patch("app.services.remix_persist.render_answer_pdf", side_effect=_fake_render):
                posted = client.post(
                    f"/api/question-bank/{item_id}/remix-similar",
                    json={"count": n},
                )
                assert posted.status_code == 200
                jid = posted.json()["job_id"]
                polled = client.get(f"/api/question-bank/remix-jobs/{jid}")
                assert polled.json()["status"] == "succeeded"

        run_once("第一", 1)
        det1 = client.get(f"/api/question-bank/{item_id}").json()
        assert det1.get("latest_remix")
        assert len(det1["latest_remix"]["questions"]) == 1
        assert "第一" in det1["latest_remix"]["questions"][0]["stem"]

        run_once("第二", 2)
        det2 = client.get(f"/api/question-bank/{item_id}").json()
        stems = [q["stem"] for q in det2["latest_remix"]["questions"]]
        assert len(stems) == 2
        assert all("第二" in s for s in stems)
        assert all("第一" not in s for s in stems)
        assert det2["latest_remix"]["practice_download_url"]
        assert det2["latest_remix"]["answer_download_url"]


def test_failed_remix_keeps_previous_latest():
    with TestClient(app) as client:
        _, _, item_id, _ = _approved_structured(client)

        def ok(*args, **kwargs):
            return _questions(kwargs.get("n", 1), "成功稿")

        with patch("app.services.remix_run.generate_practice_set", side_effect=ok), patch(
            "app.services.remix_persist.render_practice_pdf", side_effect=_fake_render
        ), patch("app.services.remix_persist.render_answer_pdf", side_effect=_fake_render):
            j1 = client.post(f"/api/question-bank/{item_id}/remix-similar", json={"count": 1})
            assert j1.status_code == 200
            polled1 = client.get(f"/api/question-bank/remix-jobs/{j1.json()['job_id']}")
            assert polled1.json()["status"] == "succeeded"

        def boom(*args, **kwargs):
            raise RuntimeError("nope")

        with patch("app.services.remix_run.generate_practice_set", side_effect=boom):
            j2 = client.post(f"/api/question-bank/{item_id}/remix-similar", json={"count": 1})
            assert j2.status_code == 200
            polled = client.get(f"/api/question-bank/remix-jobs/{j2.json()['job_id']}")
            assert polled.json()["status"] == "failed"
        body = client.get(f"/api/question-bank/{item_id}").json()
        assert "成功稿" in body["latest_remix"]["questions"][0]["stem"]