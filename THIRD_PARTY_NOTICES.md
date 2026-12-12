# Third-party notices

Simple Chess is released under the GNU General Public License version 3. The AppImage
also contains these third-party programs.

## Stockfish 19

- Project: https://github.com/official-stockfish/Stockfish
- Source for the bundled binary: https://github.com/official-stockfish/Stockfish/releases/tag/sf_19
- License: GNU General Public License version 3
- The AppImage includes `usr/share/doc/simple-chess/STOCKFISH-COPYING.txt` (the license)
  and `STOCKFISH-AUTHORS.txt` (the authors). The engine is an unmodified build from the
  official release archive.

## python-chess

- Project: https://github.com/niklasf/python-chess
- License: GNU General Public License version 3
- Used for the chess rules, the PGN reader and writer, and the UCI engine protocol.

## certifi

- Project: https://github.com/certifi/python-certifi
- License: Mozilla Public License 2.0
- The list of trusted CA certificates for HTTPS. It is bundled so that the
  certificate check does not depend on the files of the system.

## Python

- Project: https://www.python.org
- License: Python Software Foundation License 2.0
- The interpreter is bundled by PyInstaller.

## Tcl/Tk

- Project: https://www.tcl.tk
- License: Tcl/Tk license (BSD style)
- Bundled by PyInstaller for the window toolkit.

## PyInstaller

- Project: https://pyinstaller.org
- License: GPL 2.0 with a special exception that allows packaging proprietary programs.
  It is a build tool and is not part of the running program logic.

## appimagetool

- Project: https://github.com/AppImage/appimagetool
- License: MIT
- Build tool only; it is not included in the AppImage.
