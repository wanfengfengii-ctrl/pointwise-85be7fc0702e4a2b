from dataclasses import dataclass

from classroom.protocol import ApiError, RemoteUnavailable, post_json
from display.history import DisplayEvent


@dataclass(frozen=True)
class DeliveryOutcome:
    status: str
    event: DisplayEvent | None = None
    events: tuple[DisplayEvent, ...] = ()


def _exchange(screen_url, path, payload):
    try:
        status, response = post_json(screen_url, path, payload)
    except RemoteUnavailable:
        return None
    if status in (200, 202):
        return response
    if status >= 500:
        return None
    raise ApiError(status, response.get('error', 'screen_request_failed'),
                   response.get('message', 'screen rejected the request'))


def deliver_hint(screen_url, round_id, operation_id, card):
    response = _exchange(screen_url, '/publish', {
        'round_id': round_id, 'operation_id': operation_id, 'card': card.payload(),
    })
    if response is None or response.get('status') != 'shown' or 'event' not in response:
        return DeliveryOutcome('pending')
    return DeliveryOutcome('shown', event=DisplayEvent.from_payload(response['event']))


def read_delivery_outcome(screen_url, round_id, *, for_admission=False, token=None):
    payload = {'round_id': round_id}
    if for_admission:
        # The admission check uses the existing screen request envelope. The token
        # marks this cut so the same round can hold queued deliveries until the
        # answer is formally accepted.
        payload['epoch'] = 0
        if token is not None:
            payload['token'] = token
    path = '/cut' if for_admission else '/state'
    response = _exchange(screen_url, path, payload)
    if response is None:
        return DeliveryOutcome('pending')
    return DeliveryOutcome('observed', events=tuple(DisplayEvent.from_payload(event) for event in response['events']))


def release_admission(screen_url, round_id, token):
    try:
        _exchange(screen_url, '/release', {'round_id': round_id, 'token': token})
    except ApiError:
        # Releasing the fence is best-effort; a restart clears transient fences
        # and the original card number can still be handled.
        pass
