import uuid
from datetime import datetime
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy.dialects.postgresql import UUID
from app.extensions import db

ph = PasswordHasher()

class User(db.Model):
    __tablename__ = "users"
    
    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    username = db.Column(db.String(50), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    is_verified = db.Column(db.Boolean, nullable=False, default=False)

    display_name = db.Column(db.String(100), nullable=False)
    avatar_url = db.Column(db.String(512), nullable=True)
    bio = db.Column(db.String(160), nullable=True)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # adding the last seen feature
    last_seen = db.Column(db.DateTime, default=datetime.utcnow, index=True, nullable=True)
    
    def __init__(self, email, username, display_name, **kwargs):
        super().__init__(**kwargs)
        
        self.email = email.strip().lower()
        self.username = username.strip().lower()
        self.display_name = display_name.strip()
    
    def set_password(self, password: str) -> None:
        if not password or len(password) < 8:
            raise ValueError("Password must be at least 8 characters long")
        self.password_hash = ph.hash(password)
        
    def check_password(self, password: str) -> bool:
        try:
            return ph.verify(self.password_hash, password)
        except VerifyMismatchError:
            return False
        
    def __repr__(self):
        return f"<User username={self.username} email={self.email}>"
        
