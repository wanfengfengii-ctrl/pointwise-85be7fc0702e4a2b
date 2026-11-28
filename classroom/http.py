import argparse
import json
from contextlib import ExitStack, closing, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import urlsplit

from answers.admission import submit
from answers.receipts import lookup
from classroom.close_round import close_round
from classroom.database import PROJECT_ROOT, initialize_database, open_database
from classroom.open_round import open_round
from classroom.protocol import (ApiError, canonical_json, integer_value, object_value, post_json,
                                text_value)
from display.commands import query_screen, show
from display.screen import publish_screen, read_screen, release_screen
from lesson.drafts import save_lesson, seed_sample_lesson
from review.readback import get_review


def _screen_state(connection, payload):
    round_id = integer_value(payload.get('round_id'), 'round_id')
    return read_screen(connection, round_id).payload()


def _screen_cut(connection, payload):
    round_id = integer_value(payload.get('round_id'), 'round_id')
    integer_value(payload.get('epoch'), 'epoch', minimum=0)
    token = payload.get('token')
    if token is not None:
        token = text_value(token, 'token')
    return read_screen(connection, round_id, cut_token=token).payload()


class ClassroomRequestHandler(BaseHTTPRequestHandler):
    classroom_routes = {
        '/save_lesson': save_lesson, '/open': open_round,
        '/lookup': lookup, '/get_review': get_review,
    }
    connected_routes = {'/show': show, '/screen': query_screen, '/submit': submit, '/close': close_round}
    screen_routes = {'/publish': publish_screen, '/state': _screen_state, '/cut': _screen_cut,
                     '/release': release_screen}

    def log_message(self, format, *args):
        # Application results are returned to callers, including structured errors.
        return

    def _read_payload(self):
        try:
            length = int(self.headers.get('Content-Length', '0'))
        except ValueError as error:
            raise ApiError(400, 'invalid_request', 'invalid Content-Length') from error
        if not 0 < length <= 1_048_576:
            raise ApiError(400, 'invalid_request', 'request length must be between 1 and 1048576 bytes')
        if self.headers.get_content_type() != 'application/json':
            raise ApiError(400, 'invalid_request', 'expected Content-Type application/json')
        try:
            payload = json.loads(self.rfile.read(length))
        except (ValueError, UnicodeError, RecursionError) as error:
            raise ApiError(400, 'invalid_request', 'invalid JSON body') from error
        return object_value(payload, 'request')

    def _dispatch(self, connection, payload):
        if self.server.screen_only:
            handler = self.screen_routes.get(self.path)
        else:
            if self.path in self.connected_routes:
                return self.connected_routes[self.path](connection, self.server.screen_url, payload)
            handler = self.classroom_routes.get(self.path)
        if handler is None:
            raise ApiError(404, 'unknown_route', f'unknown route {self.path}')
        return handler(connection, payload)

    def do_POST(self):
        try:
            payload = self._read_payload()
            with closing(open_database(self.server.database_path)) as connection:
                result = self._dispatch(connection, payload)
            status = 202 if result.get('status') == 'pending' else 200
        except ApiError as error:
            status, result = error.status, error.payload()
        body = canonical_json(result).encode('utf-8')
        try:
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            return


class ClassroomHTTPServer(ThreadingHTTPServer):
    daemon_threads = True

    @property
    def url(self):
        host, port = self.server_address
        return f'http://{host}:{port}'


def serve(database_path, *, port=0, screen_url=None, screen_only=False):
    database_path = Path(database_path)
    if not screen_only:
        address = urlsplit(screen_url or '')
        if address.scheme != 'http' or address.hostname != '127.0.0.1' or address.port is None or (
            address.path not in ('', '/') or address.query or address.fragment or address.username is not None
        ):
            raise ValueError('screen URL must be http://127.0.0.1:<port>')
    initialize_database(database_path, screen=screen_only)
    sample_revision = None
    if not screen_only:
        sample = json.loads((PROJECT_ROOT / 'examples' / 'lesson.json').read_text(encoding='utf-8'))
        with closing(open_database(database_path)) as connection:
            sample_revision = seed_sample_lesson(connection, sample)
    server = ClassroomHTTPServer(('127.0.0.1', port), ClassroomRequestHandler)
    server.database_path = database_path
    server.screen_only = screen_only
    server.screen_url = screen_url
    server.sample_revision = sample_revision
    return server


@contextmanager
def running_server(server):
    worker = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.05}, daemon=True)
    worker.start()
    try:
        yield server
    finally:
        server.shutdown()
        worker.join()
        server.server_close()


def _run_day(classroom):
    script = json.loads((PROJECT_ROOT / 'examples' / 'day.json').read_text(encoding='utf-8'))
    variables = {'sample_revision': classroom.sample_revision}
    replies = []
    for step in script:
        payload = {
            key: variables[value[1:]] if isinstance(value, str) and value.startswith('$') else value
            for key, value in step['body'].items()
        }
        status, result = post_json(classroom.url, step['path'], payload)
        if status != 200:
            raise RuntimeError(f'{step["path"]} returned HTTP {status}: {result}')
        for key in step.get('keep', ()):
            variables[key] = result[key]
        replies.append(result)
    return replies


def _demo():
    with TemporaryDirectory(prefix='rongqiao-demo-') as directory, ExitStack() as stack:
        root = Path(directory)
        screen = stack.enter_context(running_server(serve(root / 'screen.db', screen_only=True)))
        classroom = stack.enter_context(running_server(serve(root / 'classroom.db', screen_url=screen.url)))
        replies = _run_day(classroom)
        review = replies[-1]
        q1, q2 = (item['groups'] for item in review['questions'])
        actual = {
            'sequence': [item['sequence'] for item in review['display_timeline']],
            'q1_independent': [item['score'] for item in q1['independent']],
            'q1_hinted': [item['score'] for item in q1['hinted']],
            'q2_independent': [item['score'] for item in q2['independent']],
            'q2_hinted': [item['score'] for item in q2['hinted']],
            'same_early_receipt': replies[1] == replies[6],
        }
        expected = {
            'sequence': [1, 2], 'q1_independent': [1], 'q1_hinted': [1],
            'q2_independent': [0], 'q2_hinted': [], 'same_early_receipt': True,
        }
        if actual != expected:
            raise RuntimeError(f'unexpected class review: {actual}')
        print(canonical_json(review))


def main(argv=None):
    parser = argparse.ArgumentParser(description='Rongqiao classroom HTTP service')
    commands = parser.add_subparsers(dest='command', required=True)
    screen = commands.add_parser('screen')
    screen.add_argument('--db', required=True, type=Path)
    screen.add_argument('--port', type=int, default=8766)
    classroom = commands.add_parser('classroom')
    classroom.add_argument('--db', required=True, type=Path)
    classroom.add_argument('--port', type=int, default=8765)
    classroom.add_argument('--screen', required=True)
    commands.add_parser('demo')
    args = parser.parse_args(argv)
    if args.command == 'demo':
        _demo()
        return
    with serve(args.db, port=args.port, screen_url=getattr(args, 'screen', None),
               screen_only=args.command == 'screen') as server:
        print(canonical_json({'url': server.url, 'sample_revision': server.sample_revision}), flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


if __name__ == '__main__':
    main()
