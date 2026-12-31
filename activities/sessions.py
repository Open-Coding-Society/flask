"""Starting and finishing a try. Every lookup is by the person as well as the id, so nobody reaches another's."""
from sqlalchemy.exc import IntegrityError

from __init__ import db
from activities.models import MAX_ID, ActivityError, ActivitySession
from activities.providers import PROVIDERS


def is_plain(value, limit):
    """Letters, digits and signs only, which every database keeps as they are."""
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        return False
    return value.isascii() and value.isprintable()


def text_field(body, name, limit, required=True):
    value = body.get(name)
    if value is None and not required:
        return None
    if not is_plain(value, limit):
        raise ActivityError(f"{name} must be plain text of 1 to {limit} characters")
    return value


def lesson_path(value):
    """A lesson's permalink as it is stored: '/csp/unit-4/build-a-pc', with no slash at the end."""
    path = value.rstrip('/') if isinstance(value, str) else ''
    if not path.startswith('/') or not is_plain(path, 255):
        raise ActivityError("lesson_id must be the lesson's permalink, such as /csp/unit-4/build-a-pc")
    return path


def find_by_client(user, client_id):
    return ActivitySession.query.filter_by(_user_id=user.id, _client_id=client_id).first()


def start(user, body):
    """(session, True) for a new try, or (session, False) when this client_id already started one."""
    provider = body.get('provider')
    if not isinstance(provider, str) or provider not in PROVIDERS:
        raise ActivityError(f"provider must be one of: {', '.join(PROVIDERS)}")
    lesson_id = lesson_path(body.get('lesson_id'))
    activity_id = text_field(body, 'activity_id', 120)
    client_id = text_field(body, 'client_id', 64)
    device = text_field(body, 'device', 64, required=False)

    session = find_by_client(user, client_id)
    created = session is None
    if created:
        session = ActivitySession(user.id, client_id, provider, lesson_id, activity_id, device)
        db.session.add(session)
        try:
            db.session.commit()
        except IntegrityError:  # the same request, at the same moment, got there first
            db.session.rollback()
            session = find_by_client(user, client_id)
            created = False
    if not session.same_activity(provider, lesson_id, activity_id):
        raise ActivityError("client_id already belongs to a try at another activity")
    return session, created


def finish(user, session_id, body):
    """The session with its evidence, or None when this person has no such session. Only the first finish counts."""
    if session_id > MAX_ID:
        return None
    session = ActivitySession.query.filter_by(id=session_id, _user_id=user.id).first()
    if session is None:
        return None
    if session.completed_at is None:
        evidence = PROVIDERS[session.provider].read_evidence(body)
        # Only a try that is still open, so two requests at the same moment can't both write
        ActivitySession.query.filter_by(id=session.id, _completed_at=None).update(evidence)
        db.session.commit()
    return session


def of_lesson(user, lesson_id):
    return ActivitySession.query.filter_by(_user_id=user.id, _lesson_id=lesson_id).all()
