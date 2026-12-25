from datetime import UTC, date

import pytest

from logit.domain import ActivityType, DateRange
from logit.providers.github import provider as github
from logit.providers.gitlab import provider as gitlab
from logit.services.correlation import correlate


@pytest.mark.parametrize("source", ["github", "gitlab"])
def test_attributed_review_and_pr(monkeypatch, source):
    provider = github if source == "github" else gitlab
    when = "2026-12-25T11:30:00Z"
    earlier = "2026-12-20T11:30:00Z"
    me = {"id": 12}
    other = {"id": 13}
    change = {"created_at": when, "updated_at": when, "title": "Update checkout",
              "iid": 8, "number": 8, "user": me, "author": me, "web_url": "https://example.org",
              "html_url": "https://example.org", "head": {"ref": "feat/PAY-9"}, "source_branch": "feat/PAY-9"}
    review = {"id": 123, "system": False, "type": "DiffNote", "state": "APPROVED",
              "created_at": when, "submitted_at": when, "user": me, "author": me}

    def request(url, auth, params):
        assert auth == "Bearer example"
        if url.endswith("/user"):
            return me
        if url.endswith(("/notes", "/reviews")):
            return [review, dict(review, id=124, user=other, author=other),
                    dict(review, id=125, submitted_at=None, system=True)]
        return [change, dict(change, number=9, iid=9, user=other, author=other, created_at=earlier)]

    monkeypatch.setattr(provider, "request", request)
    monkeypatch.setattr(provider, "credential", lambda name: "example")
    window = DateRange.ending(date(2026, 12, 25), 1, UTC)
    events = list(provider.collect(window, {"repositories": ["team/project"]}))
    assert [item.kind for item in events] == [
        ActivityType.PULL_REQUEST, ActivityType.CODE_REVIEW, ActivityType.CODE_REVIEW,
    ]
    work, = correlate(events)
    assert work.key == "PAY-9"
    assert len(work.activities) == 3
