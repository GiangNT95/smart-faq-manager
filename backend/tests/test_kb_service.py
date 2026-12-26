"""services.kb and the /admin/kb routes."""

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.auth import CurrentUser
from app.core.errors import NotFoundError
from app.db.session import get_db
from app.main import app
from app.models import KbEntry
from app.repositories import kb as kb_repo
from app.schemas.kb import KbEntryIn
from app.services.kb import archive_entry, create_entry, list_entries, update_entry

ADMIN = CurrentUser(id="admin-1", role="admin")


def entry_in(question="When are dividends paid?", answer="Once a year.", source_url=None):
    return KbEntryIn(question=question, answer=answer, source_url=source_url)


def test_input_is_stripped_and_blank_url_becomes_none():
    body = entry_in(question="  When?  ", answer=" Once. ", source_url="  ")
    assert (body.question, body.answer, body.source_url) == ("When?", "Once.", None)


def test_blank_answer_is_rejected():
    with pytest.raises(ValidationError):
        entry_in(answer="   ")


def test_create_and_list(db):
    created = create_entry(db, ADMIN, entry_in(source_url="https://example.com/dividends"))
    second = create_entry(db, ADMIN, entry_in(question="Where is the annual report?"))

    assert created.updated_at is not None
    assert [e.id for e in list_entries(db)] == [created.id, second.id]
    assert list_entries(db)[0].source_url == "https://example.com/dividends"


def test_update_replaces_every_field(db):
    created = create_entry(db, ADMIN, entry_in(source_url="https://example.com/old"))
    updated = update_entry(db, ADMIN, created.id, entry_in(answer="Twice a year."))

    assert (updated.answer, updated.source_url) == ("Twice a year.", None)
    assert db.get(KbEntry, created.id).answer == "Twice a year."


def test_archive_hides_the_entry_but_keeps_the_row(db):
    created = create_entry(db, ADMIN, entry_in())
    archive_entry(db, ADMIN, created.id)

    assert list_entries(db) == []
    assert kb_repo.list_active(db) == []  # so it leaves the prompt too
    assert db.get(KbEntry, created.id).archived_at is not None


def test_archived_entry_cannot_be_edited_or_archived_again(db):
    created = create_entry(db, ADMIN, entry_in())
    archive_entry(db, ADMIN, created.id)

    with pytest.raises(NotFoundError):
        update_entry(db, ADMIN, created.id, entry_in())
    with pytest.raises(NotFoundError):
        archive_entry(db, ADMIN, created.id)


def test_missing_entry(db):
    with pytest.raises(NotFoundError):
        update_entry(db, ADMIN, 9999, entry_in())


def test_kb_routes(db):
    app.dependency_overrides[get_db] = lambda: db
    admin = {"X-User-Id": "admin-1", "X-Role": "admin"}
    body = {"question": "When are dividends paid?", "answer": "Once a year."}
    try:
        client = TestClient(app)
        created = client.post("/admin/kb", json=body, headers=admin)
        entry_id = created.json()["id"]
        updated = client.put(
            f"/admin/kb/{entry_id}", json={**body, "answer": "Twice."}, headers=admin
        )
        listed = client.get("/admin/kb", headers=admin)
        archived = client.delete(f"/admin/kb/{entry_id}", headers=admin)
        archived_again = client.delete(f"/admin/kb/{entry_id}", headers=admin)
        blank = client.post("/admin/kb", json={**body, "answer": " "}, headers=admin)
        as_user = client.post("/admin/kb", json=body, headers={"X-User-Id": "u1"})
    finally:
        app.dependency_overrides.clear()

    assert created.status_code == 201
    assert updated.json()["answer"] == "Twice."
    assert [e["answer"] for e in listed.json()] == ["Twice."]
    assert archived.status_code == 204
    assert archived_again.status_code == 404
    assert blank.status_code == 422
    assert as_user.status_code == 403
