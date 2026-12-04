#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

fail() {
  echo "install_deps.sh: $1" >&2
  exit 1
}

case "$(uname -s)" in
  Linux)
    command -v apt-get >/dev/null 2>&1 || fail "automatic install needs apt-get (Ubuntu/Debian). Install cmake, make, clang, libc++-dev, libc++abi-dev, python3 and python3-venv with your package manager."
    SUDO=""
    if [ "$(id -u)" -ne 0 ]; then SUDO="sudo"; fi
    $SUDO apt-get update
    $SUDO apt-get install -y build-essential cmake clang libc++-dev libc++abi-dev python3 python3-venv
    ;;
  Darwin)
    xcode-select -p >/dev/null 2>&1 || fail "install the Xcode Command Line Tools first: xcode-select --install"
    for tool in cmake python3; do
      if ! command -v "$tool" >/dev/null 2>&1; then
        command -v brew >/dev/null 2>&1 || fail "$tool is missing and Homebrew is not installed (https://brew.sh)"
        if [ "$tool" = python3 ]; then brew install python; else brew install "$tool"; fi
      fi
    done
    ;;
  *)
    fail "unsupported system $(uname -s); use macOS or Linux (on Windows, use WSL with Ubuntu)"
    ;;
esac

python3 -m venv .venv
.venv/bin/python -m pip install -r scripts/requirements.txt

echo
cmake --version | head -1
if [ "$(uname -s)" = Linux ]; then clang++ --version | head -1; else c++ --version | head -1; fi
.venv/bin/python -c "import sys, matplotlib, sqlite3; print('Python', sys.version.split()[0], '| matplotlib', matplotlib.__version__, '| SQLite', sqlite3.sqlite_version)"
echo "install_deps.sh: done. Next: ./scripts/run_all.sh"
