"""
pyclickimage - Python library to select points on a image [pyqt5 GUI]
Copyright (C) 2025-2026 Artezaru, artezaru.github@proton.me

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with this program.  If not, see <https://www.gnu.org/licenses/>.

Small widgets shared by the settings windows (profiles, histogram).
"""

from __future__ import annotations

from typing import Optional

from PyQt5 import QtCore, QtWidgets


def checked_choice(value: str, choices) -> str:
    """Return ``value`` in lower case if it is one of ``choices``.

    Parameters
    ----------
    value : str
        Value to check.
    choices : iterable of str
        Accepted values (for example the keys of a dict).

    Raises
    ------
    ValueError
        If ``value`` is not accepted.
    """
    value = str(value).lower()

    if value not in choices:
        raise ValueError(f"Expected one of {tuple(choices)}, got {value!r}.")

    return value


def radio_group(
    owner: QtCore.QObject,
    title: str,
    choices: dict[str, str],
    setting: str,
) -> tuple[QtWidgets.QGroupBox, QtWidgets.QButtonGroup]:
    """Create a group box of radio buttons bound to a property.

    Parameters
    ----------
    owner : QObject
        Object holding the property.
    title : str
        Title of the group box.
    choices : dict[str, str]
        ``{key: label}``, one button per item.
    setting : str
        Name of the property of ``owner``: clicking a button assigns its
        key to it.

    Returns
    -------
    box : QGroupBox
        Group box holding the buttons (vertical layout, to which more
        rows can be added).
    group : QButtonGroup
        Exclusive group; each button stores its key in its ``"key"``
        property (see :func:`select_radio`).
    """
    box = QtWidgets.QGroupBox(title)
    layout = QtWidgets.QVBoxLayout(box)
    group = QtWidgets.QButtonGroup(box)

    for key, label in choices.items():
        button = QtWidgets.QRadioButton(label)
        button.setProperty("key", key)
        group.addButton(button)
        layout.addWidget(button)

    group.buttonClicked.connect(
        lambda button: setattr(owner, setting, button.property("key"))
    )

    return box, group


def select_radio(group: QtWidgets.QButtonGroup, key: str) -> None:
    """Check the button of ``group`` whose key is ``key``."""
    for button in group.buttons():
        button.setChecked(button.property("key") == key)


class RangeEditor(QtWidgets.QWidget):
    """Two spin boxes editing a ``(min, max)`` range.

    An invalid range (``min >= max``) is shown in red and not emitted.

    Parameters
    ----------
    parent : QWidget, optional
        Parent widget.

    Signals
    -------
    range_edited : pyqtSignal(float, float)
        The user typed a valid range.
    """

    range_edited = QtCore.pyqtSignal(float, float)

    def __init__(self, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent)

        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self._spins = (QtWidgets.QDoubleSpinBox(), QtWidgets.QDoubleSpinBox())

        for label, spin in zip(("Min", "Max"), self._spins):
            spin.setRange(-1e12, 1e12)
            spin.setDecimals(4)
            spin.setKeyboardTracking(False)
            # The width needed by the range would widen the whole window.
            spin.setMinimumWidth(80)
            spin.setSizePolicy(
                QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Fixed
            )
            spin.valueChanged.connect(self._on_edited)

            layout.addWidget(QtWidgets.QLabel(label))
            layout.addWidget(spin, 1)

    def set_range(self, vmin: float, vmax: float) -> None:
        """Show a range without emitting :attr:`range_edited`."""
        for spin, value in zip(self._spins, (vmin, vmax)):
            spin.blockSignals(True)
            spin.setValue(value)
            spin.blockSignals(False)

        self._show_validity()

    def _show_validity(self) -> bool:
        """Color the values in red when ``min >= max``; return validity."""
        vmin, vmax = (spin.value() for spin in self._spins)
        valid = vmin < vmax

        for spin in self._spins:
            spin.setStyleSheet("" if valid else "color: #d62728;")

        return valid

    def _on_edited(self, *_) -> None:
        """Emit :attr:`range_edited` when the typed range is valid."""
        if self._show_validity():
            self.range_edited.emit(*(spin.value() for spin in self._spins))
