import json
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from channels.auth import get_user
from django.contrib.auth import get_user_model
from rest_framework_simplejwt.tokens import AccessToken
from .models import Game, GameCredits, MatchHistory
import chess

from channels.layers import get_channel_layer
import aioredis
import os

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")

class MatchmakingConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.redis = await aioredis.create_redis_pool(REDIS_URL, decode_responses=True)
        user = self.scope.get("user", None)
        if user is None or getattr(user, 'is_anonymous', True):
            await self.close()
            return
        self.user_id = user.id
        self.matchmaking_queue_key = "matchmaking_queue"
        self.user_channel_map_key = "user_channel_map"
        # Save user channel mapping in Redis hash for notifications
        await self.redis.hset(self.user_channel_map_key, str(self.user_id), self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        # Remove user from redis queue if present
        await self.redis.lrem(self.matchmaking_queue_key, 0, str(self.user_id))
        # Remove channel map entry
        await self.redis.hdel(self.user_channel_map_key, str(self.user_id))
        await self.redis.close()

    async def receive(self, text_data):
        data = json.loads(text_data)
        action = data.get("action")
        if action == "find_match":
            await self.find_match()

    async def find_match(self):
        user_id = str(self.user_id)
        queue_key = self.matchmaking_queue_key
        user_channel_map_key = self.user_channel_map_key
        channel_layer = get_channel_layer()

        # Check if user is already in queue
        current_queue = await self.redis.lrange(queue_key, 0, -1)
        if user_id in current_queue:
            await self.send(json.dumps({"status": "already_waiting"}))
            return

        # Check if there is a waiting opponent in the queue
        opponent_id = await self.redis.lpop(queue_key)
        if opponent_id is None or opponent_id == user_id:
            # No opponent, add self to queue
            await self.redis.rpush(queue_key, user_id)
            await self.send(json.dumps({"status": "waiting"}))
        else:
            # Match found: create game
            game_id = await self.create_game(int(user_id), int(opponent_id))
            await self.send(json.dumps({"status": "matched", "game_id": game_id}))
            # Notify opponent
            opponent_channel = await self.redis.hget(user_channel_map_key, opponent_id)
            if opponent_channel:
                await channel_layer.send(opponent_channel, {
                    "type": "match.found",
                    "game_id": game_id
                })

    async def match_found(self, event):
        game_id = event["game_id"]
        await self.send(json.dumps({"status": "matched", "game_id": game_id}))

    @database_sync_to_async
    def create_game(self, user1_id, user2_id):
        from django.contrib.auth import get_user_model
        User = get_user_model()
        user1 = User.objects.get(id=user1_id)
        user2 = User.objects.get(id=user2_id)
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
