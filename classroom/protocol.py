import http.client
import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen


class ApiError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status = status
        self.code = code

    def payload(self):
        return {'error': self.code, 'message': str(self)}


class RemoteUnavailable(Exception):
    pass


def object_value(value, field):
    if not isinstance(value, dict):
        raise ApiError(400, 'invalid_request', f'{field} must be an object')
    return value


def text_value(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ApiError(400, 'invalid_request', f'{field} must be nonempty text')
    return value


def integer_value(value, field, *, minimum=1):
    if type(value) is not int or not minimum <= value <= (1 << 63) - 1:
        raise ApiError(400, 'invalid_request', f'{field} must be an integer >= {minimum}')
    return value


def list_value(value, field):
    if not isinstance(value, list):
        raise ApiError(400, 'invalid_request', f'{field} must be an array')
    return value


def distinct_text(value, field):
    members = tuple(text_value(item, field) for item in list_value(value, field))
    if not members or len(members) != len(set(members)):
        raise ApiError(400, 'invalid_request', f'{field} must be nonempty and contain no duplicates')
    return members


def canonical_json(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(',', ':'))


def post_json(base_url, path, payload, *, timeout=8):
    request = Request(
        base_url.rstrip('/') + path,
        data=canonical_json(payload).encode('utf-8'),
        headers={'Content-Type': 'application/json'},
        method='POST',
    )
    try:
        try:
            response = urlopen(request, timeout=timeout)
        except HTTPError as error:
            response = error
        with response:
            result = json.load(response)
            if not isinstance(result, dict):
                raise ValueError('non-object HTTP response')
            return response.getcode(), result
    except (OSError, http.client.HTTPException, ValueError) as error:
        raise RemoteUnavailable(f'{path}: {error}') from error
