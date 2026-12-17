#!/bin/bash
# Fetch what the static online version needs besides the data, into vendor-web/
# (not in git): Pyodide, which is Python for the browser (MPL 2.0), and the two
# pure-Python packages the engine uses (reportlab: BSD, pypinyin: MIT).
# Safe to re-run; finished files are kept. Then: tools/build_site.py
set -u
cd "$(dirname "$0")/.." || exit 1

PYODIDE=314.0.8
REPORTLAB=4.3.1
PYPINYIN=0.54.0

D=vendor-web
mkdir -p "$D"
fail=0

if [ ! -s "$D/pyodide/pyodide.asm.wasm" ]; then
  echo "fetch pyodide $PYODIDE"
  if curl -fsSL --retry 3 --connect-timeout 20 -o "$D/pyodide-core.tar.bz2.part" \
       "https://github.com/pyodide/pyodide/releases/download/$PYODIDE/pyodide-core-$PYODIDE.tar.bz2"; then
    mv "$D/pyodide-core.tar.bz2.part" "$D/pyodide-core.tar.bz2"
    mkdir -p "$D/unpack" && tar -xjf "$D/pyodide-core.tar.bz2" -C "$D/unpack" \
      && rm -rf "$D/pyodide" && mv "$D/unpack/pyodide" "$D/pyodide" && rmdir "$D/unpack"
  else
    echo "FAILED pyodide" >&2; rm -f "$D/pyodide-core.tar.bz2.part"; fail=1
  fi
else
  echo "have  pyodide"
fi

# a wheel from PyPI, checked against the sha256 PyPI states for it
wheel() {  # wheel <project> <version> <file to write>
  local out="$D/$3"
  if [ -s "$out" ]; then echo "have  $3"; return 0; fi
  echo "fetch $1 $2"
  local meta url sum
  meta=$(curl -fsSL --retry 3 --connect-timeout 20 "https://pypi.org/pypi/$1/$2/json") || { echo "FAILED $1 (index)" >&2; return 1; }
  url=$(printf '%s' "$meta" | python3 -I -c 'import json,sys; print(next(u["url"] for u in json.load(sys.stdin)["urls"] if u["filename"].endswith("-none-any.whl")))') || return 1
  sum=$(printf '%s' "$meta" | python3 -I -c 'import json,sys; print(next(u["digests"]["sha256"] for u in json.load(sys.stdin)["urls"] if u["filename"].endswith("-none-any.whl")))') || return 1
  curl -fsSL --retry 3 --connect-timeout 20 -o "$out.part" "$url" || { echo "FAILED $1" >&2; rm -f "$out.part"; return 1; }
  if [ "$(shasum -a 256 "$out.part" | cut -d' ' -f1)" != "$sum" ]; then
    echo "FAILED $1: checksum" >&2; rm -f "$out.part"; return 1
  fi
  mv "$out.part" "$out"
}
wheel reportlab "$REPORTLAB" reportlab.whl || fail=1
wheel pypinyin  "$PYPINYIN"  pypinyin.whl  || fail=1

ls -la "$D" "$D/pyodide" 2>/dev/null
exit $fail
