import json
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from .models import Game, GameCredits, MatchHistory
import chess

class ChessConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.game_id = self.scope['url_route']['kwargs']['game_id']
        self.room_group_name = f'game_{self.game_id}'

        # Join room group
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
