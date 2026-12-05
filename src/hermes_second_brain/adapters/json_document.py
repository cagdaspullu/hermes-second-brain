"""Fixed JSON serialisation of CLI documents (AD-4): readable, ordered, with invisible characters escaped."""

import json
import re

_EXTRA_ESCAPES = re.compile("[\u007f-\u009f\u2028\u2029\u202a-\u202e\u2066-\u2069\ufeff]")


def _escape(match):
    return "\\u%04x" % ord(match.group())


def render_json(document):
    text = json.dumps(document, ensure_ascii=False, indent=2)
    return _EXTRA_ESCAPES.sub(_escape, text) + "\n"
