import json

from classroom.protocol import ApiError, text_value


def get_review(connection, payload):
    review_id = text_value(payload.get('review_id'), 'review_id')
    row = connection.execute(
        'SELECT payload_json FROM reviews WHERE review_id = ?', (review_id,),
    ).fetchone()
    if row is None:
        raise ApiError(404, 'unknown_review', f'unknown review {review_id}')
    return json.loads(row['payload_json'])
