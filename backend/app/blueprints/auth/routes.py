import jwt
from datetime import datetime, timezone
from sqlalchemy import or_
from flask import Blueprint, request, jsonify, current_app
from app.extensions import db
from app.blueprints.auth.models import User
from app.services import otp_service
from app.services.email_service import send_otp_email

auth_bp = Blueprint('auth', __name__)

RESEND_PURPOSES = {'signup', 'password_reset'}


def generate_jwt_token(user_id: str) -> str:
    payload = {
        'sub': str(user_id),
        'iat': datetime.now(timezone.utc),
        'exp': datetime.now(timezone.utc) + current_app.config['JWT_ACCESS_TOKEN_EXPIRES']
    }
    return jwt.encode(payload, current_app.config['SECRET_KEY'], algorithm='HS256')


def _public_user(user: User) -> dict:
    return {
        'id': str(user.id),
        'email': user.email,
        'username': user.username,
        'display_name': user.display_name
    }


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

    new_user = None
    try:
        # Phase 1: Stage and Commit the relational data securely inside PostgreSQL
        new_user = User(email=email, username=username, display_name=display_name)
        new_user.set_password(password)
        new_user.is_verified = False

        db.session.add(new_user)
        db.session.commit() 

    except Exception as db_err:
        db.session.rollback()  
        print(f"[DATABASE ENGINE ERROR] Postgres user write aborted: {str(db_err)}")
        return jsonify({'error': 'Internal storage sub-system write failure'}), 500

    try:
        # Phase 2: Execute Redis cache registration and fire off the network communication email
        otp = otp_service.generate_and_store_otp('signup', email)
        send_otp_email(email, otp, 'signup')

        return jsonify({
            'message': 'Account created. Enter the verification code sent to your email to activate it.',
            'user': _public_user(new_user)
        }), 201

    except Exception as external_svc_err:
        print(f"[CRITICAL INTEGRATION ERROR] External services failed post-commit: {str(external_svc_err)}")
        
        # Phase 3: The Compensating Transaction
        # If Redis or the SMTP engine fails, manually purge the user record to enforce absolute atomicity.
        try:
            db.session.delete(new_user)
            db.session.commit()
            print(f"[COMPENSATING SUCCESS] Rolled back PostgreSQL record for {email} cleanly.")
        except Exception as fatal_orphan_err:
            print(f"[FATAL DATA INCONSISTENCY] Failed to clean up user record: {str(fatal_orphan_err)}")

        return jsonify({'error': 'Verification delivery infrastructure failure. Please try again.'}), 500

@auth_bp.route('/verify-email', methods=['POST'])
def verify_email():
    data = request.get_json() or {}

    email = data.get('email', '').strip().lower()
    otp = data.get('otp', '').strip()

    if not email or not otp:
        return jsonify({'error': 'Missing required fields: email, otp'}), 400

    user = User.query.filter_by(email=email).first()
    if not user:
        return jsonify({'error': 'Invalid or expired code'}), 400

    if user.is_verified:
        return jsonify({'error': 'Account is already verified'}), 409

    if not otp_service.verify_otp('signup', email, otp):
        return jsonify({'error': 'Invalid or expired code'}), 400

    user.is_verified = True
    db.session.commit()

    token = generate_jwt_token(user.id)

    return jsonify({
        'message': 'Account verified successfully',
        'access_token': token,
        'user': _public_user(user)
    }), 200


@auth_bp.route('/resend-otp', methods=['POST'])
def resend_otp():
    data = request.get_json() or {}

    email = data.get('email', '').strip().lower()
    purpose = data.get('purpose', 'signup').strip().lower()

    if not email or purpose not in RESEND_PURPOSES:
        return jsonify({'error': 'Missing or invalid fields: email, purpose'}), 400

    generic_response = ({'message': 'If that account exists and needs a code, one has been sent'}, 200)

    user = User.query.filter_by(email=email).first()
    if not user:
        return jsonify(generic_response[0]), generic_response[1]

    if purpose == 'signup' and user.is_verified:
        return jsonify(generic_response[0]), generic_response[1]

    if otp_service.is_on_cooldown(purpose, email):
        return jsonify({'error': 'A code was already sent recently. Please wait before requesting another'}), 429

    otp = otp_service.generate_and_store_otp(purpose, email)
    send_otp_email(email, otp, purpose)

    return jsonify(generic_response[0]), generic_response[1]


@auth_bp.route('/login', methods=['POST'])
def login():
    data = request.get_json() or {}

    identifier = (data.get('identifier') or data.get('email') or data.get('username') or '').strip().lower()
    password = data.get('password', '')

    if not identifier or not password:
        return jsonify({'error': 'Missing required fields: identifier, password'}), 400

    user = User.query.filter(
        or_(User.email == identifier, User.username == identifier)
    ).first()

    if not user or not user.check_password(password):
        return jsonify({'error': 'Invalid identifier or password'}), 401

    if not user.is_verified:
        return jsonify({'error': 'Account not verified. Please verify your email before logging in'}), 403

    token = generate_jwt_token(user.id)

    return jsonify({
        'message': 'Login successful',
        'access_token': token,
        'user': _public_user(user)
    }), 200


@auth_bp.route('/forgot-password', methods=['POST'])
def forgot_password():
    data = request.get_json() or {}

    email = data.get('email', '').strip().lower()

    if not email:
        return jsonify({'error': 'Missing required field: email'}), 400

    generic_response = {'message': 'If that email is registered, a reset code has been sent'}

    user = User.query.filter_by(email=email).first()
    if not user:
        return jsonify(generic_response), 200

    if otp_service.is_on_cooldown('password_reset', email):
        return jsonify(generic_response), 200
    
    if otp_service.is_on_cooldown('password_reset', email):
        return jsonify(generic_response), 200

    otp = otp_service.generate_and_store_otp('password_reset', email)
    send_otp_email(email, otp, 'password_reset')

    return jsonify(generic_response), 200


@auth_bp.route('/reset-password', methods=['POST'])
def reset_password():
    data = request.get_json() or {}

    email = data.get('email', '').strip().lower()
    otp = data.get('otp', '').strip()
    new_password = data.get('new_password', '')

    if not email or not otp or not new_password:
        return jsonify({'error': 'Missing required fields: email, otp, new_password'}), 400

    if len(new_password) < 8:
        return jsonify({'error': 'Password criteria failure: Minimum length is 8 characters'}), 400

    user = User.query.filter_by(email=email).first()
    if not user:
        return jsonify({'error': 'Invalid or expired code'}), 400

    if not otp_service.verify_otp('password_reset', email, otp):
        return jsonify({'error': 'Invalid or expired code'}), 400

    user.set_password(new_password)
    db.session.commit()

    return jsonify({'message': 'Password reset successfully. Please log in with your new password'}), 200
