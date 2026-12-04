"""Small bounded RFC6455 codec for the loopback-only lab control connection."""
import base64
import hashlib
import json
import struct


def accept_key(key):
    if len(base64.b64decode(key,validate=True))!=16:raise ValueError('Invalid WebSocket key')
    return base64.b64encode(hashlib.sha1((key+'258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()).decode()


def exact(stream,size):
    data=stream.read(size)
    if len(data)!=size:raise EOFError('Control connection ended')
    return data


def receive(stream):
    first,second=exact(stream,2)
    if not first&128 or first&112 or not second&128:raise ValueError('Unsupported control frame')
    opcode=first&15;size=second&127
    if size==126:size=struct.unpack('>H',exact(stream,2))[0]
    if size==127 or size>4096:raise ValueError('Control frame too large')
    if opcode>=8 and size>125:raise ValueError('Invalid control message')
    mask=exact(stream,4);payload=exact(stream,size)
    return opcode,bytes(value^mask[i%4] for i,value in enumerate(payload))


def send(stream,value,opcode=1):
    payload=json.dumps(value,separators=(',',':')).encode() if opcode==1 else value
    if len(payload)>4096:raise ValueError('Control reply too large')
    header=bytes((128|opcode,len(payload))) if len(payload)<126 else bytes((128|opcode,126))+struct.pack('>H',len(payload))
    stream.write(header+payload);stream.flush()
