from django.db import models
from django.contrib.auth.models import User
import chess

class Game(models.Model):
    STATUS_CHOICES = [
        ('waiting', 'Waiting for opponent'),
        ('active', 'Active'),
        ('finished', 'Finished'),
    ]
    player1 = models.ForeignKey(User, related_name='games_as_player1', on_delete=models.CASCADE)
    player2 = models.ForeignKey(User, null=True, blank=True, related_name='games_as_player2', on_delete=models.CASCADE)
    board_state = models.TextField(default=chess.Board().fen())  # FEN notation
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='waiting')
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    winner = models.ForeignKey(User, null=True, blank=True, related_name='won_games', on_delete=models.CASCADE)

    def __str__(self):
        return f"Game {self.id}: {self.player1} vs {self.player2 or 'Waiting'}"

class GameCredits(models.Model):
    game = models.ForeignKey(Game, on_delete=models.CASCADE)
    player = models.ForeignKey(User, on_delete=models.CASCADE)
    used_credits = models.IntegerField(default=0)  # Max 3 per game

    class Meta:
        unique_together = ('game', 'player')

    def __str__(self):
        return f"{self.player} in Game {self.game.id}: {self.used_credits} credits"

class MatchHistory(models.Model):
    player = models.ForeignKey(User, on_delete=models.CASCADE)
    game = models.ForeignKey(Game, on_delete=models.CASCADE)
    move = models.CharField(max_length=10)  # e.g., 'e2e4'
    timestamp = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.player}: {self.move} at {self.timestamp}"
