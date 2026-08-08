import uuid
import jwt
from flask import request, session, current_app
from flask_socketio import join_room
from app.extensions import socketio, db
from app.blueprints.auth.jwt_utils import decode_jwt_token
from app.blueprints.auth.models import User
from app.ws.presence import set_user_online, refresh_user_heartbeat, schedule_user_disconnect


@socketio.on('connect')
def handle_connect(auth):
    """Validates the caller's access token and registers their socket as online."""
    if not auth or 'token' not in auth:
        return False

    try:
        user_id = decode_jwt_token(auth['token'])
    except (jwt.PyJWTError, KeyError):
        return False

    # Re-check against the DB, not just the token payload: a deleted account
    # shouldn't be able to keep using a still-unexpired access token.
    try:
        user_exists = db.session.get(User, uuid.UUID(user_id)) is not None
    except ValueError:
        return False
    if not user_exists:
        return False

    # Persisted via flask.session (not `request`), since Flask-SocketIO rebuilds
    # a fresh request context from scratch on every subsequent event for this sid.
    session['user_id'] = user_id
    join_room(f"user_{user_id}")

    set_user_online(user_id, request.sid)
    print(f"User {user_id} established connection channel.")


@socketio.on('heartbeat')
def handle_heartbeat():
    """Periodic tick emitted by client apps to refresh their active presence lease."""
    user_id = session.get('user_id')
    if user_id:
        refresh_user_heartbeat(user_id)


@socketio.on('disconnect')
def handle_disconnect():
    """Triggered when a socket drops. Debounces the offline transition so closing
    one tab doesn't mark a user offline while another tab/device is still connected."""
    user_id = session.get('user_id')
    if user_id:
        app = current_app._get_current_object()
        schedule_user_disconnect(user_id, request.sid, app)
        print(f"User {user_id} channel disconnected. Debouncing grace clock started.")
