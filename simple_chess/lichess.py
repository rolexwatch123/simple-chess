"""Play real games on Lichess through its Board API.

Lichess lets a normal account play through the Board API.  The program needs a
personal API token with the ``board:play`` scope.  Lichess forbids engine help
in these games, so the program stops its engine during online play.
"""

from __future__ import annotations

import json
import os
import ssl
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from . import paths

BASE = "https://lichess.org"

#: Page where the user makes a token with the right scope.
TOKEN_PAGE = (
    "https://lichess.org/account/oauth/token/create"
    "?scopes%5B%5D=board%3Aplay&description=Simple+Chess"
)

USER_AGENT = "SimpleChess (github.com/rolexwatch123/simple-chess)"

_TLS_HELP = (
    "The certificate check for Lichess failed. Install the ca-certificates "
    "package on your system. If a proxy replaces the certificates, set "
    "SSL_CERT_FILE to the certificate file of the proxy."
)

_context: ssl.SSLContext | None = None


def ca_bundle() -> str | None:
    """The CA file of certifi, or None when the program has none."""
    try:
        import certifi
    except ImportError:
        return None
    path = certifi.where()
    return path if os.path.isfile(path) else None


def ssl_context() -> ssl.SSLContext:
    """A strict context that also trusts the CA file inside the program.

    An AppImage brings its own OpenSSL. That library can look for the
    certificates of the machine that built it, and some distributions do not
    have that file. The certifi copy removes this dependency.
    """
    global _context
    if _context is None:
        context = ssl.create_default_context()
        bundle = ca_bundle()
        if bundle is not None:
            try:
                context.load_verify_locations(cafile=bundle)
            except (OSError, ssl.SSLError):
                pass
        _context = context
    return _context


def ca_description() -> str:
    """Say which CA file the program uses."""
    bundle = ca_bundle()
    if bundle is not None:
        return bundle
    paths = ssl.get_default_verify_paths()
    return paths.cafile or paths.capath or "the system files"


def _network_error(exc: BaseException) -> "LichessError":
    """Write a network problem as one short sentence for the user."""
    reason = getattr(exc, "reason", exc)
    text = str(reason)
    upper = text.upper()
    if isinstance(reason, ssl.SSLError) or "CERTIFICATE_VERIFY_FAILED" in upper:
        return LichessError(_TLS_HELP)
    if isinstance(reason, TimeoutError) or "TIMED OUT" in upper:
        return LichessError("Lichess did not answer in time. Check your network.")
    if "NAME OR SERVICE NOT KNOWN" in upper or "NAME RESOLUTION" in upper:
        return LichessError("The name lichess.org was not found. Check your network.")
    return LichessError(f"Cannot reach Lichess: {reason}")


#: Lichess status values that mean the game is over.
FINAL_STATUS = frozenset(
    {
        "mate",
        "resign",
        "stalemate",
        "draw",
        "outoftime",
        "timeout",
        "aborted",
        "cheat",
        "noStart",
        "unknown",
        "variantWin",
        "variantDraw",
    }
)

#: The Lichess computer has eight levels.
AI_LEVELS = tuple(str(level) for level in range(1, 9))

#: Clock choices that the Board API allows for games against people.
CLOCKS = (
    ("10 minutes", 10, 0),
    ("15 minutes + 10 seconds", 15, 10),
    ("30 minutes", 30, 0),
)


class LichessError(Exception):
    """A problem that the user must see as a sentence."""

    def __init__(self, message: str, code: int | None = None) -> None:
        super().__init__(message)
        self.code = code


def _error_text(code: int, body: str) -> str:
    """Turn the answer of Lichess into a short sentence."""
    if code == 401:
        return "Lichess did not accept the token. Make a new token with the board:play scope."
    if code == 403:
        return "This token may not play games. Add the board:play scope to the token."
    if code == 429:
        return "Lichess is busy. Wait one minute and try again."
    try:
        data = json.loads(body or "{}")
    except ValueError:
        data = {}
    message = data.get("error") if isinstance(data, dict) else None
    if isinstance(message, str) and message:
        return message
    return f"Lichess answered with error {code}."


class NdjsonStream:
    """Read one JSON object per line, and stop when the server stops."""

    def __init__(self, response) -> None:  # noqa: ANN001 - http.client.HTTPResponse
        self.response = response
        self.closed = False

    def __iter__(self) -> "NdjsonStream":
        return self

    def __next__(self) -> dict:
        while not self.closed:
            try:
                line = self.response.readline()
            except Exception as exc:  # a closed socket can raise many errors
                if self.closed:
                    raise StopIteration from None
                raise LichessError(
                    "The connection to Lichess stopped. The game will connect again."
                ) from exc
            if not line:
                raise StopIteration
            text = line.decode("utf-8", "replace").strip()
            if not text:
                continue  # Lichess sends empty keep-alive lines
            try:
                event = json.loads(text)
            except ValueError:
                continue
            if isinstance(event, dict):
                return event
        raise StopIteration

    def close(self) -> None:
        """Stop the stream, also from another thread."""
        self.closed = True
        try:
            self.response.close()
        except Exception:
            pass

    def __enter__(self) -> "NdjsonStream":
        return self

    def __exit__(self, *_exc) -> None:
        self.close()


class LichessClient:
    """Small client for the parts of the Board API that the game needs."""

    def __init__(self, token: str, base: str = BASE) -> None:
        self.token = token.strip()
        self.base = base.rstrip("/")

    # -- transport -----------------------------------------------------
    def _request(self, method: str, path: str, form: dict | None = None, timeout: float = 25.0):
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        }
        data = None
        if form is not None:
            data = urlencode(form).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        request = Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with urlopen(request, timeout=timeout, context=ssl_context()) as response:
                body = response.read()
        except HTTPError as exc:
            text = exc.read().decode("utf-8", "replace")
            raise LichessError(_error_text(exc.code, text), exc.code) from exc
        except (URLError, OSError) as exc:
            raise _network_error(exc) from exc
        if not body:
            return {}
        try:
            return json.loads(body)
        except ValueError as exc:
            raise LichessError("Lichess sent an answer that is not JSON.") from exc

    def _stream(self, path: str) -> NdjsonStream:
        request = Request(
            self.base + path,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Accept": "application/x-ndjson",
                "User-Agent": USER_AGENT,
            },
        )
        try:
            response = urlopen(request, timeout=90, context=ssl_context())
        except HTTPError as exc:
            text = exc.read().decode("utf-8", "replace")
            raise LichessError(_error_text(exc.code, text), exc.code) from exc
        except (URLError, OSError) as exc:
            raise _network_error(exc) from exc
        return NdjsonStream(response)

    # -- account and games ---------------------------------------------
    def account(self) -> dict:
        """Return the user, or raise an error for a bad token."""
        data = self._request("GET", "/api/account")
        if not isinstance(data, dict) or not data.get("username"):
            raise LichessError("Lichess did not send the account. Check the token.")
        return data

    def start_ai_game(
        self, level: int, minutes: int, increment: int = 0, color: str = "random"
    ) -> dict:
        """Start a game against the Lichess computer."""
        form = {
            "level": str(level),
            "clock.limit": str(int(minutes) * 60),
            "clock.increment": str(int(increment)),
            "color": color,
            "variant": "standard",
        }
        data = self._request("POST", "/api/challenge/ai", form)
        if not isinstance(data, dict) or not data.get("id"):
            raise LichessError("Lichess did not start the game. Try again.")
        return data

    def start_open_challenge(self, minutes: int, increment: int = 0) -> dict:
        """Make a challenge that any player can join."""
        form = {
            "clock.limit": str(int(minutes) * 60),
            "clock.increment": str(int(increment)),
            "variant": "standard",
            "name": "Simple Chess",
        }
        data = self._request("POST", "/api/challenge/open", form)
        if not isinstance(data, dict) or not data.get("id"):
            raise LichessError("Lichess did not make the challenge. Try again.")
        return data

    def stream_game(self, game_id: str) -> NdjsonStream:
        """Stream the moves and the state of one game."""
        return self._stream(f"/api/board/game/stream/{game_id}")

    def stream_events(self) -> NdjsonStream:
        """Stream the events of the user, for example a new game."""
        return self._stream("/api/stream/event")

    def send_move(self, game_id: str, uci: str, offer_draw: bool = False) -> dict:
        """Play one move in UCI form, for example ``e2e4``."""
        path = f"/api/board/game/{game_id}/move/{uci}"
        if offer_draw:
            path += "?offeringDraw=true"
        return self._request("POST", path)

    def resign(self, game_id: str) -> dict:
        return self._request("POST", f"/api/board/game/{game_id}/resign")

    def abort(self, game_id: str) -> dict:
        return self._request("POST", f"/api/board/game/{game_id}/abort")


def check_connection(timeout: float = 20.0) -> None:
    """Prove that HTTPS to Lichess works. The empty token is on purpose.

    Lichess answers 401 to a request without a token. That answer proves that
    the name, the network and the certificate check all work.
    """
    request = Request(
        BASE + "/api/account",
        headers={"Accept": "application/json", "User-Agent": USER_AGENT},
    )
    try:
        with urlopen(request, timeout=timeout, context=ssl_context()) as response:
            response.read()
    except HTTPError as exc:
        text = exc.read().decode("utf-8", "replace")
        if exc.code == 401:
            return
        raise LichessError(_error_text(exc.code, text), exc.code) from exc
    except (URLError, OSError) as exc:
        raise _network_error(exc) from exc


# -- the saved token ---------------------------------------------------
def token_path():
    return paths.config_dir() / "lichess_token"


def load_token() -> str:
    """Read the token of the user, or return an empty string."""
    try:
        return token_path().read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def save_token(token: str) -> None:
    """Keep the token in a private file, readable only by the user."""
    path = token_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(token.strip() + "\n", encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def clear_token() -> None:
    try:
        token_path().unlink()
    except OSError:
        pass
