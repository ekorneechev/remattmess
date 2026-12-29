import unittest
from email import message_from_bytes
from email.message import EmailMessage
from io import StringIO
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory
from unittest.mock import patch


main = run_path(str(Path(__file__).resolve().parents[1] / "remattmess"))["main"]


class BackupTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "mail.eml"
        self.backup = Path(str(self.path) + ".backup")
        self.mail = EmailMessage()
        self.mail.set_content("Keep the body")

    def attach(self, data, name=None, **kwargs):
        self.mail.add_attachment(data, maintype="application", subtype="octet-stream",
                                 filename=name, **kwargs)

    def run_cli(self, *options):
        self.original = self.mail.as_bytes()
        self.path.write_bytes(self.original)
        with patch("logging.basicConfig"), patch("sys.stderr", new_callable=StringIO):
            return main(["remattmess", *options, str(self.path)])

    def test_backup_is_optional(self):
        self.attach(b"data", "file.bin")
        self.assertEqual(self.run_cli(), 0)
        self.assertFalse(self.backup.exists())
        result = message_from_bytes(self.path.read_bytes())
        self.assertEqual(result.get_payload(1).get_payload(decode=True), b"")

    def test_body_only_is_untouched(self):
        self.assertEqual(self.run_cli("--backup"), 0)
        self.assertEqual(self.path.read_bytes(), self.original)
        self.assertFalse(self.backup.exists())

    def test_backs_up_exactly_the_parts_being_cleared(self):
        self.mail.add_alternative("<p>Keep the HTML</p>", subtype="html")
        self.attach(b"\x00\xff", "../file.bin")
        self.attach(b"second", r"folder\file.bin")
        self.attach(b"unnamed")
        self.attach(b"logo", disposition="inline", cid="<logo>")
        self.assertEqual(self.run_cli("-b"), 0)
        self.assertEqual({p.name: p.read_bytes() for p in self.backup.iterdir()}, {
            "001-file.bin": b"\x00\xff",
            "002-file.bin": b"second",
            "003-attachment": b"unnamed",
            "004-attachment": b"logo",
        })
        result = message_from_bytes(self.path.read_bytes())
        body, *parts = result.get_payload()
        self.assertIn(b"Keep the body", body.get_payload(0).get_payload(decode=True))
        self.assertIn(b"Keep the HTML", body.get_payload(1).get_payload(decode=True))
        self.assertEqual([p.get_payload(decode=True) for p in parts], [b""] * 4)
        self.assertEqual(parts[-1]["Content-ID"], "<logo>")

    def test_attached_message_is_saved_as_one_email(self):
        forwarded = EmailMessage()
        forwarded["Subject"] = "Forwarded"
        forwarded.set_content("Nested message")
        forwarded.add_attachment(b"inside", maintype="application", subtype="octet-stream")
        self.mail.add_attachment(forwarded, filename="forwarded.eml")
        self.assertEqual(self.run_cli("--backup"), 0)
        saved, = self.backup.iterdir()
        nested = message_from_bytes(saved.read_bytes())
        self.assertEqual(nested["Subject"], "Forwarded")
        self.assertEqual(nested.get_payload(1).get_payload(decode=True), b"inside")
        self.assertNotIn(b"Nested message", self.path.read_bytes())

    def test_base64_encoded_email_is_decoded(self):
        original = b"Subject: Forwarded\r\n\r\nNested message\r\n"
        self.mail.add_attachment(original, maintype="message", subtype="rfc822",
                                 filename="nested.eml", cte="base64")
        self.assertEqual(self.run_cli("--backup"), 0)
        self.assertEqual((self.backup / "001-nested.eml").read_bytes(), original)

    def test_existing_backup_is_never_replaced(self):
        self.attach(b"new", "file.bin")
        self.backup.mkdir()
        saved = self.backup / "001-file.bin"
        saved.write_bytes(b"old")
        with self.assertLogs(level="ERROR"):
            self.assertEqual(self.run_cli("-b"), 1)
        self.assertEqual(saved.read_bytes(), b"old")
        self.assertEqual(self.path.read_bytes(), self.original)

    def test_invalid_base64_does_not_clear_the_attachment(self):
        self.attach(b"Hello", "bad.bin")
        self.mail.get_payload(1).set_payload("SGVs!bG8=")
        with self.assertLogs(level="ERROR"):
            self.assertEqual(self.run_cli("--backup"), 1)
        self.assertEqual(self.path.read_bytes(), self.original)
        self.assertFalse(self.backup.exists())

    def test_failure_leaves_original_and_no_partial_backup(self):
        self.attach(b"first", "file.bin")
        self.attach(b"second", "other.bin")
        with patch("os.fsync", side_effect=[None, OSError("disk full")]):
            with self.assertLogs(level="ERROR"):
                self.assertEqual(self.run_cli("--backup"), 1)
        self.assertEqual(self.path.read_bytes(), self.original)
        self.assertFalse(self.backup.exists())

    def test_failed_message_write_keeps_the_completed_backup(self):
        self.attach(b"saved", "file.bin")
        with patch("os.replace", side_effect=OSError("cannot replace")):
            with self.assertLogs(level="ERROR"):
                self.assertEqual(self.run_cli("--backup"), 1)
        self.assertEqual(self.path.read_bytes(), self.original)
        self.assertEqual((self.backup / "001-file.bin").read_bytes(), b"saved")
