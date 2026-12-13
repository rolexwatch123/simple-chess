# Simple Chess

A small chess board for Linux, packaged as one AppImage file or one Docker image. The
engines are inside, so it works on a new machine without extra steps.

## What it does

- Play against the computer, or two players on the same screen.
- Two engines are included:
  - **Stockfish 19** - a strong engine (GPL-3.0).
  - **Buffy Mini** - a small engine written for this app. It always works, even if no
    other engine file is found.
- Six strength levels, from Beginner to Maximum.
- Click a piece and then its target square. Drag and drop also works.
- Legal moves are marked. The last move is highlighted. A check shows in red.
- Promotion window, undo, flip board, and a move list with standard notation (SAN).
- Pieces glide to their new square, and the evaluation bar moves smoothly.
- The engine bar shows the depth, the number of nodes, the score and the best line.
- Cheat, off by default: a blue arrow shows the best move and the window names it.
- Best move explainer, under the cheat: it says in words why the move is good. It is
  optional and only works while the cheat is on, so you can keep the cheat on and the
  explainer off.
- Play real games on Lichess from the window: against the Lichess computer, or against
  any player. Add your own Lichess token once. Abort before the first move, resign after
  it.
- A clock on the Online tab shows the time that both players have left.
- Best move (research only) on the Online tab: it studies the position before, during and
  after a game. A warning says that Lichess forbids engine help in a running game.
- Chess.com has no public API for play. Its API only reads public data, so the window
  links to Chess.com and does not play a game there.
- Game review: the engine checks every move and gives White and Black an accuracy score.
  Weak moves are marked in the move list. Click a move to see that position again.
- Arrow keys step through the game, Esc returns to the live position.
- Save the game as PGN, or copy the FEN of the position.

Shortcuts: Ctrl+N new game, Ctrl+Z undo, Ctrl+F flip board, Ctrl+R review.

## Play online on Lichess

The window can play real games on [Lichess](https://lichess.org). The game runs on
lichess.org, so the opponent can be the Lichess computer or any player.

1. Open the **Online** tab.
2. Press **Get a token**. Lichess opens a page that makes a token with the `board:play`
   scope.
3. Paste the token into the window and press **Connect**.
4. Choose the opponent, the level and the clock, then press **Start game**.

The program brings its own list of trusted certificates (the certifi package). The
`ca-certificates` package of the system is not needed. If a proxy replaces the
certificates, point `SSL_CERT_FILE` to the certificate file of the proxy.

The program keeps the token in `~/.config/simple-chess/lichess_token`. Only your user
account can read that file. With **Any player**, the program opens the challenge page in
your browser, and the game starts when a player joins.

If the connection to the game stops, the program connects to it again and reads the whole
game from Lichess. The board then shows the true position. If the message does not go
away, press **Resign** and start a new game.

Lichess forbids engine help in online games. The engine and the cheat are off while an
online game runs. Press **Abort** before the first move, or **Resign** after it, then
**New game** to play on this computer again.

The Online tab also has **Best move (research only)**. It shows the engine move for the
position on the board. You can turn it on during a game, but Lichess forbids engine help
in a running game. The window shows a warning. If you ignore the warning, Lichess can
close your account.

If the window says that it cannot reach Lichess, test the connection:

```bash
./SimpleChess-*.AppImage --check-network
```

It prints the CA file and `OK Lichess is reachable.` when HTTPS works. A
`certificate check` message means that the certificates are not trusted. Install the
`ca-certificates` package, or set `SSL_CERT_FILE` as above.

Chess.com does not offer a public API to play games. Its API only reads public data, so
the window cannot send moves to Chess.com. The **Online** tab has a button that opens
Chess.com in your browser.

## Download and run

1. Download `SimpleChess-<version>-x86_64.AppImage` from the
   [releases page](../../releases/latest).
2. Make it executable and start it:

```bash
chmod +x SimpleChess-*.AppImage
./SimpleChess-*.AppImage
```

Some distributions, such as Ubuntu 24.04, do not install FUSE 2 by default. If the file
does not start, run it with:

```bash
./SimpleChess-*.AppImage --appimage-extract-and-run
```

## Run in Docker

Use Docker when the AppImage does not start on your system. The container holds Python,
Tk, Stockfish and the program, so it works on every Linux system that runs Docker.

```bash
docker build -t simple-chess .
bash packaging/docker-run.sh
```

`packaging/docker-run.sh` builds the image when it is missing, starts the program and
shows the window on your desktop. It gives the container the screen of your session and
the folder you start it from, so **Save PGN** works. Wayland desktops also work, because
they run X11 programs through XWayland.

Test the engines without a window:

```bash
docker run --rm simple-chess --check-engines
```

The image uses Debian, so Stockfish comes from the Debian package. The AppImage uses
Stockfish 19 instead.

## Engines

The AppImage contains Stockfish 19 in `usr/share/simple-chess/engines`. The program
searches these folders, in this order:

1. `$SIMPLE_CHESS_ENGINES` (set by the AppImage)
2. `engines/` next to the program
3. `usr/share/simple-chess/engines` inside the AppImage
4. `~/.local/share/simple-chess/engines`

To add an engine, copy the program file into the last folder, then press **Scan** in the
window. Use only one file per engine, and make it executable:

```bash
mkdir -p ~/.local/share/simple-chess/engines

cp ~/Downloads/stockfish ~/.local/share/simple-chess/engines/
chmod +x ~/.local/share/simple-chess/engines/stockfish
```

Check which engines work, without opening a window:

```bash
./SimpleChess-*.AppImage --check-engines
```

## Build from source

Requirements: Linux, Python 3.10 or newer, and the Tk bindings.

```bash
sudo apt install python3 python3-venv python3-tk libpython3.10
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python3 run.py                       # start from the source folder
bash packaging/build_appimage.sh     # build dist/SimpleChess-<version>-x86_64.AppImage
```

The build needs `curl`, `tar` and `sha256sum`. It downloads Stockfish and `appimagetool`
from GitHub, checks their SHA-256 sums, then builds the file. The results are in `dist/`.
The build also draws the icon (`packaging/make_icon.py`, needs pillow and the DejaVu
font), because the icon is not stored in the repository.

Other command line options:

```bash
python3 run.py --check-engines   # test every engine
python3 run.py --check-network   # test the HTTPS connection to Lichess
python3 run.py --uci             # speak UCI, used by the built-in engine
python3 run.py --version
```

## GitHub Actions

`.github/workflows/build-appimage.yml` builds the AppImage on every push and keeps it as
an artifact. To publish a release, push a tag:

```bash
git tag v1.4.2
git push origin v1.4.2
```

The workflow then builds the file and attaches it to the GitHub release. The test step
runs the AppImage with `--check-engines`, checks the Lichess client against a small fake
server (`packaging/online_check.py`), opens the window under Xvfb, plays a short game,
turns on the cheat and the explainer, reviews the game, and plays two online games
against the fake server: one is aborted, the other plays four moves and is resigned
(`packaging/ui_check.py`).
It also keeps a picture of the window in the artifact.

The build runs on `ubuntu-22.04`, so the AppImage uses an older glibc and runs on more
distributions.

`.github/workflows/docker-image.yml` builds the container image, runs
`--check-engines` in it, and opens the window on a virtual screen.

## Project layout

```
simple_chess/
  board.py           board drawing, piece animation, evaluation bar
  gui.py             window, game flow and game review
  theme.py           colours and the ttk style
  engine_service.py  runs one engine in a worker thread
  engines.py         finds the engine files
  explain.py         says why a move is good
  lichess.py         plays games on Lichess through its Board API
  mini_engine.py     the built-in UCI engine
  main.py            command line entry point
  paths.py           file locations
packaging/
  AppRun             AppImage entry point
  build_appimage.sh  build script
  docker-run.sh      starts the game in the container
  make_icon.py       redraws the icon (needs pillow)
  fake_lichess.py    small Lichess server for the tests
  online_check.py    tests the Lichess client against the fake server
  ui_check.py        plays a short game, plays online and reviews it (needs a screen)
  simple-chess.*     desktop entry and icon
.github/workflows/build-appimage.yml
.github/workflows/docker-image.yml
Dockerfile           the container image
run.py               start from a source checkout
```

## License

GPL-3.0. See [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
