"""Dependency-free local MCP transport for the running Docker Android bridge.

Configure this script as a local stdio MCP server. It cannot operate BlueStacks.
The bridge's ephemeral session token stays in this process, never in config.
"""
import json
import os
import re
import sys
from urllib.request import Request, urlopen

BASE = os.environ.get('BLUSTONE_LAB_URL', 'http://127.0.0.1:18081').rstrip('/')


def forward(message):
    with urlopen(BASE+'/', timeout=4) as response:
        page = response.read().decode()
    match = re.search(r"token='([A-Za-z0-9_-]+)'", page)
    if not match:
        raise RuntimeError('Android bridge session not available')
    request = Request(BASE+'/mcp', data=json.dumps(message).encode(),
        headers={'Content-Type': 'application/json', 'X-Lab-Token': match[1]})
    with urlopen(request, timeout=15) as response:
        return json.load(response) if 'id' in message else None


if __name__ == '__main__':
    for line in sys.stdin:
        message = None
        try:
            message = json.loads(line)
            result = forward(message)
        except Exception as error:
            if not isinstance(message, dict) or 'id' not in message:
                print('Android bridge:', str(error), file=sys.stderr, flush=True)
                continue
            result = {'jsonrpc': '2.0', 'id': message['id'], 'error': {
                'code': -32603, 'message': 'Docker Android bridge unavailable: '+str(error)}}
        if result is not None:
            print(json.dumps(result), flush=True)
