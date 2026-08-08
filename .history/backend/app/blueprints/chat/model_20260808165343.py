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

class DirectMessage(db.Model):
    __tablename__ = 'direct_messages'

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    room_id = db.Column(db.String(36), db.ForeignKey('dm_rooms.id', ondelete='CASCADE'), nullable=False)
    sender_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    
    # Encrypted payload binary column
    encrypted_content = db.Column(db.LargeBinary, nullable=True)
    
    # Media Attachment Fields
    media_url = db.Column(db.String(512), nullable=True)
    media_type = db.Column(db.String(32), default='text', nullable=False) # text, image, audio, video, document
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    is_read = db.Column(db.Boolean, default=False)

    @property
    def content(self):
        """Decrypts the database binary payload back into a plaintext string on the fly."""
        if not self.encrypted_content:
            return ""
        # Secret key loaded directly from production environment configs
        fernet = Fernet(current_app.config['SECRET_KEY'].encode())
        return fernet.decrypt(self.encrypted_content).decode()

    @content.setter
    def content(self, value):
        """Encrypts the plaintext string into a secure binary format before database commitment."""
        if value:
            fernet = Fernet(current_app.config['SECRET_KEY'].encode())
            self.encrypted_content = fernet.encrypt(value.encode())
        else:
            self.encrypted_content = None

    def to_dict(self):
        return {
            'id': self.id,
            'room_id': self.room_id,
            'sender_id': self.sender_id,
            'content': self.content,
            'media_url': self.media_url,
            'media_type': self.media_type,
            'created_at': self.created_at.isoformat(),
            'is_read': self.is_read
        }