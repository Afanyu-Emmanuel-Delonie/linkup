from flask import Blueprint, request, jsonify, g
from app.blueprints.auth.decorators import token_required
from app.blueprints.chat import service as chat_service
from app.extensions import socketio

chat_bp = Blueprint('chat', __name__)


@chat_bp.errorhandler(chat_service.ChatError)
def handle_chat_error(err):
    return jsonify({'error': err.message}), err.status_code


@chat_bp.route('/conversations', methods=['GET'])
@token_required
def list_conversations():
    conversations = chat_service.list_conversations(g.current_user_id)
    return jsonify({'conversations': conversations}), 200


@chat_bp.route('/<peer_id>/messages', methods=['GET'])
@token_required
def get_messages(peer_id):
    room = chat_service.find_conversation(g.current_user_id, peer_id)
    if room is None:
        return jsonify({'room_id': None, 'messages': []}), 200

    before_id = request.args.get('before_id')
    limit = request.args.get('limit', 50)
    room, messages = chat_service.list_messages(g.current_user_id, room.id, before_id, limit)

    return jsonify({
        'room_id': room.id,
        'messages': [m.to_dict() for m in messages],
    }), 200


@chat_bp.route('/<peer_id>/messages', methods=['POST'])
@token_required
def post_message(peer_id):
    data = request.get_json(silent=True) or {}
    message = chat_service.send_message(g.current_user_id, peer_id, data.get('content'))
    payload = message.to_dict()

    # Mirror the socket flow so a message sent over plain REST still reaches
    # any connected sockets in real time (sender's other devices + the peer).
    socketio.emit(
        'message_sent',
        {'client_id': data.get('client_id'), 'message': payload},
        to=f"user_{g.current_user_id}",
    )
    socketio.emit('new_message', {'message': payload}, to=f"user_{peer_id}")

    return jsonify({'message': payload}), 201


@chat_bp.route('/<peer_id>/read', methods=['POST'])
@token_required
def mark_conversation_read(peer_id):
    data = request.get_json(silent=True) or {}
    up_to_id = data.get('up_to_id')
    if up_to_id is None:
        return jsonify({'error': 'up_to_id is required'}), 400

    room = chat_service.find_conversation(g.current_user_id, peer_id)
    if room is None:
        return jsonify({'updated': 0}), 200

    room, updated_count = chat_service.mark_read(g.current_user_id, room.id, up_to_id)

    if updated_count:
        socketio.emit('message_status', {
            'room_id': room.id,
            'up_to_id': up_to_id,
            'status': 'read',
        }, to=f"user_{peer_id}")

    return jsonify({'updated': updated_count}), 200


@chat_bp.route('/sync', methods=['GET'])
@token_required
def sync():
    since_id = request.args.get('since_id', 0)
    limit = request.args.get('limit', 200)
    messages = chat_service.sync_since(g.current_user_id, since_id, limit)

    return jsonify({
        'messages': [m.to_dict() for m in messages],
        'next_since_id': messages[-1].id if messages else int(since_id or 0),
    }), 200
