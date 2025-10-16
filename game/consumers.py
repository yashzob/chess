import json
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from .models import Game, GameCredits, MatchHistory
import chess

waiting_queue = []  # In-memory queue for matchmaking (usernames or user ids)

from channels.layers import get_channel_layer

# Map user_id to channel_name for notification
user_channel_map = {}

class MatchmakingConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        # Allow anonymous users for local testing
        user = self.scope.get("user", None)
        if user is None or getattr(user, 'is_anonymous', True):
            # Assign a unique id for anonymous users (e.g., channel_name)
            user_id = self.channel_name
        else:
            user_id = user.id
        user_channel_map[user_id] = self.channel_name
        self.matchmaking_user_id = user_id
        await self.accept()

    async def disconnect(self, close_code):
        user_id = getattr(self, 'matchmaking_user_id', None)
        if user_id in waiting_queue:
            waiting_queue.remove(user_id)
        if user_id in user_channel_map:
            del user_channel_map[user_id]

    async def receive(self, text_data):
        data = json.loads(text_data)
        action = data.get("action")
        user_id = getattr(self, 'matchmaking_user_id', None)
        if action == "find_match":
            if user_id in waiting_queue:
                await self.send(json.dumps({"status": "already_waiting"}))
                return
            if waiting_queue:
                # Match found
                opponent_id = waiting_queue.pop(0)
                game_id = await self.create_game(user_id, opponent_id)
                # Notify both users
                await self.send(json.dumps({"status": "matched", "game_id": game_id}))
                channel_layer = get_channel_layer()
                opponent_channel = user_channel_map.get(opponent_id)
                if opponent_channel:
                    await channel_layer.send(opponent_channel, {
                        "type": "match.found",
                        "game_id": game_id
                    })
            else:
                waiting_queue.append(user_id)
                await self.send(json.dumps({"status": "waiting"}))

    async def match_found(self, event):
        game_id = event["game_id"]
        await self.send(json.dumps({"status": "matched", "game_id": game_id}))

    @database_sync_to_async
    def create_game(self, user1_id, user2_id):
        # For anonymous users, create dummy users or use the first user in DB
        from django.contrib.auth import get_user_model
        User = get_user_model()
        def get_user(uid):
            try:
                return User.objects.get(id=uid)
            except:
                return User.objects.first()
        user1 = get_user(user1_id)
        user2 = get_user(user2_id)
        game = Game.objects.create(player1=user1, player2=user2, status='active')
        return game.id

class ChessConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.game_id = self.scope['url_route']['kwargs']['game_id']
        self.room_group_name = f'game_{self.game_id}'
        await self.channel_layer.group_add(
            self.room_group_name,
            self.channel_name
        )
        await self.accept()

    async def disconnect(self, close_code):
        # Leave room group
        await self.channel_layer.group_discard(
            self.room_group_name,
            self.channel_name
        )

    # Receive message from WebSocket
    async def receive(self, text_data):
        data = json.loads(text_data)
        action = data['action']

        if action == 'make_move':
            move = data['move']
            user = self.scope['user']
            valid = await self.validate_move(self.game_id, user, move)
            if valid:
                await self.save_move(self.game_id, user, move)
                await self.channel_layer.group_send(
                    self.room_group_name,
                    {
                        'type': 'game_update',
                        'message': f'{user.username} made move: {move}'
                    }
                )
            else:
                await self.send(text_data=json.dumps({
                    'error': 'Invalid move'
                }))

    # Receive message from room group
    async def game_update(self, event):
        message = event['message']

        # Send message to WebSocket
        await self.send(text_data=json.dumps({
            'message': message
        }))

    @database_sync_to_async
    def validate_move(self, game_id, user, move):
        try:
            game = Game.objects.get(id=game_id)
            board = chess.Board(game.board_state)
            chess_move = chess.Move.from_uci(move)
            if chess_move in board.legal_moves:
                return True
            return False
        except:
            return False

    @database_sync_to_async
    def save_move(self, game_id, user, move):
        game = Game.objects.get(id=game_id)
        board = chess.Board(game.board_state)
        board.push_uci(move)
        game.board_state = board.fen()
        game.save()
        # Save to MatchHistory
        MatchHistory.objects.create(player=user, game=game, move=move)
        # Handle credits: assume move uses a credit
        credits, created = GameCredits.objects.get_or_create(game=game, player=user)
        if credits.used_credits < 3:
            credits.used_credits += 1
            credits.save()
        else:
            # Max credits reached, perhaps end game or notify
            pass
