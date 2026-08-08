from flask import session
from flask_socketio import emit
from app.extensions import socketio
from app.blueprints.chat.service import ChatError, send_message as send_message_service, mark_delivered, mark_read
from app.ws.rate_limit import is_rate_limited

MAX_MESSAGES_PER_WINDOW = 20
MESSAGE_WINDOW_SECONDS = 10
MAX_TYPING_EVENTS_PER_WINDOW = 30
TYPING_WINDOW_SECONDS = 10


def _current_user_id():
    return session.get('user_id')


def _emit_error(event, message):
    emit('error', {'event': event, 'error': message})


@socketio.on('send_message')
def handle_send_message(data):
    user_id = _current_user_id()
    if not user_id:
        return False

    if is_rate_limited('send_message', user_id, MAX_MESSAGES_PER_WINDOW, MESSAGE_WINDOW_SECONDS):
        _emit_error('send_message', 'You are sending messages too fast. Slow down.')
        return

    data = data or {}
    peer_id = data.get('peer_id')
    content = data.get('content')
    client_id = data.get('client_id')

    if not peer_id:
        _emit_error('send_message', 'peer_id is required')
        return

    try:
        message = send_message_service(user_id, peer_id, content)
    except ChatError as e:
        _emit_error('send_message', e.message)
        return

    payload = message.to_dict()

    # Ack to every one of the sender's own open tabs/devices, so the UI can
    # move the message from "sending" to "sent" (single gray tick).
    emit('message_sent', {'client_id': client_id, 'message': payload}, to=f"user_{user_id}")

    # Deliver to the recipient's room. If they're offline this is simply a
    # no-op -- they'll pick the message up via the catch-up sync API on reconnect.
    emit('new_message', {'message': payload}, to=f"user_{peer_id}")


@socketio.on('message_delivered')
def handle_message_delivered(data):
    user_id = _current_user_id()
    if not user_id:
        return False

    data = data or {}
    message_id = data.get('message_id')
    if not message_id:
        _emit_error('message_delivered', 'message_id is required')
        return

    try:
        message, room = mark_delivered(user_id, message_id)
    except ChatError as e:
        _emit_error('message_delivered', e.message)
        return

    emit('message_status', {
        'message_id': message.id,
        'room_id': room.id,
        'status': 'delivered',
    }, to=f"user_{message.sender_id}")


@socketio.on('message_read')
def handle_message_read(data):
    user_id = _current_user_id()
    if not user_id:
        return False

    data = data or {}
    room_id = data.get('room_id')
    up_to_id = data.get('up_to_id')
    if not room_id or up_to_id is None:
        _emit_error('message_read', 'room_id and up_to_id are required')
        return

    try:
        room, updated_count = mark_read(user_id, room_id, up_to_id)
    except ChatError as e:
        _emit_error('message_read', e.message)
        return

    if updated_count == 0:
        return

    peer_id = room.user_two_id if str(room.user_one_id) == str(user_id) else room.user_one_id
    emit('message_status', {
        'room_id': room.id,
        'up_to_id': up_to_id,
        'status': 'read',
    }, to=f"user_{peer_id}")


@socketio.on('typing')
def handle_typing(data):
    user_id = _current_user_id()
    if not user_id:
        return False

    if is_rate_limited('typing', user_id, MAX_TYPING_EVENTS_PER_WINDOW, TYPING_WINDOW_SECONDS):
        return  # silently drop -- typing spam isn't worth bothering the client with an error

    data = data or {}
    peer_id = data.get('peer_id')
    if not peer_id:
        return

    emit('typing', {'peer_id': str(user_id), 'is_typing': bool(data.get('is_typing'))}, to=f"user_{peer_id}")
