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
"""

from __future__ import annotations

import math
from typing import Optional, Sequence

from PyQt5 import QtCore, QtWidgets

from .qt_profile_plot import QtProfilePlot
from .qt_settings_widgets import (
    RangeEditor,
    checked_choice,
    radio_group,
    select_radio,
)


PROFILE_Y_MODES: dict[str, str] = {
    "dtype": "Type range  [0, max(dtype)]",
    "image": "Image range  [min(image), max(image)]",
    "curve": "Curve range  [min(curve), max(curve)]",
    "custom": "Custom range",
}
"""dict[str, str]: Modes of the profile intensity axis and their labels."""

PROFILE_X_MODES: dict[str, str] = {
    "full": "Full width / height",
    "view": "Follow view (zoom and pan)",
}
"""dict[str, str]: Modes of the profile position axis and their labels."""

PROFILE_SOURCES: dict[str, str] = {
    "original": "Original",
    "processed": "Processed",
}
"""dict[str, str]: Values the profiles can plot, and their labels."""


class QtProfileSettingsWindow(QtWidgets.QMainWindow):
    """Settings of the intensity profiles.

    The window holds the settings and their controls; it does not know
    the image. The host computes the profiles from the settings and is
    told what to update by two signals:

    - :attr:`axes_changed`: only the axis ranges change
      (:attr:`y_mode`, :attr:`custom_range`, :attr:`x_mode`);
    - :attr:`curves_changed`: the curves must be recomputed
      (:attr:`source`, :attr:`average_width`, :attr:`show_luminance`).

    Parameters
    ----------
    parent : QWidget, optional
        Parent widget.
    reference_plot : QtProfilePlot, optional
        Profile whose displayed intensity range is copied by the *Use
        displayed range* button.

    Signals
    -------
    axes_changed : pyqtSignal()
        An axis setting changed.
    curves_changed : pyqtSignal()
        A setting of the plotted values changed.
    """

    axes_changed = QtCore.pyqtSignal()
    curves_changed = QtCore.pyqtSignal()

    def __init__(
        self,
        parent: Optional[QtWidgets.QWidget] = None,
        reference_plot: Optional[QtProfilePlot] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowFlags(QtCore.Qt.Window)
        self.setWindowTitle("Profile settings")

        self._reference_plot = reference_plot

        self._y_mode = "dtype"
        self._custom_range = (0.0, 255.0)
        self._x_mode = "full"
        self._source = "original"
        self._average_width = 1
        self._show_luminance = True

        self.setCentralWidget(self._create_panel())
        self._sync_controls()

    # ======================================================================
    # Axis settings
    # ======================================================================

    @property
    def y_mode(self) -> str:
        """str: Intensity axis, a key of :data:`PROFILE_Y_MODES`.

        - ``"dtype"`` (default): nominal range of the plotted values,
          ``[0, numpy.iinfo(dtype).max]`` for unsigned integers.
          Floating-point images use ``[0, 1]`` when their values fit in
          it, their finite range otherwise. Processed values use the
          output range of the interpolation curve.
        - ``"image"``: finite minimum and maximum of the whole image
          (all plotted channels). Stable while the cursor moves.
        - ``"curve"``: minimum and maximum of the displayed curves,
          recomputed at each cursor move (only the visible part in
          *Follow view* mode). Each profile has its own range.
        - ``"custom"``: :attr:`custom_range`.
        """
        return self._y_mode

    @y_mode.setter
    def y_mode(self, value: str) -> None:
        self._y_mode = checked_choice(value, PROFILE_Y_MODES)
        self._sync_controls()
        self.axes_changed.emit()

    @property
    def custom_range(self) -> tuple[float, float]:
        """tuple of float: Intensity range of the ``"custom"`` mode.

        Raises
        ------
        ValueError
            On assignment, if the bounds are not finite with
            ``min < max``.
        """
        return self._custom_range

    @custom_range.setter
    def custom_range(self, value: Sequence[float]) -> None:
        vmin, vmax = (float(bound) for bound in value)

        if not (math.isfinite(vmin) and math.isfinite(vmax)) or vmin >= vmax:
            raise ValueError("The custom range must be finite with min < max.")

        self._custom_range = (vmin, vmax)
        self._sync_controls()
        self.axes_changed.emit()

    @property
    def x_mode(self) -> str:
        """str: Position axis, a key of :data:`PROFILE_X_MODES`.

        - ``"full"`` (default): the whole width (height) of the image.
          When the image is zoomed, the visible part is highlighted.
        - ``"view"``: the axis follows the zoom and the pan, aligned
          pixel by pixel with the image.
        """
        return self._x_mode

    @x_mode.setter
    def x_mode(self, value: str) -> None:
        self._x_mode = checked_choice(value, PROFILE_X_MODES)
        self._sync_controls()
        self.axes_changed.emit()

    # ======================================================================
    # Value settings
    # ======================================================================

    @property
    def source(self) -> str:
        """str: Plotted values, a key of :data:`PROFILE_SOURCES`.

        - ``"original"`` (default): image values. Color images give one
          curve per channel (R, G, B), plus the luminance Y when
          :attr:`show_luminance` is set.
        - ``"processed"``: values mapped by the interpolation curve (one
          curve), whatever the display mode.
        """
        return self._source

    @source.setter
    def source(self, value: str) -> None:
        self._source = checked_choice(value, PROFILE_SOURCES)
        self._sync_controls()
        self.curves_changed.emit()

    @property
    def average_width(self) -> int:
        """int: Number of pixel lines averaged by the profiles (odd).

        The horizontal profile is the mean of the ``average_width`` rows
        centered on the cursor, the vertical profile the mean of the
        ``average_width`` columns. ``1`` by default.

        Raises
        ------
        ValueError
            On assignment, if the value is not an odd integer ``>= 1``.
        """
        return self._average_width

    @average_width.setter
    def average_width(self, value: int) -> None:
        if int(value) != value or value < 1 or int(value) % 2 == 0:
            raise ValueError("The profile width must be an odd integer >= 1.")

        self._average_width = int(value)
        self._sync_controls()
        self.curves_changed.emit()

    @property
    def show_luminance(self) -> bool:
        """bool: Draw the luminance (Y) of color images after R, G, B.

        ``True`` by default. Ignored for grayscale images and processed
        values.
        """
        return self._show_luminance

    @show_luminance.setter
    def show_luminance(self, value: bool) -> None:
        self._show_luminance = bool(value)
        self._sync_controls()
        self.curves_changed.emit()

    # ======================================================================
    # Controls
    # ======================================================================

    def _create_panel(self) -> QtWidgets.QWidget:
        """Create the controls of the window."""
        panel = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(panel)
        layout.setContentsMargins(10, 10, 10, 10)

        box, self._y_mode_group = radio_group(
            self, "Intensity axis", PROFILE_Y_MODES, "y_mode"
        )

        self._range_editor = RangeEditor()
        self._range_editor.range_edited.connect(
            lambda vmin, vmax: setattr(self, "custom_range", (vmin, vmax))
        )
        box.layout().addWidget(self._range_editor)

        use_displayed = QtWidgets.QPushButton("Use displayed range")
        use_displayed.setToolTip(
            "Copy the current intensity range of the horizontal profile "
            "into the custom range and select it"
        )
        use_displayed.clicked.connect(self._use_displayed_range)
        use_displayed.setEnabled(self._reference_plot is not None)
        box.layout().addWidget(use_displayed)

        layout.addWidget(box)

        box, self._x_mode_group = radio_group(
            self, "Position axis", PROFILE_X_MODES, "x_mode"
        )
        layout.addWidget(box)

        box, self._source_group = radio_group(
            self, "Values", PROFILE_SOURCES, "source"
        )

        self._luminance_checkbox = QtWidgets.QCheckBox(
            "Show luminance (Y) of color images"
        )
        self._luminance_checkbox.toggled.connect(
            lambda checked: setattr(self, "show_luminance", checked)
        )
        box.layout().addWidget(self._luminance_checkbox)

        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel("Averaged lines (odd)"))

        self._width_spin = QtWidgets.QSpinBox()
        self._width_spin.setRange(1, 999)
        self._width_spin.setSingleStep(2)
        self._width_spin.setToolTip(
            "Number of rows (horizontal profile) or columns (vertical "
            "profile) centered on the cursor and averaged to reduce the "
            "noise. An even value is rounded up."
        )
        self._width_spin.valueChanged.connect(self._on_width_edited)
        row.addWidget(self._width_spin, 1)
        box.layout().addLayout(row)

        layout.addWidget(box)
        layout.addStretch(1)

        close_button = QtWidgets.QPushButton("Close")
        close_button.clicked.connect(self.close)
        layout.addWidget(close_button, 0, QtCore.Qt.AlignRight)

        return panel

    def _sync_controls(self) -> None:
        """Show the current settings in the controls."""
        select_radio(self._y_mode_group, self._y_mode)
        select_radio(self._x_mode_group, self._x_mode)
        select_radio(self._source_group, self._source)

        self._range_editor.set_range(*self._custom_range)
        self._range_editor.setEnabled(self._y_mode == "custom")

        for widget, setter, value in (
            (self._width_spin, "setValue", self._average_width),
            (self._luminance_checkbox, "setChecked", self._show_luminance),
        ):
            widget.blockSignals(True)
            getattr(widget, setter)(value)
            widget.blockSignals(False)

        self._luminance_checkbox.setEnabled(self._source == "original")

    def _on_width_edited(self, value: int) -> None:
        """Apply the typed width, rounding an even value up."""
        if value % 2 == 0:
            # Re-enters this method with an odd value.
            self._width_spin.setValue(value + 1)
            return

        self.average_width = value

    def _use_displayed_range(self) -> None:
        """Copy the displayed intensity range into the custom range."""
        displayed = self._reference_plot.y_range

        if displayed is None:
            return

        self.custom_range = displayed
        self.y_mode = "custom"
