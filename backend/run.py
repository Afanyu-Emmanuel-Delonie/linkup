import os
from app import create_app
from app.extensions import socketio

env = os.getenv('FLASK_ENV', 'development')
app = create_app(env)

if __name__ == '__main__':

    socketio.run(
        app,
        host=os.getenv('HOST', '0.0.0.0'),
        port=int(os.getenv('PORT', 5000)),
        use_reloader=True if env == 'development' else False,
        allow_unsafe_werkzeug=True if env == 'development' else False
    )