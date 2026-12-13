import sys


def run() -> int:
    if len(sys.argv) > 1 and sys.argv[1] in {"ports", "scan", "live", "clear", "ecus", "readmem", "-h", "--help"}:
        from .cli import main

        return main(sys.argv[1:])
    from .gui import main

    return main()


if __name__ == "__main__":
    sys.exit(run())
