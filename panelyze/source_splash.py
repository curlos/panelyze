"""
From source ("python gui.py"): the Windows app's splash ("assets/splash.png", see build_windows_app.ps1) until the window shows. gui.py starts it and stops it in "close_splash". tkinter comes with Python (not with Homebrew's: then there's no splash).
"""

import os
import sys

try:
    import tkinter
except ImportError:
    # A Python without tkinter (Homebrew's needs "python-tk"): no splash.
    sys.exit(0)

root = tkinter.Tk()
# No title bar, in front, in the middle of the screen.
root.overrideredirect(True)
root.attributes("-topmost", True)
image = tkinter.PhotoImage(
    file=os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "assets",
        "splash.png",
    )
)
width, height = image.width(), image.height()
x = (root.winfo_screenwidth() - width) // 2
y = (root.winfo_screenheight() - height) // 2
root.geometry(f"{width}x{height}+{x}+{y}")
tkinter.Label(root, image=image, borderwidth=0).pack()
# Never left up: gone after a minute even if Panelyze didn't start.
root.after(60_000, root.destroy)
root.mainloop()
