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