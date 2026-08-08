from app.extensions import db
from datetime import datetime
from cryptography.fernet import Fernet
from flask import current_app
import uuid

class DirectMessageRoom(db.Model):
    __tablename__ = 'dm_rooms'

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_one_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    user_two_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    messages = db.relationship('DirectMessage', backref='room', lazy='dynamic', cascade='all, delete-orphan')

    __table_args__ = (
        db.UniqueConstraint('user_one_id', 'user_two_id', name='unique_user_dm_pair'),
    )

class DirrectMessage(db.Model):
    __tablename__ = "dirrect_message"
    
    id = db.Column(db.Biginteger, primary_key=True, autoincrement=True)
    
    