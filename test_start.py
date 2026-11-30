import unittest
from pathlib import Path

import start


CONTACTS = [{"name": "Alex Smith", "number": "15555550100"}]
ROW = "Row: 0 _id=42, address=+15555550100, body=build fix the header, please"


class StartTests(unittest.TestCase):
    def test_resolve_contact_has_no_default(self):
        self.assertEqual(start.resolve_contact(CONTACTS, "alex smith")["name"], "Alex Smith")
        self.assertEqual(start.resolve_contact(CONTACTS, "5555550100")["number"], "15555550100")
        self.assertIsNone(start.resolve_contact(CONTACTS, "Sam"))
        self.assertIsNone(start.resolve_contact(CONTACTS, ""))
        self.assertIsNone(start.resolve_contact([], "Alex Smith"))

    def test_task_from_body_is_a_whole_word(self):
        self.assertEqual(start.task_from_body("build: fix the header", "build"), "fix the header")
        self.assertEqual(start.task_from_body("Build fix the header", "build"), "fix the header")
        self.assertIsNone(start.task_from_body("building a shed", "build"))
        self.assertIsNone(start.task_from_body("build", "build"))
        self.assertIsNone(start.task_from_body("build " + ("x" * 501), "build"))

    def test_parse_sms_rows_keeps_commas_in_the_body(self):
        rows = start.parse_sms_rows(ROW + "\nnot a row\n")
        self.assertEqual(rows[0]["id"], "42")
        self.assertEqual(rows[0]["address"], "+15555550100")
        self.assertEqual(rows[0]["body"], "build fix the header, please")

    def test_pick_starts_ignores_strangers_and_seen_ids(self):
        rows = start.parse_sms_rows(
            ROW + "\nRow: 1 _id=7, address=+15555550199, body=build do this\n"
            "Row: 2 _id=8, address=+15555550100, body=hello\n"
        )
        found = start.pick_starts(rows, ["42"], CONTACTS, "build")
        self.assertEqual(found, [])
        fresh = start.pick_starts(rows, [], CONTACTS, "build")
        self.assertEqual(len(fresh), 1)
        self.assertEqual(fresh[0]["task"], "fix the header, please")
        self.assertNotIn("hello", str(fresh))

    def test_first_look_does_not_start_old_texts(self):
        rows = start.parse_sms_rows(ROW)
        plan = start.plan_scan(rows, [], CONTACTS, "build", seeded=False, busy=False)
        self.assertEqual(plan["status"], "seed")
        self.assertIsNone(plan["start"])
        self.assertEqual(plan["remember"], ["42"])

    def test_busy_does_not_drop_the_new_text(self):
        rows = start.parse_sms_rows(ROW)
        plan = start.plan_scan(rows, [], CONTACTS, "build", seeded=True, busy=True)
        self.assertEqual(plan["status"], "busy")
        self.assertIsNone(plan["start"])
        self.assertNotIn("42", plan["remember"])

    def test_grok_argv_is_one_command_list(self):
        argv = start.grok_argv("grok", r"C:\Users\Alex\project", "fix the header")
        self.assertEqual(argv, ["grok", "--cwd", r"C:\Users\Alex\project", "--no-alt-screen", "fix the header"])
        self.assertNotIn("--always-approve", argv)
        self.assertNotIn("shell", " ".join(argv))

    def test_setup_stops_and_ready_hides_local_facts(self):
        missing = "\n".join(start.setup_lines({"adb": "", "device": "none"}))
        self.assertIn("NEED_USER adb", missing)
        self.assertIn("STOP", missing)
        locked = "\n".join(start.setup_lines({"adb": "adb", "device": "unauthorized"}))
        self.assertIn("NEED_USER usb_allow", locked)
        no_wifi = "\n".join(start.setup_lines({"adb": "adb", "device": "device", "phone_wifi": ""}))
        self.assertIn("NEED_USER phone_wifi", no_wifi)
        no_contact = "\n".join(
            start.setup_lines({"adb": "adb", "device": "device", "phone_wifi": "192.0.2.20:5555", "contacts": 0})
        )
        self.assertIn("NEED_USER contact", no_contact)
        self.assertNotIn("192.0.2.20", no_contact)
        no_project = "\n".join(
            start.setup_lines(
                {"adb": "adb", "device": "device", "phone_wifi": "set", "contacts": 1, "project_dir": ""}
            )
        )
        self.assertIn("NEED_USER project_dir", no_project)
        no_grok = "\n".join(
            start.setup_lines(
                {
                    "adb": "adb",
                    "device": "device",
                    "phone_wifi": "set",
                    "contacts": 1,
                    "project_dir": r"D:\work\site",
                    "grok": False,
                }
            )
        )
        self.assertIn("NEED_USER grok", no_grok)
        self.assertNotIn(r"D:\work\site", no_grok)
        ready = "\n".join(
            start.setup_lines(
                {
                    "adb": "adb",
                    "device": "device",
                    "phone_wifi": "198.51.100.20:5555",
                    "contacts": 1,
                    "project_dir": r"D:\work\site",
                    "grok": True,
                }
            )
        )
        self.assertIn("READY", ready)
        self.assertIn("STATUS phone_wifi ok", ready)
        self.assertIn("STATUS project_dir ok", ready)
        self.assertNotIn("198.51.100.20", ready)
        self.assertNotIn(r"D:\work\site", ready)

    def test_public_files_leave_personal_markers_out(self):
        banned = [
            "phone-" + "harness",
            "s24-" + "token",
            "Bran" + "don",
            "Penn" + "l",
            "Ray" + "lo",
            "drop" + "let",
        ]
        root = Path(__file__).resolve().parent
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            if "__pycache__" in path.parts or path.parent.name == "state" or path.name == "config.json":
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            for word in banned:
                self.assertNotIn(word, text, f"{word} in {path.name}")


if __name__ == "__main__":
    unittest.main()
