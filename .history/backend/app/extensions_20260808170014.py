# app/extensions.py
import os
import redis
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_socketio import SocketIO

# Core Relational Database & Migration Extensions
db = SQLAlchemy()
migrate = Migrate()

# Dedicated Custom Redis Data Client (Hot-Path Caching Layer)
# Uses db=1 to prevent cross-contamination with SocketIO's core message queues
redis_client = redis.Redis(
    host=os.getenv('REDIS_HOST', 'linkup_redis'),
    port=int(os.getenv('REDIS_PORT', 6379)),
    db=1,
    decode_responses=True
)

# Stateful WebSocket Networking Engine Configured with Redis Message Broker Multi-Node Broadcast Support
socketio = SocketIO(
    cors_allowed_origins="*",
    message_queue=f"redis://{os.getenv('REDIS_HOST', 'linkup_redis')}:6379/0"
)