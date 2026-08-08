import jwt
from datetime import datetime, timezone
from flask import current_app


def generate_jwt_token(user_id) -> str:
    payload = {
        'sub': str(user_id),
        'iat': datetime.now(timezone.utc),
        'exp': datetime.now(timezone.utc) + current_app.config['JWT_ACCESS_TOKEN_EXPIRES']
    }
    return jwt.encode(payload, current_app.config['SECRET_KEY'], algorithm='HS256')


def decode_jwt_token(token: str) -> str:
    """Validates an access token and returns the user id it was issued for.
    Raises jwt.PyJWTError (expired/malformed/bad signature) or KeyError (no
    'sub' claim) on anything invalid -- callers must treat both as auth failure."""
    payload = jwt.decode(token, current_app.config['SECRET_KEY'], algorithms=['HS256'])
    return str(payload['sub'])
