# checks that a running server works from the outside (http , uploads , websocket , redis)
# it creates test users , so only run it against a temporary database
# usage: pip install websockets && python scripts/smoke_test.py http://127.0.0.1:8000
import asyncio
import base64
import json
import sys
import urllib.request
import uuid

import websockets

BASE = sys.argv[1].rstrip('/') if len(sys.argv) > 1 else 'http://127.0.0.1:8000'
# 1x1 image
PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==')


def check(name , passed):
    print('PASS' if passed else 'FAIL' , name)
    if not passed:
        sys.exit(1)


def call(method , path , data=None , token=None , content_type='application/json'):
    body = data if isinstance(data , bytes) or data is None else json.dumps(data).encode()
    headers = {'Content-Type': content_type}
    if token:
        headers['Authorization'] = f'Bearer {token}'
    request = urllib.request.Request(BASE + path , data=body , method=method , headers=headers)
    with urllib.request.urlopen(request , timeout=10) as response:
        return json.load(response)


def register():
    name = f'smoke_{uuid.uuid4().hex[:8]}'
    data = {'username': name , 'email': f'{name}@example.com' , 'password': 'StrongPass123!'}
    call('POST' , '/api/auth/register/' , data)
    return name , call('POST' , '/api/auth/login/' , data)['access']


def upload_post(token):
    body = (
        b'--smoke\r\nContent-Disposition: form-data; name="content"\r\n\r\nhello\r\n'
        b'--smoke\r\nContent-Disposition: form-data; name="image"; filename="pic.png"\r\n'
        b'Content-Type: image/png\r\n\r\n' + PNG + b'\r\n--smoke--\r\n'
    )
    return call('POST' , '/api/posts/' , body , token , 'multipart/form-data; boundary=smoke')


async def wait_for(socket , event_type):
    while True:
        event = json.loads(await asyncio.wait_for(socket.recv() , timeout=10))
        if event['type'] == event_type:
            return event


async def chat(room , sender , receiver):
    url = BASE.replace('http' , 'ws' , 1) + f'/ws/chat/{room}/?token='
    async with websockets.connect(url + sender , origin=BASE) as first:
        async with websockets.connect(url + receiver , origin=BASE) as second:
            await first.send(json.dumps({'type': 'message' , 'content': 'hey'}))
            return (await wait_for(second , 'message'))['content']


_ , alice = register()
bob_name , bob = register()
check('register and login' , bool(alice and bob))

post = upload_post(alice)
with urllib.request.urlopen(post['image'] , timeout=10) as image:
    # the server saves its own copy , so it's not the exact same file
    check('upload and load an image' , image.read().startswith(PNG[:8]))

room = call('POST' , '/api/rooms/dm/' , {'username': bob_name} , alice)['id']
check('live chat' , asyncio.run(chat(room , alice , bob)) == 'hey')

history = call('GET' , f'/api/rooms/{room}/messages/' , token=bob)['results']
check('message history' , [message['content'] for message in history] == ['hey'])
