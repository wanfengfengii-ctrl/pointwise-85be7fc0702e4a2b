import json
import socket
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock

from classroom.database import PROJECT_ROOT
from classroom.http import running_server, serve
from classroom.protocol import canonical_json, post_json


def draft():
    return json.loads((PROJECT_ROOT / 'examples' / 'lesson.json').read_text(encoding='utf-8'))


class Interruption:
    def __init__(self, phase, *, pause, drop):
        self.phase = phase
        self.pause = pause
        self.drop = drop
        self.reached = Event()
        self.release = Event()
        self.reply = None

    def apply(self, handler):
        self.reached.set()
        if self.pause and not self.release.wait(timeout=6):
            handler.send_error(504, 'fixture hold expired')
            return False
        if self.drop:
            handler.close_connection = True
            handler.connection.shutdown(socket.SHUT_RDWR)
            return False
        return True


class RelayHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        interruption = self.server.take(self.path)
        if interruption is not None and interruption.phase == 'before':
            if not interruption.apply(self):
                return
        status, reply = post_json(self.server.upstream, self.path, payload)
        if interruption is not None and interruption.phase == 'after':
            interruption.reply = (status, reply)
            if not interruption.apply(self):
                return
        body = canonical_json(reply).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class ScreenRelay(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, upstream):
        super().__init__(('127.0.0.1', 0), RelayHandler)
        self.upstream = upstream
        self._armed = {}
        self._lock = Lock()

    @property
    def url(self):
        return f'http://127.0.0.1:{self.server_port}'

    def arm(self, path, *, phase, pause=False, drop=False):
        with self._lock:
            if path in self._armed:
                raise ValueError(f'already armed: {path}')
            interruption = Interruption(phase, pause=pause, drop=drop)
            self._armed[path] = interruption
            return interruption

    def take(self, path):
        with self._lock:
            return self._armed.pop(path, None)


class HttpCase(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory(prefix='rongqiao-test-'))
        self.root = Path(directory)
        self.services = self.enterContext(ExitStack())
        self.workers = self.enterContext(ThreadPoolExecutor(max_workers=4))
        self.start_services()

    def start_services(self):
        self.screen = self.services.enter_context(running_server(serve(self.root / 'screen.db', screen_only=True)))
        self.relay = self.services.enter_context(running_server(ScreenRelay(self.screen.url)))
        self.app = self.services.enter_context(running_server(serve(self.root / 'classroom.db', screen_url=self.relay.url)))

    def reopen(self):
        self.services.close()
        self.start_services()

    def arm(self, path, *, phase, pause=False, drop=False):
        interruption = self.relay.arm(path, phase=phase, pause=pause, drop=drop)
        self.addCleanup(interruption.release.set)
        return interruption

    def call(self, path, status=200, **payload):
        actual_status, result = post_json(self.app.url, path, payload, timeout=12)
        self.assertEqual(status, actual_status, result)
        return result

    def opened(self, *, revision_id=None, seats=('S1', 'S2')):
        revision_id = self.app.sample_revision if revision_id is None else revision_id
        return self.call('/open', revision_id=revision_id, seats=list(seats))

    def show(self, round_id, card_id, operation_id, *, status=200):
        return self.call('/show', status, round_id=round_id, card_id=card_id, operation_id=operation_id)

    def answer(self, round_id, question_id, seat_id, choice, operation_id, *, status=200):
        return self.call('/submit', status, round_id=round_id, question_id=question_id,
                         seat_id=seat_id, choice=choice, operation_id=operation_id)

    def close_and_read(self, round_id):
        closed = self.call('/close', round_id=round_id)
        return self.call('/get_review', review_id=closed['review_id'])

    def assert_pending(self, result):
        self.assertEqual('pending', result['status'])
        self.assertTrue({'receipt', 'receipt_id', 'score', 'category'}.isdisjoint(result))

    def assert_grade(self, result, category, score):
        self.assertEqual('accepted', result['status'])
        receipt = result['receipt']
        self.assertEqual(category, receipt['category'])
        self.assertIs(type(receipt['score']), int)
        self.assertEqual(score, receipt['score'])
        self.assertTrue(receipt['receipt_id'])
        return receipt
