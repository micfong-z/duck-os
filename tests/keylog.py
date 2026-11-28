"""A window that records every key it receives with a monotonic timestamp.
The end-to-end test types into it to measure when, and as what, a key arrives."""
import sys
import time
import tkinter as tk

out = open(sys.argv[1], "a", buffering=1)
root = tk.Tk()
root.title("oos-keylog")
root.geometry("420x200+120+90")
text = tk.Text(root, font=("DejaVu Sans Mono", 14))
text.pack(fill="both", expand=True)


def on_key(event):
    out.write(f"{time.monotonic():.4f} {event.keysym} {event.char!r}\n")


text.bind("<KeyPress>", on_key)
text.focus_force()
root.mainloop()
