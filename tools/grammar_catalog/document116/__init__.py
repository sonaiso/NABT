"""The document owner is accessed externally only via NTP document.compose."""

from .proof import validate


def analyze(payload):
    from .compose import compose

    return compose(validate(payload))
