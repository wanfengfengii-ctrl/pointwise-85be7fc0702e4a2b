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
    if status == 200:
        return response
    if status >= 500:
        return None
    raise ApiError(status, response.get('error', 'screen_request_failed'),
                   response.get('message', 'screen rejected the request'))


def deliver_hint(screen_url, round_id, operation_id, card):
    response = _exchange(screen_url, '/publish', {
        'round_id': round_id, 'operation_id': operation_id, 'card': card.payload(),
    })
    if response is None:
        return DeliveryOutcome('pending')
    return DeliveryOutcome('shown', event=DisplayEvent.from_payload(response['event']))


def read_delivery_outcome(screen_url, round_id, *, for_admission=False):
    payload = {'round_id': round_id}
    if for_admission:
        # The admission check uses the existing screen request envelope.
        payload['epoch'] = 0
    path = '/cut' if for_admission else '/state'
    response = _exchange(screen_url, path, payload)
    if response is None:
        return DeliveryOutcome('pending')
    return DeliveryOutcome('observed', events=tuple(DisplayEvent.from_payload(event) for event in response['events']))
