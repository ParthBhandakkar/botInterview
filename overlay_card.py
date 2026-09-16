"""overlay_card.py — Paint Question / Answer / Key Steps / Code into Tk Text."""

import tkinter as tk

from overlay_layout import CODE_BG


def code_spans(code, language):
    """Pygments token colors, or one green span if pygments is missing."""
    text = code or ""
    try:
        from pygments.lexers import TextLexer, get_lexer_by_name
        from pygments.token import Comment, Keyword, Name, Number, String
    except Exception:
        return [(text, "#86efac")]
    try:
        lexer = get_lexer_by_name(language or "text")
    except Exception:
        lexer = TextLexer()
    spans = []
    for tok, value in lexer.get_tokens(text):
        color = "#86efac"
        if tok in Keyword:
            color = "#c4b5fd"
        elif tok in String:
            color = "#6ee7b7"
        elif tok in Comment:
            color = "#6b7280"
        elif tok in Name.Function:
            color = "#93c5fd"
        elif tok in Number:
            color = "#fdba74"
        if value:
            spans.append((value, color))
    return spans or [(text, "#86efac")]


def configure_card_tags(widget, font_size=12):
    widget.tag_config("h", foreground="#93c5fd", font=("Segoe UI", 9, "bold"))
    widget.tag_config("q", foreground="#e5e7eb", font=("Segoe UI", font_size, "bold"))
    widget.tag_config("star", foreground="#fbbf24", font=("Segoe UI", 9, "bold"))
    widget.tag_config("a", foreground="#fde68a", font=("Segoe UI", font_size + 1))
    widget.tag_config("s", foreground="#d1d5db", font=("Segoe UI", font_size - 1))
    widget.tag_config("c", foreground="#86efac", background=CODE_BG, font=("Consolas", font_size - 1))
    widget.tag_config("empty", foreground="#6b7280", font=("Segoe UI", font_size))
    widget.tag_config("gen", foreground="#fbbf24", font=("Segoe UI", 10, "bold"))


def paint_card(widget, card, generating=False, draft=""):
    """Fill the answer Text. Empty state matches Parakeet's idle card."""
    widget.delete("1.0", tk.END)
    if generating and card is None:
        widget.insert(tk.END, "Generating...\n", "gen")
        if draft:
            widget.insert(tk.END, draft, "s")
        return
    if card is None:
        widget.insert(tk.END, "No messages yet. Click Answer to start!\n", "empty")
        return
    if generating:
        widget.insert(tk.END, "Generating...\n\n", "gen")
    if card.question:
        widget.insert(tk.END, "Question\n", "h")
        widget.insert(tk.END, card.question + "\n\n", "q")
    widget.insert(tk.END, "* Answer\n", "star")
    widget.insert(tk.END, (card.answer or "") + "\n\n", "a")
    if card.key_steps:
        widget.insert(tk.END, "Key Steps\n", "h")
        for step in card.key_steps:
            widget.insert(tk.END, "  - " + step + "\n", "s")
        widget.insert(tk.END, "\n")
    if card.code:
        lang = card.code_lang or "code"
        widget.insert(tk.END, "Code ({})\n".format(lang), "h")
        for chunk, color in code_spans(card.code, card.code_lang):
            tag = "c_" + color.lstrip("#")
            widget.tag_config(tag, foreground=color, background=CODE_BG, font=("Consolas", 10))
            widget.insert(tk.END, chunk, tag)
        widget.insert(tk.END, "\n")
    widget.see("1.0")
