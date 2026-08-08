from app.extensions import db
from datetime import datetime
from cryptography.fernet import Fernet
from flask import current_app
import uuid

class DirrectMessageRoom(db.Model):
    __tablename__ = 'dm_rooms'
    
    id = db.Column(db.String(36), primary_key=True, defualt=lambda: str(uuid.uuid4()))
    uer_one_id = db.Column(db.Integer, )
