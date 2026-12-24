"""The installed program. Without arguments it opens the window; with --role it becomes a restricted helper."""
import sys


def run() -> int:
    if "--role" in sys.argv:
        from resume_extractor.helpers import main
        return main(sys.argv[1:])
    from resume_extractor.security import hardening, netguard
    netguard.install()
    hardening.apply()
    from resume_extractor.ui.main import main
    return main()


if __name__ == "__main__":
    sys.exit(run())
