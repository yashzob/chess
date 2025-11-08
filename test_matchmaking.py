import asyncio
import websockets
import json

# Simple test script to simulate matchmaking
async def test_matchmaking():
    # Use real tokens for testing
    token1 = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJ0b2tlbl90eXBlIjoiYWNjZXNzIiwiZXhwIjoxNzYyMTkwODk1LCJpYXQiOjE3NjIxOTA1OTUsImp0aSI6IjU5YWRjYTZkMDY2NzRmYzM4YmM3NzY5MmEwMmQxZGJkIiwidXNlcl9pZCI6IjEifQ.17oW7ACG1EVZ-vECr5UWFTeaHIKV0qiPi7IFBMM4Y3Pg"
    token2 = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJ0b2tlbl90eXBlIjoiYWNjZXNzIiwiZXhwIjoxNzYyMTkwOTAxLCJpYXQiOjE3NjIxOTA2MDEsImp0aSI6ImVhMjdkOGI3NjQ4ODRjZGE4MDAyM2RjODU1ZWVjZjBmIiwidXNlcl9pZCI6IjIifQ.xXW6yqLZSkV06rGmBL5XsT-6P6UDz487r14UDCCcp3c4"

    uri1 = f"ws://127.0.0.1:8000/ws/matchmaking/?token={token1}"
    uri2 = f"ws://127.0.0.1:8000/ws/matchmaking/?token={token2}"

    async def client1():
        try:
            async with websockets.connect(uri1) as websocket:
                print("Client 1 connected")
                await websocket.send(json.dumps({"action": "find_match"}))
                response = await websocket.recv()
                print(f"Client 1 received: {response}")
                # Should get "waiting" first, then "matched"
        except Exception as e:
            print(f"Client 1 error: {e}")

    async def client2():
        await asyncio.sleep(1)  # Wait a bit for client1 to connect
        try:
            async with websockets.connect(uri2) as websocket:
                print("Client 2 connected")
                await websocket.send(json.dumps({"action": "find_match"}))
                response = await websocket.recv()
                print(f"Client 2 received: {response}")
                # Should get "matched"
        except Exception as e:
            print(f"Client 2 error: {e}")

    await asyncio.gather(client1(), client2())

if __name__ == "__main__":
    asyncio.run(test_matchmaking())
