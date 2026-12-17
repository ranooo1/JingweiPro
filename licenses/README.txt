JingweiPro - what this site is made of, and under which licences
================================================================

The program
  JingweiPro itself                 MIT License, see MIT.txt
  Pyodide (Python in the browser)   Mozilla Public License 2.0; unchanged, source at
                                    https://github.com/pyodide/pyodide
                                    It contains CPython (Python Software Foundation License).
  ReportLab (PDF)                   BSD License; unchanged, its licence is inside py/reportlab.whl
                                    https://www.reportlab.com/opensource/
  pypinyin (readings in context)    MIT License; unchanged, its licence is inside py/pypinyin.whl
                                    https://github.com/mozillazg/python-pinyin

The typeface
  "Zitie Latin", in py/zitie.zip: a subset of Andika by SIL International, renamed
  as its licence asks. SIL Open Font License 1.1, see OFL.txt.

The data (data/c/*/*.json, one file per character)
  "g"  the outline of the character, stroke by stroke where the order is known.
       From AnimCJK (https://github.com/parsimonhi/animCJK), Hanzi Writer Data
       (https://github.com/chanind/hanzi-writer-data) and Make Me a Hanzi
       (https://github.com/skishore/makemeahanzi), all derived from the Arphic
       fonts; whole outlines without stroke order from the font AR PL UKai.
       Arphic Public License, see ARPHIC-PL.txt. Changed here: converted,
       scaled to one coordinate system, compressed.
  "h"  readings, radical and a short meaning per character. From the dictionary
       files of AnimCJK and Make Me a Hanzi (GNU Lesser General Public License 3
       or later, see LGPL-3.0.txt and GPL-3.0.txt) and from HanDeDict. Changed
       here: reduced to reading, radical and a short meaning.
  "w"  words that begin with the character: reading, English, German.
       English from CC-CEDICT (https://www.mdbg.net/chinese/dictionary?page=cc-cedict),
       Creative Commons Attribution-ShareAlike 4.0,
       https://creativecommons.org/licenses/by-sa/4.0/
       German from HanDeDict (https://handedict.zydeo.net),
       Creative Commons Attribution-ShareAlike 3.0,
       https://creativecommons.org/licenses/by-sa/3.0/
       Changed here: reduced to reading and meaning, sorted, regrouped by first
       character. This derived data is offered under the same two licences.
