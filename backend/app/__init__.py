
import os
from flask import Flask
from app.config import config_by_name, validate_production_env
from app.extensions import db, migrate, socketio

def create_app(config_name: str = None) -> Flask:
    app = Flask(__name__)
    
    if not config_name:
        config_name = os.getenv('FLASK_ENV', 'development')

    if config_name == 'production':
        validate_production_env()

    app.config.from_object(config_by_name[config_name])
    db.init_app(app)
    migrate.init_app(app, db)

    socketio.init_app(app, async_mode=os.getenv('SOCKETIO_ASYNC_MODE'))
    
    from .blueprints.auth.models import User
    from .blueprints.chat.model import DirectMessageRoom, DirectMessage

    from .blueprints.auth.routes import auth_bp
    app.register_blueprint(auth_bp, url_prefix='/api/v1/auth')

    from .blueprints.chat.routes import chat_bp
    app.register_blueprint(chat_bp, url_prefix='/api/v1/chat')

    from .ws import events, chat  # noqa: F401  (registers @socketio.on handlers)

    @app.route('/health', methods=['GET'])
    def health_check():
        return {'status': 'healthy', 'environment': config_name}, 200
    
    return app
    
