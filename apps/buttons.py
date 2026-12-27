"""Named buttons and texts inside other programs' windows, through Windows UI Automation. Only runs on Windows.

Nothing here looks at the screen or moves the mouse: a button is found by its name or id and asked to press itself.
"""
import clr

for _part in ("UIAutomationClient", "UIAutomationTypes"):
    clr.AddReference(_part + ", Version=4.0.0.0, Culture=neutral, PublicKeyToken=31bf3856ad364e35")
from System import IntPtr, InvalidOperationException
from System.Windows.Automation import (AutomationElement, Condition, ControlType, ElementNotAvailableException,
                                       ElementNotEnabledException,
                                       ExpandCollapsePattern, InvokePattern, OrCondition, PropertyCondition,
                                       SelectionItemPattern, TogglePattern, TreeScope, ValuePattern)

KINDS = {"button": ControlType.Button, "link": ControlType.Hyperlink, "field": ControlType.Edit,
         "page": ControlType.Document, "text": ControlType.Text, "check": ControlType.CheckBox, "choice": ControlType.ComboBox,
         "radio": ControlType.RadioButton, "item": ControlType.ListItem, "menu": ControlType.MenuItem, "tab": ControlType.TabItem,
         "branch": ControlType.TreeItem}
USABLE = ("button", "link", "field", "check", "choice", "radio", "item", "menu", "tab", "branch")

GONE = (ElementNotAvailableException, ElementNotEnabledException, InvalidOperationException)  # it went away, or can't be used now


class Thing:
    """One control in a window. Once it is gone, it answers with empty values instead of raising."""
    def __init__(self, element):
        self._it = element

    def _ask(self, what, otherwise):
        try:
            return getattr(self._it.Current, what)
        except ElementNotAvailableException:
            return otherwise

    @property
    def name(self) -> str:
        return self._ask("Name", "") or ""

    @property
    def id(self) -> str:
        return self._ask("AutomationId", "") or ""

    @property
    def enabled(self) -> bool:
        return bool(self._ask("IsEnabled", False))

    @property
    def value(self) -> str:
        """What is written in a field, or the address behind a link."""
        it = self._pattern(ValuePattern.Pattern)
        try:
            return (it.Current.Value or "") if it else ""
        except ElementNotAvailableException:
            return ""

    @property
    def holds(self) -> str | None:
        """What stands in a field that can be written in. None for a password, and when it can't be known."""
        return None if self._ask("IsPassword", True) or self.fixed or not self._pattern(ValuePattern.Pattern) else self.value

    @property
    def fixed(self) -> bool:
        """It only shows something, like the display of a calculator."""
        it = self._pattern(ValuePattern.Pattern)
        try:
            return bool(it and it.Current.IsReadOnly)
        except ElementNotAvailableException:
            return True

    @property
    def place(self) -> tuple[int, int] | None:
        """Its middle on the screen, or None when it isn't shown."""
        try:
            r = self._it.Current.BoundingRectangle
            return None if r.IsEmpty else (int(r.X + r.Width / 2), int(r.Y + r.Height / 2))
        except Exception:
            return None

    def _pattern(self, which):
        try:
            return self._it.GetCurrentPattern(which)
        except Exception:  # it doesn't have it, or it is gone
            return None

    def press(self) -> bool:
        """False if it can't be pressed, or if it went away meanwhile."""
        try:
            it = self._pattern(InvokePattern.Pattern)
            if it:
                it.Invoke()
                return True
            it = self._pattern(TogglePattern.Pattern)
            if it:
                it.Toggle()
                return True
            it = self._pattern(SelectionItemPattern.Pattern)
            if it:
                it.Select()
                return True
            it = self._pattern(ExpandCollapsePattern.Pattern)
            if it:
                it.Expand()
            return bool(it)
        except GONE:
            return False

    def every(self, kind: str) -> list["Thing"]:
        return _all(self._it, PropertyCondition(AutomationElement.ControlTypeProperty, KINDS[kind]))

    def write(self, text: str) -> bool:
        it = self._pattern(ValuePattern.Pattern)
        try:
            if not it or self._ask("IsPassword", True) or it.Current.IsReadOnly:  # never a password field, and unknown counts as one
                return False
            it.SetValue(text)
            return True
        except GONE:
            return False

    def texts(self) -> list[str]:
        return [t for t in (x.name for x in _all(self._it, Condition.TrueCondition)) if t]


class Inside:
    """What is in one window."""

    def __init__(self, window: int):
        self._root = AutomationElement.FromHandle(IntPtr(window))

    def by_id(self, name: str) -> Thing | None:
        found = self._root.FindFirst(TreeScope.Descendants, PropertyCondition(AutomationElement.AutomationIdProperty, name))
        return Thing(found) if found else None

    def controls(self) -> list[tuple[str, Thing]]:
        """(kind, thing) for everything that can be used now and is on the screen."""
        kinds = {KINDS[k].Id: k for k in USABLE}
        any_of = OrCondition(*[PropertyCondition(AutomationElement.ControlTypeProperty, KINDS[k]) for k in USABLE])
        found = []
        for t in _all(self._root, any_of):
            kind = t._ask("ControlType", None)
            if kind is not None and kind.Id in kinds and t.enabled and not t._ask("IsOffscreen", True):
                found.append((kinds[kind.Id], t))
        return found

    def every(self, kind: str) -> list[Thing]:
        return _all(self._root, PropertyCondition(AutomationElement.ControlTypeProperty, KINDS[kind]))


def focus_takes_text() -> bool:
    """The place with the cursor is for text, and not for a password. Unknown counts as no."""
    try:
        now = AutomationElement.FocusedElement.Current
        return not now.IsPassword and now.IsEnabled and now.ControlType.Id in (ControlType.Edit.Id, ControlType.Document.Id, ControlType.ComboBox.Id)
    except Exception:
        return False


def _all(element, condition):
    try:
        found = element.FindAll(TreeScope.Descendants, condition)
    except ElementNotAvailableException:
        return []
    return [Thing(found[i]) for i in range(found.Count)]
