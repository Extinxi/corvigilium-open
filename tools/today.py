"""Runs the daily checkup once and prints it: python -m tools.today"""
from core import checkup, db


def main():
    today = checkup.run(db.connect())
    print(checkup.as_text(today), "\n")
    for part in ("asks", "waits", "news", "jobs", "not_checked"):
        for line in today[part]:
            print(f"{part:12}", line.get("text") or line.get("question") or line)


if __name__ == "__main__":
    main()
