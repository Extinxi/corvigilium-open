"""The eye by the clock, with its menu and notifications. Shortened from an earlier app by the same author.

A notification can be read over somebody's shoulder, so it holds only what the owner asked to be reminded of.
Windows only. Make it and use it on the window's own thread.
"""
from pathlib import Path

NAME = "Corvigilium"
ICON = Path(__file__).with_name("corvigilium.ico")


class Tray:
    """The sign by the clock, with its menu and notifications."""
    def __init__(self, form, on_open, on_quit):
        import clr
        clr.AddReference("System.Windows.Forms")
        clr.AddReference("System.Drawing")
        import System.Windows.Forms as WinForms
        from System.Drawing import Font, FontStyle, Icon

        self._forms, self._on_open, self._on_click = WinForms, on_open, on_open
        self._menu = WinForms.ContextMenuStrip()
        open_it = WinForms.ToolStripMenuItem("Open Corvigilium")
        open_it.Font = Font(open_it.Font, FontStyle.Bold)
        open_it.Click += lambda sender, args: on_open()
        quit_it = WinForms.ToolStripMenuItem("Quit")
        quit_it.Click += lambda sender, args: on_quit()
        self._menu.Items.Add(open_it)
        self._menu.Items.Add(quit_it)

        def clicked(sender, args):
            if args.Button == WinForms.MouseButtons.Left:
                on_open()

        self._icon = WinForms.NotifyIcon()
        self._icon.Icon = Icon(str(ICON), WinForms.SystemInformation.SmallIconSize)
        self._icon.Text, self._signs = NAME, None
        self._icon.ContextMenuStrip = self._menu
        self._icon.MouseClick += clicked
        self._icon.BalloonTipClicked += lambda sender, args: self._on_click()
        self._icon.Visible = True

    def notify(self, title, text, on_click=None):
        self._on_click = on_click or self._on_open
        self._icon.ShowBalloonTip(10_000, title, text or " ", getattr(self._forms.ToolTipIcon, "None"))

    def hears(self, on: bool) -> None:
        """A red dot on the sign while the microphone is open."""
        if not self._signs:  # made once: Windows never gives back the place of an icon made from a picture
            from System.Drawing import Bitmap, Brushes, Graphics, Icon
            picture = Bitmap(self._icon.Icon.ToBitmap())
            g, d = Graphics.FromImage(picture), max(6, picture.Width * 7 // 16)
            g.FillEllipse(Brushes.Red, picture.Width - d, picture.Height - d, d - 1, d - 1)
            g.Dispose()
            self._signs = (self._icon.Icon, Icon.FromHandle(picture.GetHicon()))
        self._icon.Icon = self._signs[on]
        self._icon.Text = f"{NAME}, the microphone is on" if on else NAME

    def remove(self):
        """Without this, Windows shows a dead icon until the mouse passes over it."""
        self._icon.Visible = False
        self._icon.Dispose()
