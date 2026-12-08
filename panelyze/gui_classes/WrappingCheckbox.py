import flet as ft
from panelyze.gui_classes import Nord
from panelyze.gui_classes.SettingHelp import get_help_button


class WrappingCheckbox(ft.Row):
    """
    A checkbox whose label goes onto more lines when it doesn't fit, instead of being cut off (the label of Flet's own checkbox can't wrap). Used like "ft.Checkbox": "label", "value", "on_change" and "label_style". "help_key" adds a "?" after the label that shows what the setting does (see "SettingHelp.py").
    """

    def __init__(
        self,
        label,
        value=False,
        on_change=None,
        label_style=None,
        icon=None,
        help_key=None,
    ):
        super().__init__(vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=0)
        self.on_checkbox_change = on_change
        self.checkbox = ft.Checkbox(value=value, on_change=on_change)
        # Its label, which can be changed later ("label_text.value").
        self.label_text = ft.Text(label, style=label_style, expand=True)

        self.controls = [
            self.checkbox,
            # Clicking the label (or its optional icon) toggles the checkbox, the same as with a normal one.
            ft.Container(
                content=ft.Row(
                    [
                        *(
                            [
                                ft.Icon(icon, size=18, color=Nord.TEXT),
                                ft.Container(width=6),
                            ]
                            if icon
                            else []
                        ),
                        self.label_text,
                    ],
                    spacing=0,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                expand=True,
                on_click=self.handle_label_click,
            ),
        ]
        if help_key:
            self.controls.append(get_help_button(help_key))

    @property
    def value(self):
        return self.checkbox.value

    @value.setter
    def value(self, value):
        self.checkbox.value = value

    def handle_label_click(self, e):
        self.checkbox.value = not self.checkbox.value

        try:
            self.checkbox.update()
        except Exception:
            pass

        if self.on_checkbox_change:
            # Checkboxes send "true" or "false" as text.
            self.on_checkbox_change(
                ft.ControlEvent(
                    target=self.checkbox.uid or "",
                    name="change",
                    data=str(self.checkbox.value).lower(),
                    control=self.checkbox,
                    page=self.checkbox.page,
                )
            )
