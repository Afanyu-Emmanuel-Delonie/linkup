import uuid
from datetime import datetime
from app.extensions import db
from app.blueprints.auth.models import User
from app.blueprints.chat.model import DirectMessageRoom, DirectMessage, MAX_MESSAGE_LENGTH


class ChatError(Exception):
    """Raised for any chat operation that should be reported back to the
    caller as a 4xx-style error (bad input, not found, not authorized)."""
    def __init__(self, message, status_code=400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _to_uuid(value):
    try:
        return uuid.UUID(str(value))
    except (ValueError, AttributeError, TypeError):
        raise ChatError('Invalid user id', 400)


def _to_int(value, field_name):
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ChatError(f'Invalid {field_name}', 400)


def get_room_for_participant(room_id, user_id):
    """Loads a room and verifies `user_id` is one of its two participants.
    A non-participant gets the same 404 as a room that doesn't exist at all,
    so probing random room ids can't be used to confirm a room exists."""
    room = db.session.get(DirectMessageRoom, str(room_id))
    if room is None:
        raise ChatError('Conversation not found', 404)

    user_id = _to_uuid(user_id)
    if user_id not in (room.user_one_id, room.user_two_id):
        raise ChatError('Conversation not found', 404)

    return room


def _validate_peer(user_id, peer_id):
    user_id = _to_uuid(user_id)
    peer_id = _to_uuid(peer_id)
    if user_id == peer_id:
        raise ChatError("Can't open a conversation with yourself", 400)
    if db.session.get(User, peer_id) is None:
        raise ChatError('User not found', 404)
    return user_id, peer_id


def find_conversation(user_id, peer_id):
    """Read-only lookup: returns the existing room for this pair, or None if
    they've never messaged. Does not create anything, so it's safe to call
    from a GET request."""
    user_id, peer_id = _validate_peer(user_id, peer_id)
    lo, hi = sorted((user_id, peer_id))
    return DirectMessageRoom.query.filter_by(user_one_id=lo, user_two_id=hi).first()


def open_conversation(user_id, peer_id):
    """Gets or creates the DM room between user_id and peer_id. Validates the
    peer exists and isn't the caller themselves."""
    user_id, peer_id = _validate_peer(user_id, peer_id)
    return DirectMessageRoom.get_or_create(user_id, peer_id)


def send_message(sender_id, peer_id, content: str) -> DirectMessage:
    content = (content or '').strip()
    if not content:
        raise ChatError('Message content cannot be empty', 400)
    if len(content) > MAX_MESSAGE_LENGTH:
        raise ChatError(f'Message exceeds the {MAX_MESSAGE_LENGTH} character limit', 400)

    room = open_conversation(sender_id, peer_id)

    message = DirectMessage(room_id=room.id, sender_id=_to_uuid(sender_id), media_type='text')
    message.content = content
    db.session.add(message)
    db.session.commit()
    return message


def list_messages(user_id, room_id, before_id=None, limit=50):
    """Returns (room, messages) oldest-first, capped at `limit`. Pass the id
    of the oldest message currently loaded as `before_id` to page further back."""
    room = get_room_for_participant(room_id, user_id)
    limit = max(1, min(_to_int(limit, 'limit') if limit is not None else 50, 100))

    query = DirectMessage.query.filter_by(room_id=room.id)
    if before_id is not None:
        query = query.filter(DirectMessage.id < _to_int(before_id, 'before_id'))

    messages = query.order_by(DirectMessage.id.desc()).limit(limit).all()
    return room, list(reversed(messages))


def list_conversations(user_id):
    user_id = _to_uuid(user_id)
    rooms = DirectMessageRoom.query.filter(
        db.or_(DirectMessageRoom.user_one_id == user_id, DirectMessageRoom.user_two_id == user_id)
    ).all()

    conversations = []
    for room in rooms:
        peer_id = room.user_two_id if room.user_one_id == user_id else room.user_one_id
        peer = db.session.get(User, peer_id)
        last_message = room.messages.order_by(DirectMessage.id.desc()).first()
        unread_count = room.messages.filter(
            DirectMessage.sender_id != user_id, DirectMessage.read_at.is_(None)
        ).count()

        conversations.append({
            'room_id': room.id,
            'peer': {
                'id': str(peer.id),
                'username': peer.username,
                'display_name': peer.display_name,
                'avatar_url': peer.avatar_url,
            } if peer else None,
            'last_message': last_message.to_dict() if last_message else None,
            'unread_count': unread_count,
        })

    conversations.sort(
        key=lambda c: c['last_message']['created_at'] if c['last_message'] else '',
        reverse=True,
    )
    return conversations


def mark_delivered(user_id, message_id):
    """Recipient's client acknowledges receipt -- flips a message to the
    'delivered' (double gray tick) state. Only the recipient may do this."""
    user_id = _to_uuid(user_id)
    message = db.session.get(DirectMessage, _to_int(message_id, 'message_id'))
    if message is None:
        raise ChatError('Message not found', 404)

    room = get_room_for_participant(message.room_id, user_id)
    if message.sender_id == user_id:
        raise ChatError("Can't mark your own message delivered", 400)

    if message.delivered_at is None:
        message.delivered_at = datetime.utcnow()
        db.session.commit()

    return message, room


def mark_read(user_id, room_id, up_to_id):
    """Recipient viewed the conversation -- marks every message up to (and
    including) up_to_id sent by the *other* participant as read (and, if it
    somehow wasn't already, delivered too)."""
    user_id = _to_uuid(user_id)
    up_to_id = _to_int(up_to_id, 'up_to_id')
    room = get_room_for_participant(room_id, user_id)

    now = datetime.utcnow()
    updated = DirectMessage.query.filter(
        DirectMessage.room_id == room.id,
        DirectMessage.id <= up_to_id,
        DirectMessage.sender_id != user_id,
        DirectMessage.read_at.is_(None),
    ).update(
        {
            DirectMessage.read_at: now,
            DirectMessage.delivered_at: db.func.coalesce(DirectMessage.delivered_at, now),
        },
        synchronize_session=False,
    )
    db.session.commit()
    return room, updated


def sync_since(user_id, since_id=0, limit=200):
    """Catch-up feed: every message across all of the user's rooms with id >
    since_id, oldest first, capped at `limit`. Lets a client that missed live
    socket events (dead connection, app was closed) reconcile on reconnect."""
    user_id = _to_uuid(user_id)
    since_id = _to_int(since_id, 'since_id') if since_id is not None else 0
    limit = max(1, min(_to_int(limit, 'limit') if limit is not None else 200, 500))

    room_ids = [
        room.id for room in DirectMessageRoom.query.filter(
            db.or_(DirectMessageRoom.user_one_id == user_id, DirectMessageRoom.user_two_id == user_id)
        ).all()
    ]
    if not room_ids:
        return []

    return DirectMessage.query.filter(
        DirectMessage.room_id.in_(room_ids),
        DirectMessage.id > since_id,
    ).order_by(DirectMessage.id.asc()).limit(limit).all()
