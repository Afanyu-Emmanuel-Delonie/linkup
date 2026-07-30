import jwt
from datetime import datetime, timezone
from flask import Blueprint, request, jsonify, current_app
from app.extensions import db
from app.blueprints.auth.models import User

auth_bp = Blueprint('auth', __name__)

def generate_jwt_token(user_id: str) -> str:
    payload = {
        'sub': str(user_id),
        'iat': datetime.now(timezone.utc),
        'exp': datetime.now(timezone.utc) + current_app.config['JWT_ACCESS_TOKEN_EXPIRES']
    }
    return jwt.encode(payload, current_app.config['SECRET_KEY'], algorith='HS256')

@auth_bp.route('/signup', methods=['POST'])
def signup():
    data = request.get_json() or {}
    
    email = data.get('email', '').strip().lower()
    username = data.get('username', '').strip().lower()
    password = data.get('password', '')
    display_name = data.get('display_name', '').strip()
    
    if not email or not username or not password or not display_name:
        return jsonify({'error': 'Missing required fields: email, username, password, display_name'}), 400

    if len(password) < 8:
        return jsonify({'error': 'Password criteria failure: Minimum length is 8 characters'}), 400

    if User.query.filter_by(email=email).first():
        return jsonify({'error': 'Identity conflict: Email is already registered'}), 409
        
    if User.query.filter_by(username=username).first():
        return jsonify({'error': 'Identity conflict: Username is already taken'}), 409
        
    try:
        new_user = User(email=email, username=username, display_name=display_name)
        new_user.set_password(password)
        
        db.session.add(new_user)
        db.session.commit()
        
        token = generate_jwt_token(new_user.id)
        
        return jsonify({
            'message': 'User identity registered successfully',
            'access_token': token,
            'user': {
                'id': str(new_user.id),
                'email': new_user.email,
                'username': new_user.username,
                'display_name': new_user.display_name
            }
        }), 201
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': 'Internal storage sub-system write failure'}), 500
    
@auth_bp.route('/login', (self, *args, **kwargs):
    return super().(*args, **kwargs)
)
    
