import asyncio
from channels.testing import WebsocketCommunicator
from chess_backend.asgi import application
from rest_framework_simplejwt.tokens import AccessToken
from django.contrib.auth.models import User

async def test_single():
    u = User.objects.get(id=3)
    t = AccessToken.for_user(u)
    print('Token:', str(t))
    comm = WebsocketCommunicator(application, 'ws/matchmaking/?token=' + str(t))
    result = await comm.connect()
    print('Connect result:', result)
    if result[0]:
        await comm.send_to(text_data='{"action": "find_match"}')
        response = await comm.receive_from()
        print('Response:', response)
    else:
        print('Connection failed')

if __name__ == "__main__":
    asyncio.run(test_single())
