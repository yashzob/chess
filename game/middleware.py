from channels.middleware import BaseMiddleware
from channels.db import database_sync_to_async
from django.contrib.auth.models import User
from rest_framework_simplejwt.tokens import AccessToken
from django.contrib.auth.models import AnonymousUser

class JWTAuthMiddleware(BaseMiddleware):
    async def __call__(self, scope, receive, send):
        # Parse token from query string
        query_string = scope.get('query_string', b'').decode()
        token = None
        for param in query_string.split('&'):
            if param.startswith('token='):
                token = param.split('=')[1]
                break
        if token:
            try:
                access_token = AccessToken(token)
                user_id = access_token['user_id']
                user = await database_sync_to_async(User.objects.get)(id=user_id)
                scope['user'] = user
                print(f"Authenticated user: {user.username} (id: {user.id})")
            except Exception as e:
                scope['user'] = AnonymousUser()
                print(f"Token invalid or user not found: {e}")
        else:
            scope['user'] = AnonymousUser()
            print("No token provided, user is anonymous")
        return await super().__call__(scope, receive, send)
