from django.urls import path
from . import views

urlpatterns = [
    path('games/', views.GameListCreateView.as_view(), name='game-list'),
    path('games/<int:pk>/', views.GameDetailView.as_view(), name='game-detail'),
]
