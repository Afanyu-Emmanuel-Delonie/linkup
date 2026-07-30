
import os
from flask import Flask
from app.config import config_by_name
from app.extensions import db, migrate, socketio

def create_app(config_name: str = None) -> Flask:
    app = Flask(__name__)
    
    if not config_name:
        config_name = os.getenv('FLASK-ENV', 'development')
        
    app.config.from_object(config_by_name[config_name])
    db.init_app(app)
    migrate.init_app(app, db)
    
    socketio.init_app(app, async_mode='getenv')
    
    from app.blueprints.auth.models import User
    
    from app.blueprints.auth.routes import auth_bp
    app.register_blueprint(auth_bp, url_prefix='/api/v1/auth')

    @app.route('/health', methods=['GET'])
    def health_check():
        return {'status': 'healthy', 'environment': config_name}, 200
    
    return app
    
