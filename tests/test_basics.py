"""Run:  .venv/bin/python -m unittest discover -s tests -v   (needs data/zitie.sqlite)"""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from zitie import courses, draw, pinyin, resolve, sheets, svgpath  # noqa: E402
from zitie.app import make_server                          # noqa: E402
from zitie.printing import Printing                         # noqa: E402
from zitie.store import Store                               # noqa: E402

STORE = Store()


class Pinyin(unittest.TestCase):
    def test_marks(self):
        self.assertEqual(pinyin.syllable_to_marks("guo4"), "guò")
        self.assertEqual(pinyin.syllable_to_marks("lu:4"), "lǜ")
        self.assertEqual(pinyin.syllable_to_marks("xiong2"), "xióng")
        self.assertEqual(pinyin.syllable_to_marks("r5"), "r")
        self.assertEqual(pinyin.normalise_user(" peng2  you5 "), "péng you")

    def test_tone(self):
        self.assertEqual(pinyin.tone_of("you"), 5)
        self.assertEqual(pinyin.strip_tones("lǜ"), "lü")


class Paths(unittest.TestCase):
    def test_parse(self):
        segs = svgpath.parse("M 10 20 L 30 40 Q 50 60 70 80 Z")
        self.assertEqual([s[0] for s in segs], ["M", "L", "C", "Z"])
        self.assertEqual(segs[2][-2:], (70.0, 80.0))

    def test_relative(self):
        segs = svgpath.parse("m 10 10 h 5 v 5 z")
        self.assertEqual(segs[1], ("L", 15.0, 10.0))
        self.assertEqual(segs[2], ("L", 15.0, 15.0))


class Readings(unittest.TestCase):
    def items(self, text, unit="word", lang="de"):
        return {i["t"]: i for i in resolve.items_for(text, "trace", unit, lang, {}, STORE)}

    def test_context(self):
        it = self.items("银行 朋友 东西 长大 音乐 快乐 重要 重新")
        self.assertEqual(it["银行"]["p"], ["yín", "háng"])
        self.assertEqual(it["朋友"]["p"], ["péng", "you"])
        self.assertEqual(it["长大"]["p"], ["zhǎng", "dà"])
        self.assertEqual(it["音乐"]["p"], ["yīn", "yuè"])
        self.assertEqual(it["快乐"]["p"], ["kuài", "lè"])
        self.assertEqual(it["重要"]["p"], ["zhòng", "yào"])
        self.assertEqual(it["重新"]["p"], ["chóng", "xīn"])

    def test_meanings_are_clean(self):
        for lang in ("de", "en"):
            for t, i in self.items("路 左 山 狗 牛 中国 德国 的 了 书 花 银行 学生", lang=lang).items():
                self.assertTrue(i["m"], (lang, t))
                for junk in ("(S", "(V", "(Adj", "CL:", "ZEW", "Radikal", "surname", "variant of", "[", "|"):
                    self.assertNotIn(junk, i["m"], (lang, t, i["m"]))

    def test_override(self):
        it = resolve.items_for("朋友", "trace", "word", "de", {"朋友": {"p": "peng2 you3", "m": "Kumpel"}}, STORE)[0]
        self.assertEqual(it["p"], ["péng", "yǒu"])
        self.assertEqual(it["m"], "Kumpel")

    def test_text_lines_keep_punctuation(self):
        lines = resolve.lines_for("床前明月光，\n疑是地上霜。", "", {}, STORE)
        self.assertEqual(len(lines), 2)
        self.assertEqual("".join(i["t"] for i in lines[0]), "床前明月光，")

    def test_unknown_word_borrows(self):
        it = self.items("朋友们")["朋友们"]
        self.assertEqual(it["p"], ["péng", "you", "men"])
        self.assertTrue(it["m"])


class Layout(unittest.TestCase):
    def build(self, mode, text, **opts):
        o = sheets.norm_opts(mode, opts)
        if mode == "text":
            content = resolve.lines_for(text, "", {}, STORE)
        elif mode == "blank":
            content = []
        else:
            content = resolve.items_for(text, mode, opts.get("unit", "char"), o["meaning"], {}, STORE)
        return sheets.build(o, content, STORE)

    def test_every_mode_and_grid(self):
        text = "过 路 左 右 边 朋友 银行 龘"
        for mode in sheets.MODES:
            for grid in sheets.GRIDS:
                for cols in (6, 11, 20):
                    pages = self.build(mode, "床前明月光，疑是地上霜。" if mode == "text" else text,
                                       grid=grid, cols=cols, answers=True, name_line=True, title="第一课 A")
                    self.assertGreaterEqual(len(pages), 1, (mode, grid, cols))
                    pdf = draw.to_pdf(pages, STORE, title="t")
                    self.assertTrue(pdf.startswith(b"%PDF"), (mode, grid, cols))
                    svg = draw.to_svg(pages[0], STORE, prefix="p0")
                    self.assertTrue(svg.startswith("<svg"), (mode, grid, cols))

    def test_empty_input_still_gives_a_page(self):
        for mode in sheets.MODES:
            self.assertEqual(len(self.build(mode, "")), 1, mode)

    def test_stroke_steps_match_stroke_count(self):
        self.assertEqual(STORE.n_strokes("过"), 6)
        self.assertEqual(STORE.n_strokes("永"), 5)
        self.assertEqual(STORE.n_strokes("龘"), 0)        # outline only

    def test_long_input_is_bounded(self):
        pages = self.build("strokes", " ".join("的一是在不了有和人这中大为上个国我以要他时来用们生到作地于出就分对成会可主发年动同工也能下过子说产种面而方后多定行学法所民得经十三之进着等部度家电力里如水化高自二理起小物现实加量都两体制机当使点从业本去把性好应开它合还因由其些然前外天政四日那社义事平形相全表间样与关各重新线内数正心反你明看原又么利比或但质气第向道命此变条只没结解问意建月公无系军很情者最立代想已通并提直题党程展五果料象员革位入常文总次品式活设及管特件长求老头基资边流路级少图山统接知较将组见计别她手角期根论运农指几九区强放决西被干做必战先回则任取据处队南给色光门即保治北造百规热领七海口东导器压志世金增争济阶油思术极交受联什认六共权收证改清己美再采转更单风切打白教速花带安场身车例真务具万每目至达走积示议声报斗完类八离华名确才科张信马节话米整空元况今集温传土许步群广石记需段研界拉林律叫且究观越织装影算低持音众书布复容儿须际商非验连断深难近矿千周委素技备半办青省列习响约支般史感劳便团往酸历市克何除消构府称太准精值号率族维划选标写存候毛亲快效斯院查江型眼王按格养易置派层片始却专状育厂京识适属圆包火住调满县局照参红细引听该铁价严"[:400]))
        self.assertGreater(len(pages), 40)


class Api(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        # a printer that exists only in tests/fakecups: jobs land in a folder
        cls.spool = os.path.join(cls.tmp.name, "spool")
        os.environ["ZITIE_FAKE_SPOOL"] = cls.spool
        os.environ["ZITIE_FAKE_SECONDS"] = "1"
        fake = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fakecups")
        # the course book of the tests is the example that comes with the code
        os.environ["ZITIE_COURSES"] = os.path.join(ROOT, "zitie", "courses.example.json")
        courses.load.cache_clear()
        cls.srv = make_server("127.0.0.1", 0, state_dir=cls.tmp.name, printing=Printing(fake))
        cls.base = "http://127.0.0.1:%d" % cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.tmp.cleanup()
        del os.environ["ZITIE_COURSES"]
        courses.load.cache_clear()

    def call(self, path, body=None, method=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={"Content-Type": "application/json"} if data else {})
        with urllib.request.urlopen(req, timeout=20) as r:
            raw = r.read()
            return r, (json.loads(raw) if r.headers["Content-Type"].startswith("application/json") else raw)

    def test_sheet_roundtrip(self):
        _, a = self.call("/api/sheet", {"mode": "strokes", "text": "你 好"})
        _, b = self.call("/api/sheet", {"mode": "strokes", "text": "你 好"})
        self.assertEqual(a["id"], b["id"])                    # same sheet, same address
        self.assertEqual([i["t"] for i in a["items"]], ["你", "好"])
        r, pdf = self.call(a["pdf"])
        self.assertEqual(r.headers["Content-Type"], "application/pdf")
        self.assertTrue(pdf.startswith(b"%PDF"))
        r, svg = self.call("/api/sheet/%s/svg/0" % a["id"])
        self.assertTrue(svg.startswith(b"<svg"))

    def test_page_limit(self):
        _, a = self.call("/api/sheet", {"mode": "blank", "opts": {"pages": 20}})
        self.assertEqual(a["pages"], 20)

    def test_lists_and_fixes(self):
        _, a = self.call("/api/lists", {"name": "Woche 1", "text": "山 水"})
        self.assertEqual(a["lists"][0]["name"], "Woche 1")
        _, a = self.call("/api/lists/%d" % a["lists"][0]["id"], method="DELETE")
        self.assertEqual(a["lists"], [])
        _, a = self.call("/api/fixes", {"t": "朋友", "p": "peng2 you3", "m": "Kumpel"})
        self.assertEqual(a["fixes"]["朋友"], {"p": "péng yǒu", "m": "Kumpel"})
        _, a = self.call("/api/fixes", {"t": "朋友"})
        self.assertEqual(a["fixes"], {})

    def test_profiles(self):
        _, d = self.call("/api/profiles")
        first = d["profiles"][0]["id"]
        _, d = self.call("/api/profiles", {"name": "  Mia   Li  "})
        mia = d["id"]
        self.assertIn({"id": mia, "name": "Mia Li"}, d["profiles"])
        # each has their own lists and corrections
        self.call(f"/api/lists?p={mia}", {"name": "Lektion 9", "text": "过 左 右"})
        self.call(f"/api/fixes?p={mia}", {"t": "得", "p": "dei3", "m": "müssen"})
        _, mine = self.call(f"/api/lists?p={mia}")
        _, theirs = self.call(f"/api/lists?p={first}")
        self.assertEqual([x["name"] for x in mine["lists"]], ["Lektion 9"])
        self.assertNotIn("Lektion 9", [x["name"] for x in theirs["lists"]])
        _, d = self.call(f"/api/fixes?p={mia}")
        self.assertEqual(d["fixes"].get("得"), {"p": "děi", "m": "müssen"})
        _, d = self.call(f"/api/fixes?p={first}")
        self.assertNotIn("得", d["fixes"])
        # a profile nobody knows is the first one, so an old page keeps working
        _, d = self.call("/api/lists?p=987")
        self.assertEqual(d, theirs)
        # another one's list cannot be deleted from here
        self.call(f"/api/lists/{mine['lists'][0]['id']}?p={first}", method="DELETE")
        _, d = self.call(f"/api/lists?p={mia}")
        self.assertEqual(len(d["lists"]), 1)
        _, d = self.call("/api/profiles", {"id": mia, "name": "Mia"})
        self.assertIn({"id": mia, "name": "Mia"}, d["profiles"])
        _, d = self.call(f"/api/profiles/{mia}", method="DELETE")
        self.assertNotIn(mia, [x["id"] for x in d["profiles"]])
        _, d = self.call(f"/api/lists?p={mia}")                # gone with it; this is the first one's
        self.assertEqual(d, theirs)
        _, d = self.call("/api/profiles")
        while len(d["profiles"]) > 1:
            _, d = self.call(f"/api/profiles/{d['profiles'][-1]['id']}", method="DELETE")
        with self.assertRaises(urllib.error.HTTPError) as cm:       # the last one stays
            self.call(f"/api/profiles/{d['profiles'][0]['id']}", method="DELETE")
        self.assertEqual(cm.exception.code, 409)
        with self.assertRaises(urllib.error.HTTPError) as cm:
            self.call("/api/profiles", {"name": "   "})
        self.assertEqual(cm.exception.code, 400)

    def test_course_book(self):
        _, d = self.call("/api/courses")
        c = d["courses"][0]
        self.assertEqual((c["id"], c["en"]), ("example", "My course book"))
        self.assertEqual([len(v["lessons"]) for v in c["volumes"]], [3, 2])
        first = c["volumes"][0]["lessons"][0]
        self.assertEqual((first["no"], first["title"], first["items"], first["own"]),
                         (1, "数字", "一 二 三 四 五 六 七 八 九 十", False))
        self.assertEqual(c["volumes"][1]["lessons"][1]["title"], "过马路")
        self.assertEqual(c["volumes"][1]["lessons"][1]["items"], "")

        def put(vol, no, items):
            _, d = self.call("/api/courses", {"course": "example", "vol": vol, "no": no, "items": items})
            return d["courses"][0]["volumes"][vol - 1]["lessons"][no - 1]
        # typed in one go on a phone: every character is its own
        self.assertEqual(put(2, 2, "过左右路边过")["items"], "过 左 右 路 边")
        # with something in between, a word stays a word; Latin and doubles go
        le = put(2, 2, "马路、过 左 abc 过，右")
        self.assertEqual((le["items"], le["own"]), ("马路 过 左 右", True))
        # it is there for the next phone
        _, d = self.call("/api/courses")
        self.assertEqual(d["courses"][0]["volumes"][1]["lessons"][1]["items"], "马路 过 左 右")
        # emptied, a lesson is what came with the app again
        self.assertEqual(put(1, 1, "一 二")["items"], "一 二")
        le = put(1, 1, "  ")
        self.assertEqual((le["items"], le["own"]), ("一 二 三 四 五 六 七 八 九 十", False))
        self.assertEqual(put(2, 2, "")["items"], "")
        for body, code in (({"course": "example", "vol": 2, "no": 3, "items": "好"}, 404),
                           ({"course": "nope", "vol": 1, "no": 1, "items": "好"}, 404),
                           ({"course": "example", "vol": "x", "no": 1, "items": "好"}, 400)):
            with self.assertRaises(urllib.error.HTTPError) as cm:
                self.call("/api/courses", body)
            self.assertEqual(cm.exception.code, code)
        _, info = self.call("/api/info")
        self.assertIn("我的课本", info["credits"])

    def test_no_course_file_no_course_books(self):
        os.environ["ZITIE_COURSES"] = os.path.join(self.tmp.name, "nothing-here.json")
        courses.load.cache_clear()
        try:
            self.assertEqual(courses.view({}), [])
            self.assertEqual(courses.credits(), [])
            self.assertFalse(courses.has("example", 1, 1))
        finally:
            os.environ["ZITIE_COURSES"] = os.path.join(ROOT, "zitie", "courses.example.json")
            courses.load.cache_clear()

    def test_pdf_shown_or_saved(self):
        _, sheet = self.call("/api/sheet", {"mode": "strokes", "text": "你 好"})
        r, raw = self.call(sheet["pdf"])                       # a desktop opens it in a tab
        self.assertTrue(raw.startswith(b"%PDF"))
        self.assertTrue(r.headers["Content-Disposition"].startswith("inline;"))
        r, raw = self.call(sheet["pdf"] + "?dl=1")             # a phone saves it and stays in the app
        self.assertTrue(raw.startswith(b"%PDF"))
        self.assertEqual(r.headers["Content-Disposition"], 'attachment; filename="Strichfolge-ni-hao.pdf"')

    def test_print(self):
        _, a = self.call("/api/printers")
        self.assertEqual(a["default"], "Test_Printer")
        self.assertEqual(a["printers"][0]["label"], "Testdrucker 3000")
        self.assertTrue(a["printers"][0]["duplex"])
        _, sheet = self.call("/api/sheet", {"mode": "blank", "opts": {"pages": 2}})
        _, job = self.call("/api/print", {"id": sheet["id"], "copies": 3, "duplex": True})
        self.assertEqual((job["pages"], job["copies"], job["printer"]), (2, 3, "Testdrucker 3000"))
        n = job["job"].rsplit("-", 1)[1]
        args = open(os.path.join(self.spool, n + ".args"), encoding="utf-8").read().split("\n")
        for want in ("Test_Printer", "3", "media=A4", "print-scaling=none",
                     "sides=two-sided-long-edge", "collate=true"):
            self.assertIn(want, args)
        with open(os.path.join(self.spool, n + ".pdf"), "rb") as f:
            self.assertTrue(f.read().startswith(b"%PDF"))
        _, st = self.call("/api/print/" + job["job"])
        self.assertEqual(st["state"], "processing")
        with self.assertRaises(urllib.error.HTTPError) as cm:      # a double tap is one print
            self.call("/api/print", {"id": sheet["id"]})
        self.assertEqual(cm.exception.code, 429)
        time.sleep(3.1)
        _, st = self.call("/api/print/" + job["job"])
        self.assertEqual(st["state"], "completed")
        for body, code in (({"id": sheet["id"], "printer": "Nope"}, 400),
                           ({"id": "0" * 14}, 404)):
            with self.assertRaises(urllib.error.HTTPError) as cm:
                self.call("/api/print", body)
            self.assertEqual(cm.exception.code, code)
        _, big = self.call("/api/sheet", {"mode": "blank", "opts": {"pages": 20}})
        with self.assertRaises(urllib.error.HTTPError) as cm:      # 20 pages x 10 copies
            self.call("/api/print", {"id": big["id"], "copies": 10})
        self.assertEqual(cm.exception.code, 400)
        _, empty = self.call("/api/sheet", {"mode": "strokes", "text": ""})
        with self.assertRaises(urllib.error.HTTPError) as cm:
            self.call("/api/print", {"id": empty["id"]})
        self.assertEqual(cm.exception.code, 400)
        with self.assertRaises(urllib.error.HTTPError) as cm:
            self.call("/api/print/Other_Printer-1")
        self.assertEqual(cm.exception.code, 404)
        self.assertEqual(len([f for f in os.listdir(self.spool) if f.endswith(".pdf")]), 1)

    def test_bad_requests(self):
        for path, body in (("/api/fixes", {"t": "abc"}), ("/api/lists", {"name": ""})):
            with self.assertRaises(urllib.error.HTTPError) as cm:
                self.call(path, body)
            self.assertEqual(cm.exception.code, 400)
        with self.assertRaises(urllib.error.HTTPError) as cm:
            self.call("/../../etc/passwd")
        self.assertEqual(cm.exception.code, 404)


class Migration(unittest.TestCase):
    """What was saved before there were profiles belongs to the first profile afterwards."""

    def test_old_lists_and_fixes_are_kept(self):
        import sqlite3
        from zitie.app import State
        with tempfile.TemporaryDirectory() as d:
            con = sqlite3.connect(os.path.join(d, "state.sqlite"))
            con.execute("CREATE TABLE list(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, "
                        "text TEXT NOT NULL, updated REAL)")
            con.execute("CREATE TABLE fix(t TEXT PRIMARY KEY, p TEXT, m TEXT, updated REAL)")
            con.execute("INSERT INTO list(name, text, updated) VALUES('Tiere', '猫 狗', 5), ('Zahlen', '一 二', 9)")
            con.execute("INSERT INTO fix(t, p, m, updated) VALUES('得', 'děi', 'müssen', 3)")
            con.commit()
            con.close()
            for _ in range(2):                              # the second start must not copy again
                st = State(d)
                pid = st.profile(None)
                self.assertEqual(st.profiles(), [{"id": 1, "name": ""}])
                self.assertEqual([(x["name"], x["text"]) for x in st.lists(pid)],
                                 [("Zahlen", "一 二"), ("Tiere", "猫 狗")])
                self.assertEqual(st.fixes(pid), {"得": {"p": "děi", "m": "müssen"}})
                self.assertEqual(st.con.execute("SELECT count(*) FROM list").fetchone()[0], 2)
                st.con.close()


if __name__ == "__main__":
    unittest.main()
