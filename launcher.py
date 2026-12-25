import os
import sys

# A windowed .exe can start without stdout/stderr
for name, fd in (("stdout", 1), ("stderr", 2)):
    if getattr(sys, name) is None:
        try:
            setattr(sys, name, open(fd, "w", encoding="utf-8", closefd=False))
        except OSError:
            setattr(sys, name, open(os.devnull, "w"))


def selftest():
    import json
    import subprocess
    from studio.engine import simulate, ROOT
    from studio.model import load_model
    simulate(load_model(ROOT / "examples" / "studio" / "rc_step.json"))
    payload = json.dumps({"text": "x**2", "arg": "x"})
    p = subprocess.run([sys.executable, "--legacy", "math", payload],
                       capture_output=True, text=True, timeout=60)
    if "Derivative" not in p.stdout:
        sys.exit(1)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--legacy"]:
        del sys.argv[1]
        from studio.legacy import main
    elif sys.argv[1:] == ["--selftest"]:
        main = selftest
    else:
        from studio.app import main
    main()
