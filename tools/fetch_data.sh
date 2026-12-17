#!/bin/bash
# Fetch the open data the app is built from into vendor-data/ (not in git).
# Sources and licences: see README.md. Safe to re-run; finished files are kept.
set -u
cd "$(dirname "$0")/.." || exit 1
D=vendor-data
mkdir -p "$D"

get() {  # get <file> <url>
  local out="$D/$1" url="$2"
  if [ -s "$out" ]; then echo "have  $1"; return 0; fi
  echo "fetch $1"
  if curl -fsSL --retry 3 --connect-timeout 20 -o "$out.part" "$url"; then
    mv "$out.part" "$out"
  else
    echo "FAILED $1 <- $url" >&2
    rm -f "$out.part"
    return 1
  fi
}

fail=0
# stroke outlines (Arphic Public License)
get graphicsZhHans.txt   https://raw.githubusercontent.com/parsimonhi/animCJK/master/graphicsZhHans.txt   || fail=1
get graphicsZhHant.txt   https://raw.githubusercontent.com/parsimonhi/animCJK/master/graphicsZhHant.txt   || echo "  (optional)"
get hanzi-writer-all.json https://raw.githubusercontent.com/chanind/hanzi-writer-data/master/data/all.json || fail=1
get ARPHICPL.TXT         https://raw.githubusercontent.com/chanind/hanzi-writer-data/master/ARPHICPL.TXT   || fail=1
# per-character dictionaries (LGPL)
get dictionaryZhHans.txt https://raw.githubusercontent.com/parsimonhi/animCJK/master/dictionaryZhHans.txt || fail=1
get dictionaryZhHant.txt https://raw.githubusercontent.com/parsimonhi/animCJK/master/dictionaryZhHant.txt || echo "  (optional)"
get mmah-dictionary.txt  https://raw.githubusercontent.com/skishore/makemeahanzi/master/dictionary.txt    || fail=1
# word dictionaries (CC BY-SA)
get cedict.txt.gz        https://www.mdbg.net/chinese/export/cedict/cedict_1_0_ts_utf-8_mdbg.txt.gz       || fail=1
get handedict.u8.gz      https://handedict.zydeo.net/api/export/download                                   || fail=1

# fonts: AR PL UKai (Arphic PL) for punctuation and characters without stroke data,
# Andika (SIL OFL) for pinyin and Latin text
get ukai.deb             https://deb.debian.org/debian/pool/main/f/fonts-arphic-ukai/fonts-arphic-ukai_0.2.20080216.2-6_all.deb || fail=1
get andika.zip           https://github.com/silnrsi/font-andika/releases/download/v7.000/Andika-7.000.zip || fail=1
# Only when asked for (ZITIE_SCHOOL=1 tools/fetch_data.sh): character lists per volume of
# the mainland primary-school books. Hobby compilations without a licence, no official
# source exists; for a copy at home, never for a build that is published.
if [ "${ZITIE_SCHOOL:-}" = 1 ]; then
  mkdir -p "$D/school"
  get school/memorytome-textbooks.json https://raw.githubusercontent.com/godmoon/MemoryToMe/main/server/seed/textbooks.json || fail=1
  get school/xiaoxue-data.json         https://raw.githubusercontent.com/lm16688/xiaoxuewordslearning/main/data.json       || fail=1
fi

if [ -s "$D/ukai.deb" ] && [ ! -s "$D/ukai.ttc" ]; then
  t=$(mktemp -d) && ( cd "$t" && ar -x "$OLDPWD/$D/ukai.deb" && tar -xf data.tar.* ) \
    && cp "$t"/usr/share/fonts/truetype/arphic/ukai.ttc "$D/ukai.ttc"; rm -rf "$t"
fi
if [ -s "$D/andika.zip" ] && [ ! -d "$D/andika" ]; then
  mkdir -p "$D/andika" && unzip -q -j -o "$D/andika.zip" '*/Andika-Regular.ttf' '*/Andika-Bold.ttf' '*/OFL.txt' -d "$D/andika"
fi

ls -la "$D" "$D/andika" 2>/dev/null
exit $fail
