"""Shows a window for choosing a folder, and prints the choice. Run as a program of its own."""

import sys


def main() -> int:
    try:
        import tkinter
        from tkinter import filedialog

        root = tkinter.Tk()
    except Exception:  # no tkinter, or no screen
        return 1
    root.withdraw()
    root.attributes("-topmost", True)  # otherwise it can open behind the browser
    chosen = filedialog.askdirectory(parent=root, initialdir=sys.argv[1], mustexist=True)
    root.destroy()
    sys.stdout.reconfigure(encoding="utf-8")
    print(chosen or "")
    return 0


if __name__ == "__main__":
    sys.exit(main())
