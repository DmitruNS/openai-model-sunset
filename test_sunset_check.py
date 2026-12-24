import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO

import sunset_check as sc


def hits(text):
    return [(f.match, f.shutdown, f.replacement) for f in sc.scan_text(text, "x")]


class ClassifyTests(unittest.TestCase):
    def test_exact_ids_keep_their_own_date(self):
        self.assertEqual(hits('model="gpt-4o-mini-tts"'), [("gpt-4o-mini-tts", "2027-01-06", "gpt-realtime-2.1-mini")])
        self.assertEqual(hits('model="gpt-4o-mini"'), [("gpt-4o-mini", "2027-01-14", "gpt-6-luna")])
        self.assertEqual(hits('"gpt-4o-mini-transcribe-2025-03-20"')[0][1], "2027-01-20")
        self.assertEqual(hits('"gpt-4o-mini-transcribe"')[0][1], "2027-02-26")

    def test_dated_snapshot_listed_on_page(self):
        self.assertEqual(hits("gpt-4.1-2025-04-14")[0][1], "2027-01-14")

    def test_preview_suffix_maps_to_family(self):
        self.assertEqual(hits("gpt-4o-realtime-preview-2024-12-17"), [("gpt-4o-realtime-preview-2024-12-17", "2027-01-20", "gpt-realtime-2.1")])
        self.assertEqual(hits("gpt-4o-audio-preview")[0][2], "gpt-audio-1.5")

    def test_live_models_are_not_flagged(self):
        for text in ["gpt-6-luna", "gpt-realtime-2.1", "gpt-realtime-2.1-mini", "gpt-audio-1.5",
                     "gpt-transcribe", "gpt-live-transcribe", "gpt-4o-mini-transcribe-2025-12-15x",
                     "my-gpt-4o-wrapper", "gpt-4oo"]:
            self.assertEqual(hits(text), [], text)

    def test_sentence_punctuation(self):
        self.assertEqual(hits("We use gpt-4.1.")[0][0], "gpt-4.1")
        self.assertEqual(hits("(whisper-1)")[0][0], "whisper-1")

    def test_endpoints(self):
        found = hits('fetch("https://api.openai.com/v1/audio/translations")')
        self.assertEqual(found, [("/v1/audio/translations", "2027-02-26", "/v1/realtime/translations")])
        self.assertEqual(hits("client.audio.translations.create(file=f)")[0][0], "audio.translations.create (SDK)")

    def test_whole_table(self):
        self.assertEqual(hits("gpt-image-2")[0][1:], ("2027-02-10", "gpt-image-2.6-sunburst or gpt-image-2.6-flare"))
        self.assertEqual(hits("gpt-5.5-cyber-preview")[0][1], "2027-02-01")
        self.assertEqual(hits("gpt-5.4-nano-2026-03-17")[0][1:], ("2027-04-01", "gpt-6-luna"))
        self.assertEqual(hits("gpt-5.1")[0][2], "gpt-6.2-sol")
        self.assertEqual(hits("gpt-realtime-2")[0][1], "2027-06-01")
        self.assertEqual(hits("gpt-live-1")[0][2], "gpt-live-1.1")
        for live in ["gpt-image-2.6-flare", "gpt-5.1-codex-x", "gpt-live-1.1", "gpt-6.2-sol", "gpt-5.4"]:
            self.assertEqual(hits(live), [], live)

    def test_double_migration_note(self):
        f = next(sc.scan_text("gpt-4o-mini-transcribe-2025-03-20", "x"))
        self.assertIn("2027-02-26", f.note)

    def test_tts_note(self):
        f = next(sc.scan_text("tts-1-hd", "x"))
        self.assertIn("/v1/audio/speech", f.note)
        self.assertEqual((f.line, f.column), (1, 1))


class CliTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        root = self.dir.name
        os.makedirs(os.path.join(root, "src"))
        os.makedirs(os.path.join(root, "node_modules", "pkg"))
        with open(os.path.join(root, "src", "app.ts"), "w") as fh:
            fh.write('const a = "gpt-4o";\nconst b = "whisper-1";\n')
        with open(os.path.join(root, "node_modules", "pkg", "x.js"), "w") as fh:
            fh.write('"tts-1"')
        with open(os.path.join(root, "logo.png"), "wb") as fh:
            fh.write(b"\x89PNG gpt-4o")

    def tearDown(self):
        self.dir.cleanup()

    def run_cli(self, *args):
        buf = StringIO()
        with redirect_stdout(buf):
            code = sc.main([self.dir.name, "--today", "2026-12-24", *args])
        return code, buf.getvalue()

    def test_skips_vendor_and_binary(self):
        code, out = self.run_cli("--json")
        data = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual(sorted(f["match"] for f in data["findings"]), ["gpt-4o", "whisper-1"])
        self.assertEqual({f["path"] for f in data["findings"]}, {os.path.join("src", "app.ts")})

    def test_text_report_has_days_left(self):
        _, out = self.run_cli()
        self.assertIn("Shutdown 2027-01-14 (21 days left)", out)
        self.assertIn("src/app.ts:1:12  gpt-4o  ->  gpt-6-luna", out.replace(os.sep, "/"))

    def test_fail_within(self):
        self.assertEqual(self.run_cli("--fail-within", "30")[0], 1)
        self.assertEqual(self.run_cli("--fail-within", "10")[0], 0)

    def test_missing_path(self):
        self.assertEqual(sc.main(["/nonexistent/path/xyz"]), 2)

    def test_clean_repo(self):
        with tempfile.TemporaryDirectory() as d:
            buf = StringIO()
            with redirect_stdout(buf):
                self.assertEqual(sc.main([d]), 0)
            self.assertIn("No deprecated", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
