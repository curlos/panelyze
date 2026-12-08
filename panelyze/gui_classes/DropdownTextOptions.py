import flet as ft
from panelyze.gui_classes import Nord
from panelyze.gui_classes.SettingHelp import get_help_button


def add_descriptions(dropdown, descriptions):
    """
    Shows a short grey line under the dropdown that explains the selected choice ("descriptions" has one for each choice's key), so the choices themselves can have short names that fit in the box.
    """
    change_setting = dropdown.on_change

    def show_description(e=None):
        dropdown.helper_text = descriptions.get(dropdown.value, "")
        if dropdown.page:
            dropdown.update()

    def handle_change(e):
        show_description()
        if change_setting:
            change_setting(e)

    dropdown.on_change = handle_change
    show_description()
    return dropdown


class DropdownTextOptions(ft.Dropdown):
    """
    A dropdown in the app's look. Its "helper_text" (the grey line that explains the choice) is shown by "with_description" as a text of its own under it, which wraps: Flet 0.28's dropdown cuts its own helper text to one line with "…". "help_key" adds a "?" next to it there that shows what the setting does (see "SettingHelp.py").
    """

    def __init__(
        self, label, options, value, on_change, descriptions=None, help_key=None
    ):
        super().__init__()
        self.help_key = help_key
        self.label = label
        self.options = options
        self.value = value
        self.on_change = on_change

        self.text_style = ft.TextStyle(
            color=Nord.TEXT,  # Text color of the selected item
            size=14,  # Font size
        )
        self.fill_color = Nord.SURFACE  # Background color of the dropdown
        # No other color when the mouse is over it (Flutter paints one over the box and the grey line under it otherwise).
        self.hover_color = ft.Colors.TRANSPARENT
        self.border_color = Nord.BLUE
        self.border_radius = 0
        # Flet 0.28's dropdown (Flutter's DropdownMenu) colors its open menu with this, not the theme's "canvas_color". A shade lighter than the page, with a shadow, like the tooltips and dialogs, so the open menu stands out from the page (the page's own color blended in).
        self.bgcolor = Nord.SURFACE_HIGH
        self.elevation = 8
        # As wide as the settings column, like every other field (otherwise each dropdown is as wide as its longest choice).
        self.expand = True
        # Long choices are cut off with "…" instead of pushing the arrow out of the box.
        self.options_fill_horizontally = True
        if descriptions:
            add_descriptions(self, descriptions)

    def get_description(self):
        # Made when it's first needed: Flet's own __init__ already sets "helper_text".
        if not hasattr(self, "_description"):
            self._description_text = ft.Text("", size=12, color=Nord.TEXT_MUTED)
            self._description = ft.Container(
                content=self._description_text,
                # In line with the text in the box, like Flet's helper text was.
                padding=ft.padding.only(left=12),
                visible=False,
            )
        return self._description

    @property
    def helper_text(self):
        self.get_description()
        return self._description_text.value

    @helper_text.setter
    def helper_text(self, value):
        description = self.get_description()
        self._description_text.value = value
        description.visible = bool(value)

    def with_description(self):
        """
        This dropdown with its description under it, to put in a layout instead of the dropdown alone.
        """
        dropdown = (
            ft.Row([self, get_help_button(self.help_key)], spacing=0)
            if self.help_key
            else self
        )
        return ft.Column(controls=[dropdown, self.get_description()], spacing=4)

    def update(self):
        super().update()
        # Its description changes with the choice.
        if self.get_description().page:
            self.get_description().update()

    def before_update(self):
        # Flet 0.28's "menu_height" is a fixed height, not a maximum: only long lists get one (and scroll), short ones are as tall as their choices.
        # Here so it follows lists that change later (voices, models).
        self.menu_height = 300 if len(self.options or []) > 7 else None
        super().before_update()
