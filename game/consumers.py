import json
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from channels.auth import get_user
from django.contrib.auth import get_user_model
from rest_framework_simplejwt.tokens import AccessToken
from .models import Game, GameCredits, MatchHistory
import chess

waiting_queue = []  # In-memory queue for matchmaking (usernames or user ids)

from channels.layers import get_channel_layer

# Map user_id to channel_name for notification
user_channel_map = {}

print(f"Initial waiting_queue: {waiting_queue}")
print(f"Initial user_channel_map: {user_channel_map}")

class MatchmakingConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        user = self.scope.get("user", None)
        print(f"MatchmakingConsumer connect called. User: {user}")
        if user is None or getattr(user, 'is_anonymous', True):
            await self.close()
            return
        user_id = user.id
        user_channel_map[user_id] = self.channel_name
        self.matchmaking_user_id = user_id
        print(f"User {user.username} (id: {user_id}) connected to matchmaking. Current queue: {waiting_queue}")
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
        print(waiting_queue)
        if action == "find_match":
            print(f"User {user_id} sent find_match. Current queue: {waiting_queue}")
            if user_id in waiting_queue:
                await self.send(json.dumps({"status": "already_waiting"}))
                return
            if waiting_queue:
                # Match found
                opponent_id = waiting_queue.pop(0)
                print(f"Match found between {user_id} and {opponent_id}")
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
                print(f"Game created with id {game_id}")
            else:
                waiting_queue.append(user_id)
                print(f"User {user_id} added to queue. Queue now: {waiting_queue}")
                await self.send(json.dumps({"status": "waiting"}))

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
