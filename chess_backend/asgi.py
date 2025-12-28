import os
import django
from django.core.asgi import get_asgi_application
from channels.routing import ProtocolTypeRouter, URLRouter
from game.middleware import JWTAuthMiddleware

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'chess_backend.settings')
# optional explicit setup; get_asgi_application will do this too
django.setup()

django_asgi_app = get_asgi_application()

# import app routing after DJANGO_SETTINGS_MODULE / setup
from game import routing as game_routing

application = ProtocolTypeRouter({
    "http": django_asgi_app,
    "websocket": JWTAuthMiddleware(
        URLRouter(game_routing.websocket_urlpatterns)
    ),
})
