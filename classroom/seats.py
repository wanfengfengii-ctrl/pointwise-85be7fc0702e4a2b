from dataclasses import dataclass

from classroom.protocol import distinct_text


@dataclass(frozen=True)
class SeatRoster:
    seats: tuple[str, ...]

    def contains(self, seat_id):
        return seat_id in self.seats

    def position(self, seat_id):
        return self.seats.index(seat_id)


def validate_seats(value):
    return SeatRoster(distinct_text(value, 'seats'))
