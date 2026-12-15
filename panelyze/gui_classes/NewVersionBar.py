import flet as ft

from panelyze.gui_classes import Nord


def make_new_version_bar(new_version, current_version, release_url, on_later):
    """
    The bar under the tabs when a newer version is on GitHub (see update_check.py): which version is out, a button to its release page, and "Later", which hides the bar until the app is opened again.
    """
    return ft.Container(
        bgcolor=Nord.SURFACE,
        border=ft.border.all(1, Nord.ACCENT),
        border_radius=6,
        padding=ft.padding.symmetric(horizontal=12, vertical=6),
        # Lined up with the tab's content under it.
        margin=ft.margin.only(left=16, right=16, top=10),
        content=ft.Row(
            # One line in a wide window. In a narrow one, "You have ..." and then the buttons go onto the next lines, instead of past the window's edge.
            wrap=True,
            # The buttons right after the text, so the eye doesn't travel across the window to them.
            spacing=16,
            run_spacing=4,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Row(
                    tight=True,
                    controls=[
                        ft.Icon(ft.Icons.ARROW_CIRCLE_UP_OUTLINED, color=Nord.ACCENT),
                        ft.Text(
                            f"Panelyze {new_version} is available.",
                            weight=ft.FontWeight.BOLD,
                            color=Nord.TEXT_BRIGHT,
                        ),
                    ],
                ),
                ft.Text(f"You have {current_version}.", color=Nord.TEXT_MUTED),
                ft.Row(
                    tight=True,
                    controls=[
                        ft.ElevatedButton(
                            style=Nord.button_style("primary"),
                            text="See what's new and download",
                            # Opens the release page in the browser.
                            url=release_url,
                        ),
                        ft.TextButton(text="Later", on_click=lambda e: on_later()),
                    ],
                ),
            ],
        ),
    )
