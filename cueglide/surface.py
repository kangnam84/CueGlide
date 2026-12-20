"""Shared native workspace chrome for guidance and planning."""

import tkinter as tk
from tkinter import ttk

FONT = "Malgun Gothic"
NAV = "#F1F5FC"
BLUE = "#165BD8"
INK = "#102648"
MUTED = "#4B617F"
BG = "#FFFFFF"
WHITE = "#FFFFFF"
BORDER = "#D4DFEE"
PALE = "#E7F0FF"


def brief(value, limit):
    # Never let external labels add lines or change reading direction in approvals.
    import unicodedata

    value = " ".join(value.split())
    value = "".join(c for c in value if unicodedata.category(c) not in ("Cf", "Cc"))
    return value if len(value) <= limit else value[: limit - 1] + "…"


def caption(parent, text, size=14, color=INK, bold=False):
    return tk.Label(
        parent,
        text=text,
        font=(FONT, -size, "bold" if bold else "normal"),
        bg=parent.cget("bg"),
        fg=color,
        anchor="w",
        padx=0,
        pady=0,
    )


def button(parent, text, command, kind="plain"):
    colors = {
        "primary": (BLUE, WHITE, "#0844AB"),
        "plain": (PALE, "#174DAD", "#CFDFFF"),
        "danger": ("#643CC4", WHITE, "#462992"),
        "quiet": (parent.cget("bg"), MUTED, "#DFE9F8"),
    }
    bg, fg, hover = colors[kind]
    b = tk.Button(
        parent,
        text=text,
        font=(FONT, -14, "bold"),
        command=command,
        bg=bg,
        fg=fg,
        activebackground=hover,
        activeforeground=fg,
        disabledforeground="#50627A",
        relief="flat",
        bd=0,
        padx=14,
        pady=8,
        cursor="hand2",
        highlightthickness=0,
    )
    b.bind("<Enter>", lambda _: b.configure(bg=hover))
    b.bind("<Leave>", lambda _: b.configure(bg=bg))
    return b


def mark(parent):
    icon = tk.Canvas(
        parent, width=38, height=38, bg=parent.cget("bg"), highlightthickness=0
    )
    icon.pack(side="left", padx=(0, 10))
    icon.create_polygon(
        3, 3, 13, 9, 25, 9, 35, 3, 35, 22, 30, 30, 19, 36, 8, 30, 3, 22, fill="#65B7FF"
    )
    icon.create_polygon(3, 3, 19, 15, 35, 3, 35, 21, 19, 36, 3, 21, fill="#256BFA")
    for x in (12, 24):
        icon.create_oval(x - 2, 16, x + 3, 23, fill=WHITE, outline="")
    icon.create_line(15, 26, 19, 28, 23, 26, fill=WHITE, width=2)


def shell(win, title, switch, refresh):
    win.configure(bg=BG)
    win.geometry("980x680")
    win.minsize(920, 640)
    style = ttk.Style(win)
    style.configure("TCombobox", padding=(9, 5), arrowsize=16)
    win.option_add("*TCombobox*Listbox.font", "{Malgun Gothic} -15")
    nav = tk.Frame(win, bg=NAV, width=204)
    nav.pack(side="left", fill="y")
    nav.pack_propagate(False)
    brand = tk.Frame(nav, bg=NAV)
    brand.pack(fill="x", padx=20, pady=(25, 30))
    mark(brand)
    caption(brand, "도깨비", 22, INK, True).pack(side="left")
    caption(nav, "작업 공간", 12, MUTED, True).pack(fill="x", padx=24, pady=(0, 8))
    for name, symbol in [("대화", "◎"), ("작업과 대화", "☰")]:
        selected = title == name
        tk.Button(
            nav,
            text=f"{symbol}    {name}",
            command=(lambda: None) if selected else switch,
            anchor="w",
            bg="#DCE9FF" if selected else NAV,
            fg=BLUE if selected else INK,
            activebackground="#244779",
            activeforeground=WHITE,
            bd=0,
            relief="flat",
            font=(FONT, -16, "bold"),
            padx=14,
            pady=11,
            takefocus=not selected,
            cursor="arrow" if selected else "hand2",
        ).pack(fill="x", padx=12, pady=2)
    tk.Frame(nav, bg=BORDER, height=1).pack(fill="x", padx=20, pady=20)
    caption(nav, "Esc    작업 취소", 13, MUTED).pack(
        side="bottom", fill="x", padx=22, pady=23
    )
    rail = tk.Frame(nav, bg=NAV)
    rail.pack(fill="both", expand=True, padx=20)
    content = tk.Frame(win, bg=BG)
    content.pack(fill="both", expand=True)
    top = tk.Frame(content, bg=WHITE)
    top.pack(fill="x")
    caption(top, title, 21, INK, True).pack(side="left", padx=24, pady=17)
    button(top, "창 목록 새로고침", refresh, "quiet").pack(side="right", padx=16)
    tk.Frame(content, bg=BORDER, height=1).pack(fill="x")
    body = tk.Frame(content, bg=BG)
    body.pack(fill="both", expand=True, padx=22, pady=18)
    return body, rail
