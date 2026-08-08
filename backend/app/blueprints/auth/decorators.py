import uuid
from functools import wraps
import jwt
from flask import request, jsonify, g
from app.extensions import db
from app.blueprints.auth.models import User
from app.blueprints.auth.jwt_utils import decode_jwt_token


def token_required(fn):
    """Requires a valid `Authorization: Bearer <token>` header. On success,
    sets g.current_user (loaded from the DB, so a deleted account can't keep
    using an old token) and g.current_user_id (its string id)."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        auth_header = request.headers.get('Authorization', '')
        if not auth_header.startswith('Bearer '):
            return jsonify({'error': 'Missing or invalid Authorization header'}), 401

        token = auth_header[len('Bearer '):].strip()
        try:
            user_id = decode_jwt_token(token)
            # SQLAlchemy's identity-map lookup for a UUID primary key needs an
            # actual uuid.UUID, not the plain string decoded from the token.
            user = db.session.get(User, uuid.UUID(user_id))
        except (jwt.PyJWTError, KeyError, ValueError):
            return jsonify({'error': 'Invalid or expired token'}), 401

        if user is None:
            return jsonify({'error': 'Invalid or expired token'}), 401

        g.current_user = user
        g.current_user_id = user_id
        return fn(*args, **kwargs)
    return wrapper
