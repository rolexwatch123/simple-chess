"""Command line entry point of Simple Chess."""

from __future__ import annotations

import sys

import chess
import chess.engine

from . import __version__, engines, paths

USAGE = """Simple Chess {version}

Usage:
  simple-chess                 open the chess board
  simple-chess --smoke-test    open the window, then close it again
  simple-chess --check-engines test every engine and print the result
  simple-chess --check-network test the HTTPS connection to Lichess
  simple-chess --uci           speak the UCI protocol (used by the built-in engine)
  simple-chess --version       print the version
"""


def check_engines() -> int:
    """Start every engine, ask for one move and print the result."""
    print(f"{paths.APP_NAME} {__version__}")
    print("Engine folders:")
    print(engines.describe_engine_dirs())
    print()
    specs = engines.discover()
    failures = 0
    for spec in specs:
        try:
            engine = chess.engine.SimpleEngine.popen_uci(list(spec.command), timeout=60)
        except Exception as exc:  # noqa: BLE001 - report every failure
            print(f"FAIL {spec.label}: {exc}")
            failures += 1
            continue
        try:
            name = (engine.id or {}).get("name", "unknown engine")
            result = engine.play(chess.Board(), chess.engine.Limit(time=0.2))
            print(f"OK   {spec.label}: {name}, best move {result.move}")
        except Exception as exc:  # noqa: BLE001 - report every failure
            print(f"FAIL {spec.label}: {exc}")
            failures += 1
        finally:
            try:
                engine.quit()
            except Exception:  # noqa: BLE001 - the process may be gone
                pass
    if len(specs) < 2:
        print("WARNING: no engine file was found next to the program.")
    print(f"\n{len(specs) - failures} of {len(specs)} engines work.")
    return 1 if failures else 0


def check_network() -> int:
    """Check that the program can reach Lichess over HTTPS."""
    from . import lichess

    print(f"{paths.APP_NAME} {__version__}")
    print(f"CA file: {lichess.ca_description()}")
    try:
        lichess.check_connection()
    except lichess.LichessError as exc:
        print(f"FAIL {exc}")
        return 1
    print("OK Lichess is reachable.")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--help" in args or "-h" in args:
        print(USAGE.format(version=__version__))
        return 0
    if "--version" in args:
        print(f"{paths.APP_NAME} {__version__}")
        return 0
    if "--check-engines" in args:
        return check_engines()
    if "--check-network" in args:
        return check_network()
    if "--uci" in args:
        from . import mini_engine

        return mini_engine.main()

    from . import gui

    gui.run(smoke_test="--smoke-test" in args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
