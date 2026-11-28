from display.history import DisplayEvent


def build_display_timeline(events: tuple[DisplayEvent, ...]):
    return [event.payload() for event in sorted(events, key=lambda event: event.sequence)]
