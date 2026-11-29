"""US-09 / UR-07 / FR-D01: chair decisions remain private; SR-10 audit."""

from datetime import UTC, datetime
from io import BytesIO

import pytest
from sqlalchemy import event, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import Conference, DecisionAudit, DecisionPaperRevision, Paper, Submission
from app.models.paper import PaperMetadata
from test_conference_submissions import app as app, signed_in_client, submissions
from test_papers import _pdf_bytes


@pytest.fixture
def decision_app(app):
    now = datetime(2026, 11, 16, 12)
    with Session(app.extensions['db_engine']) as session, session.begin():
        session.add(Paper(id='paper', user_id='chair-1', pdf='synthetic.pdf', title='Synthetic',
                          abstract='Test', authors='Test Author', created_at=now, updated_at=now,
                          metadata_version='paper'))
        session.flush()
        session.add(Submission(id='submission', user_id='chair-1', paper_id='paper',
                               conference_id='conference-1', created_at=now, updated_at=now))
    return app


def save(client, decision='accepted', conference='conference-1', submission='submission', version='paper'):
    return client.put(
        f'/api/conferences/{conference}/submissions/{submission}/decision',
        json={'decision': decision, 'paperVersion': version},
    )


@pytest.mark.parametrize('decision', ['accepted', 'rejected'])
def test_owner_records_private_audited_decision(decision_app, decision):
    client = signed_in_client(decision_app, 'chair-1', 'chair')
    response = save(client, decision)
    assert response.status_code == 200
    assert response.json['submission']['status'] == decision
    with Session(decision_app.extensions['db_engine']) as session:
        submission = session.get(Submission, 'submission')
        paper = session.get(Paper, 'paper')
        assert submission is not None
        assert paper is not None
        assert submission.status == decision
        assert submission.decision_released_at is None
        assert paper.decision is None
        audit = session.execute(text('SELECT actor_id, action, created_at FROM decision_audit')).one()
        assert audit.actor_id == 'chair-1'
        assert audit.action == decision
        assert audit.created_at is not None
    assert save(client, decision).status_code == 200
    with Session(decision_app.extensions['db_engine']) as session:
        assert session.scalar(text('SELECT count(*) FROM decision_audit')) == 1


@pytest.mark.parametrize('subject,role,code', [(None, None, 401), ('chair-1', 'author', 403),
                                              ('chair-1', 'reviewer', 403), ('chair-2', 'chair', 403)])
def test_denied_decisions(decision_app, subject, role, code, caplog):
    client = signed_in_client(decision_app, subject, role) if subject else decision_app.test_client()
    response = save(client)
    assert response.status_code == code
    assert response.json['referenceId'] in caplog.text
    with Session(decision_app.extensions['db_engine']) as session:
        submission = session.get(Submission, 'submission')
        assert submission is not None
        assert submission.status == 'pending'


@pytest.mark.parametrize('value', ['Accepted', 'withdrawn', '', None, [], 1])
def test_invalid_decision(decision_app, value):
    client = signed_in_client(decision_app, 'chair-1', 'chair')
    assert save(client, value).status_code == 400


@pytest.mark.parametrize('conference,submission,code', [('conference-2', 'submission', 403),
                                                        ('conference-1', 'missing', 404)])
def test_wrong_submission(decision_app, conference, submission, code):
    client = signed_in_client(decision_app, 'chair-1', 'chair')
    assert save(client, conference=conference, submission=submission).status_code == code


def test_withdrawn_and_released_cannot_change(decision_app):
    client = signed_in_client(decision_app, 'chair-1', 'chair')
    with Session(decision_app.extensions['db_engine']) as session, session.begin():
        submission = session.get(Submission, 'submission')
        assert submission is not None
        submission.status = 'withdrawn'
    assert save(client).status_code == 409
    with Session(decision_app.extensions['db_engine']) as session, session.begin():
        submission = session.get(Submission, 'submission')
        assert submission is not None
        submission.status = 'accepted'
        submission.decision_released_at = datetime(2026, 11, 16, 12)
    assert save(client, 'rejected').status_code == 409


def test_audit_failure_rolls_back_decision_and_snapshot(decision_app, caplog):
    client = signed_in_client(decision_app, 'chair-1', 'chair')

    def fail_audit_insert(mapper, connection, audit):
        raise SQLAlchemyError('confidential database detail')

    event.listen(DecisionAudit, 'before_insert', fail_audit_insert)
    try:
        response = save(client)
    finally:
        event.remove(DecisionAudit, 'before_insert', fail_audit_insert)

    assert response.status_code == 503
    assert response.json['referenceId'] in caplog.text
    assert 'confidential' not in caplog.text
    assert 'confidential' not in response.get_data(as_text=True)
    with Session(decision_app.extensions['db_engine']) as session:
        submission = session.get(Submission, 'submission')
        assert submission is not None
        assert submission.status == 'pending'
        assert submission.decision_revision_id is None
        assert session.scalar(select(DecisionAudit)) is None
        assert session.scalar(select(DecisionPaperRevision)) is None


def test_saving_an_imported_decision_records_an_audit_once(decision_app):
    with Session(decision_app.extensions['db_engine']) as session, session.begin():
        submission = session.get(Submission, 'submission')
        assert submission is not None
        submission.status = 'accepted'

    chair = signed_in_client(decision_app, 'chair-1', 'chair')
    assert save(chair).status_code == 200
    assert save(chair).status_code == 200
    with Session(decision_app.extensions['db_engine']) as session:
        audit = session.scalars(select(DecisionAudit)).one()
        assert (audit.actor_id, audit.action, audit.submission_id) == (
            'chair-1', 'accepted', 'submission',
        )


@pytest.fixture
def author_submission(app, tmp_path, monkeypatch):
    app.config['UPLOAD_DIR'] = tmp_path / 'papers'
    monkeypatch.setattr(
        'app.services.submission_facade.extract_pdf_metadata',
        lambda path: PaperMetadata(None, None, None, None, None),
    )

    class SubmissionTime(datetime):
        @classmethod
        def now(cls, tz=None):
            timestamp = datetime(2026, 11, 16, 11, tzinfo=UTC)
            return timestamp.astimezone(tz) if tz else timestamp.replace(tzinfo=None)

    monkeypatch.setattr('app.repositories.paper_repository.datetime', SubmissionTime)
    author = signed_in_client(app, 'actual-author', 'author')
    app.config['TEST_VERIFIED_TOKENS']['actual-author-author-token'].update(
        given_name='Ada', family_name='Author', email='ada@example.test',
    )
    upload = author.post(
        '/api/papers/pdf',
        data={'pdf': (BytesIO(_pdf_bytes()), 'paper.pdf')},
        content_type='multipart/form-data',
    )
    assert upload.status_code == 201
    return author, {
        'pdf': upload.json['pdf'], 'title': 'Synthetic paper',
        'abstract': 'Test', 'authors': 'Ada Author', 'conferenceId': 'conference-1',
    }


def test_chair_can_decide_on_paper_submitted_by_author(app, author_submission):
    author, payload = author_submission
    paper = author.post('/api/papers', json=payload)
    assert paper.status_code == 201

    chair = signed_in_client(app, 'chair-1', 'chair')
    listing = submissions(chair, 'conference-1')
    row, = listing.json['submissions']
    assert row['paperTitle'] == 'Synthetic paper'
    assert row['authorName'] == 'Ada Author'
    assert row['status'] == 'pending'

    assert save(chair, submission=row['id'], version=row['paperVersion']).status_code == 200
    assert submissions(chair, 'conference-1').json['submissions'][0]['status'] == 'accepted'
    assert submissions(author, 'conference-1').status_code == 403
    author_view = author.get(f"/api/papers/{paper.json['id']}")
    assert author_view.status_code == 200
    assert author_view.json == paper.json


def test_decision_rejects_a_version_the_chair_has_not_reviewed(app, author_submission):
    author, payload = author_submission
    paper = author.post('/api/papers', json=payload).json
    chair = signed_in_client(app, 'chair-1', 'chair')
    row, = submissions(chair, 'conference-1').json['submissions']
    assert author.patch(f"/api/papers/{paper['id']}", json={'title': 'Revised paper'}).status_code == 200

    response = save(chair, submission=row['id'], version=row['paperVersion'])
    assert response.status_code == 409
    assert 'refresh' in response.json['error'].lower()
    assert submissions(chair, 'conference-1').json['submissions'][0]['status'] == 'pending'


def test_saved_decision_keeps_the_reviewed_version_after_author_edits(app, author_submission):
    author, payload = author_submission
    paper = author.post('/api/papers', json=payload).json
    chair = signed_in_client(app, 'chair-1', 'chair')
    original, = submissions(chair, 'conference-1').json['submissions']
    submission_id = original['id']
    version = original['paperVersion']
    assert save(chair, submission=submission_id, version=version).status_code == 200

    author_edit = author.patch(f"/api/papers/{paper['id']}", json={
        'title': 'Updated title', 'authors': 'Ada Author, Bob Author',
    })
    assert author_edit.status_code == 200
    assert set(author_edit.json) == set(paper)
    edited, = submissions(chair, 'conference-1').json['submissions']
    assert edited['paperTitle'] == 'Updated title'
    assert edited['paperVersion'] != version
    assert edited['recordedPaper'] == {'title': 'Synthetic paper', 'version': version}
    assert save(chair, submission=submission_id, version=version).status_code == 200
    with Session(app.extensions['db_engine']) as session:
        assert session.scalar(text('SELECT count(*) FROM decision_audit')) == 1

    assert save(chair, submission=submission_id, version=edited['paperVersion']).status_code == 200
    latest, = submissions(chair, 'conference-1').json['submissions']
    assert latest['recordedPaper'] == {'title': 'Updated title', 'version': edited['paperVersion']}
    with Session(app.extensions['db_engine']) as session:
        rows = session.execute(text('''
            SELECT revision.title, revision.authors
            FROM decision_audit AS audit JOIN decision_paper_revision AS revision
              ON audit.paper_revision_id = revision."ID"
        ''')).all()
        assert set(rows) == {
            ('Synthetic paper', 'Ada Author'),
            ('Updated title', 'Ada Author, Bob Author'),
        }


def test_decision_requires_a_paper_version(decision_app):
    chair = signed_in_client(decision_app, 'chair-1', 'chair')
    response = chair.put(
        '/api/conferences/conference-1/submissions/submission/decision',
        json={'decision': 'accepted'},
    )
    assert response.status_code == 400


@pytest.mark.parametrize('conference_id, expected', [('missing', 404), ('guest-conference', 404), ('conference-1', 409)])
def test_unavailable_conference_does_not_save_paper(app, author_submission, conference_id, expected):
    author, payload = author_submission
    if conference_id == 'conference-1':
        with Session(app.extensions['db_engine']) as session, session.begin():
            conference = session.get(Conference, conference_id)
            assert conference is not None
            conference.deadline = datetime(2026, 11, 16, 11)

    assert author.post('/api/papers', json={**payload, 'conferenceId': conference_id}).status_code == expected
    with Session(app.extensions['db_engine']) as session:
        assert session.scalar(select(Paper)) is None
        assert session.scalar(select(Submission)) is None


@pytest.mark.parametrize('conference_id', [None, '', [], 'x' * 256, '\ud800'])
def test_invalid_conference_id_is_rejected(app, author_submission, conference_id):
    author, payload = author_submission
    response = author.post('/api/papers', json={**payload, 'conferenceId': conference_id})
    assert response.status_code == 400
    with Session(app.extensions['db_engine']) as session:
        assert session.scalar(select(Paper)) is None
        assert session.scalar(select(Submission)) is None


def test_submission_insert_failure_rolls_back_paper(app, author_submission):
    author, payload = author_submission

    def fail_insert(mapper, connection, submission):
        raise SQLAlchemyError('test submission insert failure')

    event.listen(Submission, 'before_insert', fail_insert)
    try:
        assert author.post('/api/papers', json=payload).status_code == 503
    finally:
        event.remove(Submission, 'before_insert', fail_insert)

    with Session(app.extensions['db_engine']) as session:
        assert session.scalar(select(Paper)) is None
        assert session.scalar(select(Submission)) is None


def test_daily_limit_prevents_a_fourth_submission_to_the_same_conference(app, author_submission):
    author, payload = author_submission
    for _ in range(3):
        assert author.post('/api/papers', json=payload).status_code == 201
    assert author.post('/api/papers', json=payload).status_code == 409
    assert author.post('/api/papers', json={**payload, 'conferenceId': 'conference-2'}).status_code == 201
    with Session(app.extensions['db_engine']) as session:
        assert len(session.scalars(select(Paper)).all()) == 4
        assert len(session.scalars(select(Submission)).all()) == 4


@pytest.mark.parametrize('payload', [None, [], 'accepted', {}])
def test_malformed_decision_body(decision_app, payload):
    client = signed_in_client(decision_app, 'chair-1', 'chair')
    response = client.put(
        '/api/conferences/conference-1/submissions/submission/decision', json=payload)
    assert response.status_code == 400
