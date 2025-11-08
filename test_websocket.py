import os
import django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'chess_backend.settings')
django.setup()

import asyncio
from channels.testing import WebsocketCommunicator
from chess_backend.asgi import application
from rest_framework_simplejwt.tokens import AccessToken
from django.contrib.auth.models import User
from channels.db import database_sync_to_async

@database_sync_to_async
def get_user():
    return User.objects.get(id=3)

async def test_websocket():
    u = await get_user()
    t = AccessToken.for_user(u)
    print('Token:', str(t))
    comm = WebsocketCommunicator(application, 'ws/matchmaking/?token=' + str(t))
    result = await comm.connect()
    print('Connect result:', result)
    if result[0]:
        await comm.send_to(text_data='{"action": "find_match"}')
        response = await comm.receive_from()
        print('Response:', response)
        await comm.disconnect()
    else:
        print('Connection failed')

if __name__ == "__main__":
    asyncio.run(test_websocket())
