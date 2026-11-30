import ctypes
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import pwd
import socket
import struct
import sys
import threading
from urllib.parse import urlsplit


PREFIX = '/app/moonlight-fnos'
WEB = Path(__file__).resolve().parent / 'web'
FILES = {'/': ('index.html', 'text/html'), '/style.css': ('style.css', 'text/css'),
         '/panel.js': ('panel.js', 'text/javascript')}
GATEWAY_UIDS = {0, pwd.getpwnam('www-data').pw_uid}
ACTION_LOCK = threading.Lock()
ACTIONS = {'start', 'restart', 'stop', 'check', 'install-official', 'install-vplus', 'uninstall', 'update'}


def ask_bridge(action):
    bridge.send(action.encode('ascii'))
    return json.loads(bridge.recv(4096))


class Panel(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def respond(self, code, body, content_type):
        self.send_response(code)
        self.send_header('Content-Type', f'{content_type}; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'self'")
        self.end_headers()
        self.wfile.write(body)

    def json(self, code, data):
        self.respond(code, json.dumps(data, ensure_ascii=False).encode(), 'application/json')

    def admin(self):
        _, peer_uid, _ = struct.unpack('3i', self.connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
        userid = self.headers.get_all('X-Trim-Userid', [])
        return (peer_uid in GATEWAY_UIDS and len(userid) == 1 and userid[0].isascii()
                and userid[0].isdigit() and self.headers.get_all('X-Trim-Isadmin') == ['true'])

    def route(self):
        path = urlsplit(self.path).path
        if path == PREFIX:
            return '/'
        if path.startswith(PREFIX + '/'):
            return path[len(PREFIX):]
        return path

    def request_action(self, action):
        if not ACTION_LOCK.acquire(timeout=0.3):
            self.json(HTTPStatus.CONFLICT, {'ok': False, 'error': '另一项操作正在执行。'})
            return
        try:
            result = ask_bridge(action)
        except (OSError, ValueError):
            self.json(HTTPStatus.SERVICE_UNAVAILABLE, {'ok': False, 'error': '暂时无法读取 Moonlight 状态。'})
        else:
            self.json(HTTPStatus.OK if result['ok'] else HTTPStatus.SERVICE_UNAVAILABLE, result)
        finally:
            ACTION_LOCK.release()

    def do_GET(self):
        if not self.admin():
            return self.json(HTTPStatus.FORBIDDEN, {'ok': False, 'error': '请使用飞牛管理员账户打开此应用。'})
        path = self.route()
        if path == '/api/status':
            return self.request_action('status')
        if path in FILES:
            filename, media_type = FILES[path]
            return self.respond(HTTPStatus.OK, (WEB / filename).read_bytes(), media_type)
        self.json(HTTPStatus.NOT_FOUND, {'ok': False, 'error': '此页面不存在。'})

    def do_POST(self):
        if not self.admin():
            return self.json(HTTPStatus.FORBIDDEN, {'ok': False, 'error': '请使用飞牛管理员账户打开此应用。'})
        if self.route() != '/api/control':
            return self.json(HTTPStatus.NOT_FOUND, {'ok': False, 'error': '此页面不存在。'})
        if self.headers.get_all('X-Moonlight-Action') != ['1'] or self.headers.get('Sec-Fetch-Site') == 'cross-site':
            return self.json(HTTPStatus.FORBIDDEN, {'ok': False, 'error': '请从应用页面操作。'})
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 64 or self.headers.get_content_type() != 'application/json':
                raise ValueError()
            action = json.loads(self.rfile.read(size))['action']
            if not isinstance(action, str) or action not in ACTIONS:
                raise ValueError()
        except (TypeError, ValueError, KeyError, OSError):
            return self.json(HTTPStatus.BAD_REQUEST, {'ok': False, 'error': '无效的操作。'})
        self.request_action(action)


class UnixPanel(ThreadingHTTPServer):
    address_family = socket.AF_UNIX

    def __init__(self, inherited_fd):
        super().__init__('', Panel, bind_and_activate=False)
        self.socket.close()
        self.socket = socket.socket(fileno=inherited_fd)
        self.server_name = 'moonlight-fnos'
        self.server_port = 0

    def get_request(self):
        client, address = self.socket.accept()
        client.settimeout(6)
        return client, address


if __name__ == '__main__':
    # Other processes using the shared unprivileged UID cannot inspect this process's descriptors.
    PR_SET_DUMPABLE = 4
    if ctypes.CDLL(None, use_errno=True).prctl(PR_SET_DUMPABLE, 0, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), 'Could not isolate the web process')
    bridge = socket.socket(fileno=int(sys.argv[2]))
    bridge.settimeout(45)
    with UnixPanel(int(sys.argv[1])) as server:
        server.serve_forever()
