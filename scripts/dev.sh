#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

fp() {
    python3 -c "
import socket, sys
p = int(sys.argv[1])
t = socket.socket()
r = t.connect_ex(('localhost', p))
t.close()
s = socket.socket()
s.bind(('', 0 if r == 0 else p))
n = s.getsockname()[1]
s.close()
print(n)
" "$1"
}

export DB_PORT=$(fp 5432) BACKEND_PORT=$(fp 8000) FRONTEND_PORT=$(fp 3000)
echo "Using ports: db=$DB_PORT  backend=$BACKEND_PORT  frontend=$FRONTEND_PORT"
exec bash "$script_dir/compose.sh" up --watch "$@"
