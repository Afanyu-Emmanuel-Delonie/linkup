import time
import uuid
from threading import Thread
from datetime import datetime
from app.extensions import redis_client, socketio, db
from app.blueprints.auth.models import User

PRESENCE_PREFIX = "presence:user:"
SOCKETS_PREFIX = "sockets:user:"
HEARTBEAT_TTL = 30  # Seconds a heartbeat remains valid
GRACE_WINDOW = 10   # Seconds to wait before assuming a user is fully offline


def set_user_online(user_id, sid):
    """Registers one socket connection for a user. Only broadcasts an 'online'
    transition the first time any of their tabs/devices connects."""
    sockets_key = f"{SOCKETS_PREFIX}{user_id}"

    was_offline = redis_client.scard(sockets_key) == 0

    redis_client.sadd(sockets_key, sid)
    redis_client.setex(f"{PRESENCE_PREFIX}{user_id}", HEARTBEAT_TTL, "online")

    if was_offline:
        socketio.emit('presence_change', {'user_id': user_id, 'status': 'online'})


def refresh_user_heartbeat(user_id):
    """Keeps the hot-path presence token alive between socket events."""
    redis_client.setex(f"{PRESENCE_PREFIX}{user_id}", HEARTBEAT_TTL, "online")


def schedule_user_disconnect(user_id, sid, app):
    """Drops one socket for a user. The offline grace timer only starts once
    their last active connection (across all tabs/devices) is gone."""
    sockets_key = f"{SOCKETS_PREFIX}{user_id}"
    redis_client.srem(sockets_key, sid)

    if redis_client.scard(sockets_key) > 0:
        return  # user still has other active tabs/devices

    app_context = app.app_context()
    thread = Thread(target=_debounce_offline, args=(user_id, app_context))
    thread.daemon = True
    thread.start()


def _debounce_offline(user_id, app_context):
    """Background thread: waits out the grace window, then marks the user
    offline unless they reconnected (on this or another device) in the meantime."""
    time.sleep(GRACE_WINDOW)

    sockets_key = f"{SOCKETS_PREFIX}{user_id}"
    if redis_client.scard(sockets_key) > 0:
        return

    redis_client.delete(f"{PRESENCE_PREFIX}{user_id}")
    socketio.emit('presence_change', {'user_id': user_id, 'status': 'offline'})

    with app_context:
        try:
            # SQLAlchemy's identity-map lookup for a UUID primary key needs an
            # actual uuid.UUID, not the plain string we get from the JWT/session.
            user = db.session.get(User, uuid.UUID(user_id))
            if user:
                user.last_seen = datetime.utcnow()
                db.session.commit()
        except Exception:
            db.session.rollback()
