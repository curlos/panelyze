import threading
import time

import flet as ft

import panelyze.gui_classes.Nord as Nord


# A question left unanswered this long (the window closed, nobody there) counts as "no", so the job never waits forever.
ASK_SECONDS = 600


def ask_and_wait(
    page, title, text, yes_text, is_cancelled=lambda: False, wait_seconds=ASK_SECONDS
):
    """
    Ask a yes-or-no question in a dialog from a running job, and wait for the answer: True for "yes_text", False for Cancel (or when the job is cancelled meanwhile, or nobody answers in "wait_seconds"). Only for a job's own thread: the dialog's buttons answer from Flet's.
    """
    answered = threading.Event()
    answers = []

    def answer(yes):
        answers.append(yes)
        page.close(dialog)
        answered.set()

    dialog = ft.AlertDialog(
        modal=True,
        title=ft.Text(title),
        content=ft.Text(text),
        actions=[
            ft.TextButton("Cancel", on_click=lambda e: answer(False)),
            ft.TextButton(
                yes_text,
                style=ft.ButtonStyle(color=Nord.TEXT_BRIGHT),
                on_click=lambda e: answer(True),
            ),
        ],
        actions_alignment=ft.MainAxisAlignment.END,
    )
    page.open(dialog)
    deadline = time.monotonic() + wait_seconds
    while not answered.wait(0.5):
        if is_cancelled() or time.monotonic() > deadline:
            page.close(dialog)
            return False
    return answers[0]
