import unittest
from datetime import date, datetime

from core import calendar as cal, registry
from tests.test_registry_index import World


class CalendarTest(World):
    def days(self, first, last=None):
        return [(e["title"], e["starts"]) for e in cal.between(self.db, date.fromisoformat(first), date.fromisoformat(last or first))]

    def test_weekly_keeps_its_clock_time_in_summer(self):
        uid = cal.add(self.db, "Choir", "2027-03-22T10:00", "2027-03-22T11:00", repeats="FREQ=WEEKLY")
        self.assertEqual([s for t, s in self.days("2027-03-21", "2027-04-06") if t == "Choir"],
                         ["2027-03-22T10:00", "2027-03-29T10:00", "2027-04-05T10:00"])
        cal.remove(self.db, uid, only="2027-03-29")
        self.assertNotIn("Choir", str(self.days("2027-03-29")))
        self.assertEqual(cal.undo(self.db), "Choir")
        self.assertIn("Choir", str(self.days("2027-03-29")))

    def test_move_keeps_length_and_undo(self):
        uid = cal.add(self.db, "Dentist", "2027-02-01T10:00", "2027-02-01T10:45")
        cal.change(self.db, uid, starts="2027-02-02T23:30")
        self.assertEqual(cal.get(self.db, uid)["ends"], "2027-02-03T00:15")
        self.assertEqual(len(self.days("2027-02-03")), 1)
        cal.undo(self.db)
        self.assertEqual(cal.get(self.db, uid)["starts"], "2027-02-01T10:00")
        cal.undo(self.db)
        self.assertIsNone(cal.get(self.db, uid))
        self.assertIsNone(cal.undo(self.db))

    def test_wrong_entries_are_refused(self):
        for bad in (("", "2027-01-05"), ("x", "2027-13-01"), ("x", "2027-01-05T10:00", "2027-01-05T09:00")):
            with self.assertRaises(ValueError):
                cal.add(self.db, *bad)

    def test_holidays(self):
        d = {n: str(x) for x, n in cal.holidays(2027)}
        self.assertEqual((d["Easter Sunday"], d["Ascension Day"], d["Whit Monday"]), ("2027-03-28", "2027-05-06", "2027-05-17"))
        self.assertEqual({n: str(x) for x, n in cal.holidays(2026)}["Easter Sunday"], "2026-04-05")

    def test_reminder_once(self):
        cal.add(self.db, "Call", "2027-02-01T10:00", remind_minutes=30)
        self.assertEqual(cal.reminders(self.db, datetime(2027, 2, 1, 9, 29)), [])
        self.assertEqual(len(cal.reminders(self.db, datetime(2027, 2, 1, 9, 31))), 1)
        self.assertEqual(cal.reminders(self.db, datetime(2027, 2, 1, 9, 32)), [])

    def test_school_note_both_ways(self):
        def change(d):
            d["vaults"][1].update(name="School", folder="School")
        registry.edit(change)
        head = "---\r\ntype: test\r\ntitle: Fractions\r\ndate: 2027-01-12\r\nstatus: upcoming\r\n---\r\n# date: 2027-01-12 æ\r\n"
        f = self.note("School", "Subjects/Math/Test.md", "")
        f.write_bytes(head.encode())
        self.note("School", "Subjects/Math/Hand-in.md", "---\ntype: assignment\ndate: 2027-01-01\ndue:\n---\n")
        self.assertEqual(self.days("2027-01-02", "2027-01-20"), [("Fractions", "2027-01-12")])
        cal.move_school("Subjects/Math/Test.md", date(2027, 1, 14))
        self.assertEqual(f.read_bytes().decode(), head.replace("date: 2027-01-12\r\nstatus", "date: 2027-01-14\r\nstatus"))
        self.assertEqual(self.days("2027-01-14"), [("Fractions", "2027-01-14")])
        with self.assertRaises(PermissionError):
            cal.move_school("../../secret.md", date(2027, 1, 1))

    def test_export_and_read_back(self):
        uid = cal.add(self.db, "Lesson æøå", "2027-03-22T10:00", "2027-03-22T11:00", repeats="FREQ=WEEKLY;COUNT=4")
        cal.remove(self.db, uid, only="2027-03-29")
        cal.add(self.db, "Trip", "2027-04-01", "2027-04-03")
        before = self.days("2027-03-20", "2027-04-30")
        file = cal.export(self.db)
        self.assertIn(b"TZID=Europe/Oslo", file)
        self.db.execute("DELETE FROM calendar")
        for _ in range(2):  # reading twice gives no doubles
            self.assertEqual(cal.read_shared(self.db, "x.ics", file), 2)
        self.assertEqual(self.days("2027-03-20", "2027-04-30"), before)
        with self.assertRaises(PermissionError):
            cal.remove(self.db, next(self.db.execute("SELECT uid FROM calendar"))[0])

    def test_timetable_in_utc_with_a_moved_lesson(self):
        cal.read_shared(self.db, "s", b"\r\n".join(b"""BEGIN:VCALENDAR
VERSION:2.0
PRODID:x
BEGIN:VEVENT
UID:a
SUMMARY:Math
DTSTART;TZID=Europe/Oslo:20270104T080000
DTEND;TZID=Europe/Oslo:20270104T090000
RRULE:FREQ=WEEKLY;UNTIL=20270118T070000Z
END:VEVENT
BEGIN:VEVENT
UID:a
RECURRENCE-ID;TZID=Europe/Oslo:20270111T080000
SUMMARY:Math
DTSTART;TZID=Europe/Oslo:20270112T120000
DTEND;TZID=Europe/Oslo:20270112T130000
END:VEVENT
BEGIN:VEVENT
UID:b
SUMMARY:Call
DTSTART:20270105T070000Z
END:VEVENT
END:VCALENDAR""".split(b"\n")))
        self.assertEqual(self.days("2027-01-02", "2027-01-31"), [
            ("Math", "2027-01-04T08:00"), ("Call", "2027-01-05T08:00"), ("Math", "2027-01-12T12:00"), ("Math", "2027-01-18T08:00")])


if __name__ == "__main__":
    unittest.main()
