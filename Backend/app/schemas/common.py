"""Field types shared by request bodies and query parameters."""

from typing import Annotated

from pydantic import AfterValidator

# Postgres OFFSET is a BIGINT; anything larger is a database error, not a page.
MAX_OFFSET = 2**63 - 1


def _storable_text(value: str) -> str:
    """Refuse text Postgres cannot store or compare.

    JSON and URLs can carry a NUL character (\\u0000) or an unpaired UTF-16
    surrogate (\\ud800). Python accepts both, but the database driver raises
    on them, which turned into a 500. Rejecting them here makes it a 422.
    """
    if "\x00" in value:
        raise ValueError("Text must not contain NUL (\\u0000) characters.")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError("Text must be valid Unicode (it has an unpaired surrogate).") from None
    return value


StorableText = Annotated[str, AfterValidator(_storable_text)]
