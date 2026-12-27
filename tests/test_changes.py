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
    change = {
        "created_at": when,
        "updated_at": when,
        "title": "Update checkout",
        "iid": 8,
        "number": 8,
        "user": me,
        "author": me,
        "web_url": "https://example.org",
        "html_url": "https://example.org",
        "head": {"ref": "feat/PAY-9"},
        "source_branch": "feat/PAY-9",
    }
    review = {
        "id": 123,
        "system": False,
        "type": "DiffNote",
        "state": "APPROVED",
        "created_at": when,
        "submitted_at": when,
        "user": me,
        "author": me,
    }

    def request(url, auth, params):
        assert auth == "Bearer example"
        if url.endswith("/user"):
            return me
        if url.endswith(("/comments", "/issues")):
            return []
        if url.endswith(("/notes", "/reviews")):
            return [
                review,
                dict(review, id=124, user=other, author=other),
                dict(review, id=125, submitted_at=None, system=True),
            ]
        return [change, dict(change, number=9, iid=9, user=other, author=other, created_at=earlier)]

    monkeypatch.setattr(provider, "request", request)
    monkeypatch.setattr(provider, "credential", lambda name: "example")
    window = DateRange.ending(date(2026, 12, 25), 1, UTC)
    events = list(provider.collect(window, {"repositories": ["team/project"]}))
    assert [item.kind for item in events] == [
        ActivityType.PULL_REQUEST,
        ActivityType.CODE_REVIEW,
        ActivityType.CODE_REVIEW,
    ]
    (work,) = correlate(events)
    assert work.key == "PAY-9"
    assert len(work.activities) == 3


def test_merge_in_window_for_older_authored_pr():
    from logit.providers.changes import activity

    window = DateRange.ending(date(2026, 1, 2), 1, UTC)
    pr = {"created_at": "2025-12-25T12:00:00Z", "merged_at": "2026-01-02T12:00:00Z", "title": "Fix"}
    items = list(activity(window, "github", "org/repo", pr, 17, "topic", ""))
    assert [item.id for item in items] == ["org/repo#17/merged"]
    assert items[0].title == "Merged · Fix"


def test_unambiguous_branch_and_review_override():
    from logit.domain import Activity

    window = DateRange.ending(date(2026, 1, 2), 1, UTC)
    commit = Activity("git", "sha", window.start, "Fix", "repo", branch="fix", kind=ActivityType.COMMIT)
    pr = Activity(
        "github",
        "org/repo#17",
        window.start,
        "PAY-8 fix",
        "org/repo",
        branch="fix",
        kind=ActivityType.PULL_REQUEST,
        change_id="17",
    )
    review = Activity(
        "github",
        "org/repo#17/review/1",
        window.start,
        "PAY-8 fix",
        "org/repo",
        branch="fix",
        kind=ActivityType.CODE_REVIEW,
        change_id="17",
    )
    assert len(correlate([commit, pr, review])) == 1
    assert correlate([review], {pr.identity: "OPS-7"})[0].key == "OPS-7"
    other = Activity(
        "gitlab",
        "other/repo!2",
        window.start,
        "OPS-2",
        "other/repo",
        branch="fix",
        kind=ActivityType.PULL_REQUEST,
        change_id="2",
    )
    assert any(not w.key and commit in w.activities for w in correlate([commit, pr, other]))


@pytest.mark.parametrize("provider", [github, gitlab])
def test_issue_actor_review_and_comment_attribution(provider, monkeypatch):
    when = "2026-01-02T18:30:00Z"
    old = "2025-12-01T18:30:00Z"
    me, other = {"id": 1}, {"id": 2}
    link = "https://example.test"
    change = dict(
        created_at=old,
        updated_at=when,
        merged_at=when,
        title="PAY-3 Repair",
        number=5,
        iid=5,
        user=other,
        author=other,
        head={"ref": "topic"},
        source_branch="topic",
        html_url=link,
        web_url=link,
        merge_user=me,
    )
    issue = dict(change, created_at=when, title="Fix", number=4, iid=4, author=me, user=me)
    event = dict(
        id=10, created_at=when, user=me, actor=me, author=me, state="closed", event="closed", body="Private text"
    )
    review = dict(event, state="CHANGES_REQUESTED", submitted_at=when, system=True, body="requested changes")

    def get(url, **kwargs):
        suffix = url.split("/")[-1]
        if suffix == "user":
            return me
        if suffix in ("pulls", "merge_requests"):
            return [change]
        if suffix == "5":
            return {"merged_by": me}
        if suffix == "issues":
            return [issue, dict(issue, pull_request={}), dict(issue, iid=7, number=7, author=other, user=other)]
        if suffix in ("events", "resource_state_events"):
            return [event, dict(event, id=3, actor=other, user=other), dict(event, id=4, created_at=old)]
        if suffix == "notes":
            return [review, dict(event, id=11, system=False), dict(review, id=12, body="changed title")]
        if suffix == "comments":
            return [event, dict(event, id=33, user=other)]
        assert suffix == "reviews"
        return [review]

    monkeypatch.setattr(provider, "request", get)
    monkeypatch.setattr(provider, "credential", lambda _: "example")
    window = DateRange.ending(date(2026, 1, 2), 1, UTC)
    events = list(provider.collect(window, {"repositories": ["org/repo"]}))
    assert len({item.identity for item in events}) == len(events) == 6
    assert [e.title.split(" · ")[0] for e in events] == [
        "Merged another author’s change",
        "Changes requested",
        "Review comment",
        "Opened",
        "Closed",
        "Closed",
    ]
    assert all("Private text" not in e.title for e in events)
    assert {w.key for w in correlate(events)} == {"PAY-3", "org/repo#4", "org/repo#7"}
