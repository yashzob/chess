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
def get_user(id):
    return User.objects.get(id=id)

async def test_two_clients():
    u1 = await get_user(3)
    t1 = AccessToken.for_user(u1)
    u2 = await get_user(4)
    t2 = AccessToken.for_user(u2)

    comm1 = WebsocketCommunicator(application, 'ws/matchmaking/?token=' + str(t1))
    comm2 = WebsocketCommunicator(application, 'ws/matchmaking/?token=' + str(t2))

    result1 = await comm1.connect()
    print('Client 1 connect result:', result1)

    result2 = await comm2.connect()
    print('Client 2 connect result:', result2)

    if result1[0] and result2[0]:
        await comm1.send_to(text_data='{"action": "find_match"}')
        response1 = await comm1.receive_from()
        print('Client 1 response:', response1)

        await comm2.send_to(text_data='{"action": "find_match"}')
        response2 = await comm2.receive_from()
        print('Client 2 response:', response2)

        # Check for match notifications
        # Client 1 was waiting, so after match, it should receive notification
        if response1 == '{"status": "waiting"}':
            match_response1 = await comm1.receive_from()
            print('Client 1 match notification:', match_response1)
        # Client 2 got matched directly, no further message expected

        await comm1.disconnect()
        await comm2.disconnect()
    else:
        print('Connection failed')

if __name__ == "__main__":
    asyncio.run(test_two_clients())
