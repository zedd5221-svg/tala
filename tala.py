"""Where Tala.exe begins. The same file is also her voice and her ears, each in a process of its own.

An app without a terminal has no place for error messages, so they go to data/log.txt.
"""
import sys

from config import DATA

job = sys.argv[1] if len(sys.argv) > 1 else ""
DATA.mkdir(parents=True, exist_ok=True)
if job not in ("--speaker", "--listen"):
    (DATA / "log.txt").write_text("", encoding="utf-8")     # a new start, a new log
sys.stderr = open(DATA / "log.txt", "a", encoding="utf-8", buffering=1)
sys.stdout = sys.stdout or sys.stderr

if job == "--speaker":
    import speaker
    speaker.main()
elif job == "--listen":
    import listen
    listen.run()
elif job == "--check":
    import selfcheck
    selfcheck.run()
else:
    import main
    sys.exit(main.main())
