import uuid
from datetime import datetime
from cryptography.fernet import Fernet
from flask import current_app
from sqlalchemy.dialects.postgresql import UUID
from app.extensions import db

MAX_MESSAGE_LENGTH = 4096


class DirectMessageRoom(db.Model):
    __tablename__ = 'dm_rooms'

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_one_id = db.Column(UUID(as_uuid=True), db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    user_two_id = db.Column(UUID(as_uuid=True), db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    messages = db.relationship('DirectMessage', backref='room', lazy='dynamic', cascade='all, delete-orphan')

    __table_args__ = (
        db.UniqueConstraint('user_one_id', 'user_two_id', name='unique_user_dm_pair'),
        # user_one_id/user_two_id must always be stored in a canonical order (see
        # get_or_create) so that two users can't end up with two separate rooms
        # depending on who messaged whom first.
        db.CheckConstraint('user_one_id < user_two_id', name='ck_dm_room_user_order'),
    )

    @classmethod
    def get_or_create(cls, user_a_id, user_b_id):
        """Fetches the single room shared by two users, creating it if needed.
        The pair is always stored in canonical (sorted) order."""
        user_a_id = uuid.UUID(str(user_a_id))
        user_b_id = uuid.UUID(str(user_b_id))
        if user_a_id == user_b_id:
            raise ValueError("A DM room requires two distinct users")

        lo, hi = sorted((user_a_id, user_b_id))
        room = cls.query.filter_by(user_one_id=lo, user_two_id=hi).first()
        if room is None:
            room = cls(user_one_id=lo, user_two_id=hi)
            db.session.add(room)
            db.session.flush()
        return room


class DirectMessage(db.Model):
    __tablename__ = 'direct_messages'

    # BigInteger on Postgres (production); SQLite (local dev, see .env) only
    # auto-populates rowid-aliased primary keys declared as plain INTEGER.
    id = db.Column(
        db.Integer().with_variant(db.BigInteger(), 'postgresql'),
        primary_key=True,
        autoincrement=True,
    )
    room_id = db.Column(db.String(36), db.ForeignKey('dm_rooms.id', ondelete='CASCADE'), nullable=False, index=True)
    sender_id = db.Column(UUID(as_uuid=True), db.ForeignKey('users.id'), nullable=False)

    encrypted_content = db.Column(db.LargeBinary, nullable=True)

    media_url = db.Column(db.String(512), nullable=True)
    media_type = db.Column(db.String(32), default='text', nullable=False)

    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    # Ticks: sent (row exists) -> delivered_at set (recipient's client received
    # it) -> read_at set (recipient viewed it). Single source of truth, no
    # separate boolean to drift out of sync with the timestamps.
    delivered_at = db.Column(db.DateTime, nullable=True)
    read_at = db.Column(db.DateTime, nullable=True)

    __table_args__ = (
        db.Index('ix_direct_messages_room_id_id', 'room_id', 'id'),
    )

    @property
    def status(self):
        if self.read_at is not None:
            return 'read'
        if self.delivered_at is not None:
            return 'delivered'
        return 'sent'

    @property
    def content(self):
        """Decrypts the database binary payload back into a plaintext string on the fly."""
        if not self.encrypted_content:
            return ""
        fernet = Fernet(current_app.config['MESSAGE_ENCRYPTION_KEY'].encode())
        return fernet.decrypt(self.encrypted_content).decode()

    @content.setter
    def content(self, value):
        """Encrypts the plaintext string into a secure binary format before database commitment."""
        if value:
            fernet = Fernet(current_app.config['MESSAGE_ENCRYPTION_KEY'].encode())
            self.encrypted_content = fernet.encrypt(value.encode())
        else:
            self.encrypted_content = None

    def to_dict(self):
        return {
            'id': self.id,
            'room_id': self.room_id,
            'sender_id': str(self.sender_id),
            'content': self.content,
            'media_url': self.media_url,
            'media_type': self.media_type,
            'created_at': self.created_at.isoformat(),
            'delivered_at': self.delivered_at.isoformat() if self.delivered_at else None,
            'read_at': self.read_at.isoformat() if self.read_at else None,
            'status': self.status,
        }
