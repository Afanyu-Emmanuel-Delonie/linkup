import jwt
from datetime import datetime, timezone
from flask import Blueprint, request, jsonify, current_app
from app.extensions import db
from app.blueprints.auth.models import User

auth_bp = Blueprint('auth', __name__)

def generate_jwt_token(user_id: str) -> str:
    payload = {
        
    }
