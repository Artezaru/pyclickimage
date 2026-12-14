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
from typing import Callable, Optional, Sequence, Union

import numpy as np

from PyQt5.QtCore import QLineF, QRect, QRectF, Qt
from PyQt5.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QPainter,
    QPen,
)
from PyQt5.QtWidgets import QSizePolicy, QWidget


# A curve given to ``set_curves``: Y values alone (drawn with
# ``line_color``) or ``(y_values, color)``.
CurveSpec = Union[Sequence[float], tuple[Sequence[float], Optional[QColor]]]


class QtProfilePlot(QWidget):
    """Interactive 1D line-profile plot widget.

    ``QtProfilePlot`` is a lightweight Qt widget for displaying a sampled
    one-dimensional profile using only Qt painting primitives.

    Two display orientations are supported. The orientation describes
    where the profile is intended to be placed relative to an image.

    ``"horizontal"``
        Profile associated with the horizontal image direction.

        The data coordinates are mapped as follows:

        * X is mapped to the horizontal screen direction.
        * Y is mapped to the vertical screen direction.
        * X ticks and labels are displayed at the bottom.
        * Y ticks and labels are displayed on the left.

        This mode is therefore suitable for a profile displayed below
        an image.

        The resulting coordinate system is the conventional Cartesian
        representation::

            Y
            ^
            |
            |       /
            |     /
            |   /
            +-----------------> X

    ``"vertical"``
        Profile associated with the vertical image direction.

        The data coordinates are mapped as follows:

        * X is mapped to the vertical screen direction, increasing
          from top to bottom (image convention).
        * Y is mapped to the horizontal screen direction.
        * X ticks and labels are displayed on the right.
        * Y ticks and labels are displayed at the bottom.

        This mode is suitable for a profile displayed to the right of
        an image. All text remains horizontal and readable.

    The widget does not physically rotate itself using
    ``QPainter.rotate()``. Instead, the data-to-screen coordinate
    mapping is changed.

    This approach has several advantages:

    * the QWidget keeps its normal Qt geometry;
    * the widget can be inserted normally into Qt layouts;
    * text remains horizontal and readable;
    * tick labels do not need to be rotated;
    * the same widget can be used below or beside an image;
    * mouse interaction can later use the same coordinate mapping.

    Parameters
    ----------
    x : Sequence[float], optional
        X coordinates of the sampled profile.
    y : Sequence[float], optional
        Y values corresponding to ``x``.
    parent : QWidget, optional
        Parent Qt widget.

    Raises
    ------
    ValueError
        If only one of ``x`` or ``y`` is provided.
    ValueError
        If ``x`` and ``y`` have different lengths.
    ValueError
        If an invalid orientation is specified.

    Examples
    --------
    Create a standard horizontal profile::

        plot = QtProfilePlot(
            x=[0, 1, 2, 3],
            y=[0, 2, 1, 4],
        )

        plot.orientation = "horizontal"

    In this mode the profile is intended to be placed below an image.

    Create a vertical profile::

        plot.orientation = "vertical"

    In this mode X is vertical and Y is horizontal, so the profile can
    be placed to the right of an image.

    Configure axis titles::

        plot.x_title = "Position"
        plot.y_title = "Intensity"

    Fix the Y axis with explicit ticks (the axis spans
    ``[min(ticks), max(ticks)]``)::

        plot.y_ticks = [0, 51, 102, 153, 204, 255]

    Go back to automatic ticks computed from the data::

        plot.y_ticks = None

    Sample a function::

        plot.set_function(
            lambda x: x * x,
            0.0,
            10.0,
            samples=200,
        )

    Display several curves sharing the same X coordinates (for example
    the R, G and B channels of a color image)::

        plot.set_curves(
            x,
            [(red, QColor("red")), (green, QColor("green"))],
        )

    Fix the visible part of the axes, independently of the data::

        plot.x_range = (100.0, 200.0)
        plot.y_range = (0.0, 255.0)

    Notes
    -----
    The widget intentionally performs its own drawing rather than using
    Qt Charts or another plotting library.

    The current implementation uses linear mappings for both axes.

    **Ticks and axis range.** For each axis, the range is, by order of
    priority:

    * the explicit range (``x_range`` / ``y_range``);
    * ``[min(ticks), max(ticks)]`` when explicit ticks (a sequence of at
      least two distinct values) are given;
    * the finite data range.

    Explicit ticks are used as given (those outside the range are not
    drawn). Otherwise "nice" ticks (steps of 1, 2, 2.5 or 5 times a
    power of ten) are built inside the range. Data outside the range
    are clipped to the plot area.

    The major grid lines are drawn at the tick positions.

    **Large profiles.** When a curve has many more samples than the plot
    has pixels, each pixel column is reduced to the minimum and maximum
    of its samples before drawing, so the drawing cost depends on the
    widget size, not on the number of samples.

    See Also
    --------
    set_data
        Set sampled profile data.
    set_function
        Sample and display a mathematical function.
    set_orientation
        Change the profile orientation.
    """

    HORIZONTAL = "horizontal"
    VERTICAL = "vertical"

    def __init__(
        self,
        x: Sequence[float] | None = None,
        y: Sequence[float] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        """Initialize the line plot widget.

        Parameters
        ----------
        x : Sequence[float], optional
            X coordinates.
        y : Sequence[float], optional
            Y values.
        parent : QWidget, optional
            Parent Qt widget.

        Raises
        ------
        ValueError
            If only one of ``x`` or ``y`` is provided.
        """
        super().__init__(parent)

        # ==============================================================
        # Data
        # ==============================================================

        # Common X coordinates and the curves ``(y, color)`` drawn
        # against them. ``color=None`` means ``line_color``.
        self._x = np.empty(0, dtype=np.float64)
        self._curves: list[tuple[np.ndarray, Optional[QColor]]] = []

        # Whether ``_x`` is strictly increasing (enables the fast
        # visible-window search and the per-pixel reduction).
        self._x_sorted = True

        # ==============================================================
        # Orientation
        # ==============================================================

        # Horizontal:
        #     X -> screen X
        #     Y -> screen Y
        #
        # Vertical:
        #     X -> screen Y
        #     Y -> screen X
        self._orientation = self.HORIZONTAL

        # ==============================================================
        # Margins
        # ==============================================================

        # These margins are deliberately large enough for tick labels.
        self._margin_left = 55
        self._margin_top = 25
        self._margin_right = 55
        self._margin_bottom = 55

        # ==============================================================
        # Colors
        # ==============================================================

        palette = self.palette()

        self._background_color = palette.base().color()
        self._border_color = palette.mid().color()
        self._line_color = palette.highlight().color()

        self._grid_color = QColor(210, 210, 210)

        self._axis_color = QColor(80, 80, 80)
        self._text_color = QColor(80, 80, 80)

        # ==============================================================
        # Line and drawing widths
        # ==============================================================

        self._line_width = 2

        self._border_width = 1
        self._grid_width = 1
        self._axis_width = 1
        self._tick_width = 1

        self._tick_length = 4

        # ==============================================================
        # Grid configuration
        # ==============================================================

        # Number of intervals of the automatic ticks.
        self._grid_x = 5
        self._grid_y = 5

        # ==============================================================
        # Font
        # ==============================================================

        self._font = QFont()
        self._font.setPointSize(8)

        # ==============================================================
        # Visibility
        # ==============================================================

        self._show_grid = True
        self._show_axes = True
        self._show_ticks = True
        self._show_labels = True

        # ==============================================================
        # Axis titles
        # ==============================================================

        self._x_title = "pixels"
        self._y_title = "Intensity"

        # ==============================================================
        # Explicit ticks
        # ==============================================================

        # None, or a list of floats. Used only when it holds at least
        # two distinct values (see _resolve_axis).
        self._x_ticks: list[float] | None = None
        self._y_ticks: list[float] | None = None

        # ==============================================================
        # Explicit ranges and highlighted span
        # ==============================================================

        # None, or (vmin, vmax) with vmin < vmax.
        self._x_range: tuple[float, float] | None = None
        self._y_range: tuple[float, float] | None = None

        # Span of the X axis drawn as a translucent band, for example
        # the part of the image currently visible in a zoomed viewer.
        self._highlight_range: tuple[float, float] | None = None

        self._highlight_color = QColor(palette.highlight().color())

        # ==============================================================
        # Formatters
        # ==============================================================

        self._x_formatter: Callable[[float], str] = (
            lambda value: f"{value:g}"
        )

        self._y_formatter: Callable[[float], str] = (
            lambda value: f"{value:g}"
        )

        # ==============================================================
        # Qt configuration
        # ==============================================================

        self.setMinimumSize(120, 80)

        self.setSizePolicy(
            QSizePolicy.Expanding,
            QSizePolicy.Expanding,
        )

        # ==============================================================
        # Initial data
        # ==============================================================

        if x is not None or y is not None:
            if x is None or y is None:
                raise ValueError(
                    "x and y must be provided together."
                )

            self.set_data(x, y)

    # ==================================================================
    # Data
    # ==================================================================

    @property
    def x(self) -> list[float]:
        """list[float]: Copy of the X coordinates."""
        return self._x.tolist()

    @property
    def y(self) -> list[float]:
        """list[float]: Copy of the Y values of the first curve.

        Empty when no curve is set.
        """
        if not self._curves:
            return []

        return self._curves[0][0].tolist()

    @property
    def curves(self) -> list[tuple[list[float], Optional[QColor]]]:
        """list: Copy of the curves as ``(y_values, color)`` pairs.

        ``color`` is ``None`` for curves drawn with ``line_color``.
        """
        return [
            (values.tolist(), None if color is None else QColor(color))
            for values, color in self._curves
        ]

    def set_data(
        self,
        x: Sequence[float],
        y: Sequence[float],
    ) -> None:
        """Set the sampled profile data (single curve).

        Parameters
        ----------
        x : Sequence[float]
            X coordinates.
        y : Sequence[float]
            Y values.

        Raises
        ------
        ValueError
            If ``x`` and ``y`` contain different numbers of values.

        Notes
        -----
        Values are converted to ``float`` before being stored.
        Non-finite values (``NaN``, ``inf``) are allowed: they are
        ignored when computing the automatic range and break the line.

        The curve is drawn with :attr:`line_color`. Equivalent to
        ``set_curves(x, [y])``.
        """
        self.set_curves(x, [y])

    def set_curves(
        self,
        x: Sequence[float],
        curves: Sequence[CurveSpec],
    ) -> None:
        """Set several curves sharing the same X coordinates.

        Parameters
        ----------
        x : Sequence[float]
            X coordinates, common to every curve.
        curves : Sequence
            Each item is either the Y values of a curve (drawn with
            :attr:`line_color`) or a ``(y_values, color)`` pair, where
            ``color`` is anything accepted by ``QColor`` or ``None``.
            Curves are drawn in order (the last one on top).

        Raises
        ------
        ValueError
            If a curve does not have the same number of values as ``x``.

        Notes
        -----
        Values are stored as ``float64`` NumPy arrays. Non-finite values
        are allowed: they are ignored when computing the automatic range
        and break the line.
        """
        x_values = np.asarray(x, dtype=np.float64).ravel().copy()

        parsed: list[tuple[np.ndarray, Optional[QColor]]] = []

        for curve in curves:
            if (
                isinstance(curve, tuple)
                and len(curve) == 2
                and (
                    curve[1] is None
                    or isinstance(curve[1], (QColor, str, Qt.GlobalColor))
                )
            ):
                values, color = curve
            else:
                values, color = curve, None

            y_values = np.asarray(values, dtype=np.float64).ravel().copy()

            if y_values.size != x_values.size:
                raise ValueError(
                    "x and y must contain the same number of values."
                )

            parsed.append(
                (y_values, None if color is None else QColor(color))
            )

        self._x = x_values
        self._curves = parsed

        self._x_sorted = bool(
            x_values.size < 2 or np.all(np.diff(x_values) > 0)
        )

        self.update()

    def set_function(
        self,
        function: Callable[[float], float],
        x_min: float,
        x_max: float,
        samples: int = 500,
    ) -> None:
        """Sample a function and display it.

        Parameters
        ----------
        function : Callable[[float], float]
            Function to evaluate.
        x_min : float
            Minimum X value.
        x_max : float
            Maximum X value.
        samples : int, default=500
            Number of uniformly spaced samples.

        Raises
        ------
        ValueError
            If ``samples < 2``.
        ValueError
            If ``x_max <= x_min``.
        """
        if samples < 2:
            raise ValueError(
                "samples must be greater than or equal to 2."
            )

        if x_max <= x_min:
            raise ValueError(
                "x_max must be greater than x_min."
            )

        step = (x_max - x_min) / (samples - 1)

        x_values = [
            x_min + index * step
            for index in range(samples)
        ]

        y_values = [
            float(function(value))
            for value in x_values
        ]

        self.set_data(x_values, y_values)

    def clear(self) -> None:
        """Remove all plotted data.

        The widget itself remains visible, but the profile is removed.
        Ranges, ticks and the highlighted span are kept.
        """
        self._x = np.empty(0, dtype=np.float64)
        self._curves = []
        self._x_sorted = True

        self.update()

    # ==================================================================
    # Orientation
    # ==================================================================

    @property
    def orientation(self) -> str:
        """str: Current plot orientation.

        Returns
        -------
        str
            Either ``"horizontal"`` or ``"vertical"``.

        Notes
        -----
        ``"horizontal"`` means:

        * X is horizontal.
        * Y is vertical.
        * X axis is at the bottom.
        * Y axis is at the left.

        ``"vertical"`` means:

        * X is vertical (increasing from top to bottom).
        * Y is horizontal.
        * X axis is at the right.
        * Y axis is at the bottom.
        """
        return self._orientation

    @orientation.setter
    def orientation(self, value: str) -> None:
        """Set the plot orientation."""
        self.set_orientation(value)

    def set_orientation(self, value: str) -> None:
        """Set the logical orientation of the profile.

        Parameters
        ----------
        value : str
            Either ``"horizontal"`` or ``"vertical"``.

        Raises
        ------
        ValueError
            If ``value`` is not a supported orientation.

        Notes
        -----
        The QWidget itself is never rotated.

        In ``horizontal`` mode::

            screen_x = X
            screen_y = Y

        In ``vertical`` mode::

            screen_x = Y
            screen_y = X

        This makes the vertical mode suitable for a profile displayed
        beside the right side of an image.
        """
        value = str(value).lower()

        if value not in (
            self.HORIZONTAL,
            self.VERTICAL,
        ):
            raise ValueError(
                "orientation must be 'horizontal' or 'vertical'."
            )

        if self._orientation == value:
            return

        self._orientation = value

        self.update()

    # ==================================================================
    # Appearance
    # ==================================================================

    def _color_property(name: str):
        """Create a QColor property."""

        def getter(self):
            return getattr(self, f"_{name}")

        def setter(self, value):
            setattr(
                self,
                f"_{name}",
                QColor(value),
            )
            self.update()

        return property(getter, setter)

    background_color = _color_property(
        "background_color"
    )

    line_color = _color_property(
        "line_color"
    )

    @property
    def line_width(self) -> int:
        """int: Width of the plotted line in pixels."""
        return self._line_width

    @line_width.setter
    def line_width(self, value: int) -> None:
        value = int(value)

        if value <= 0:
            raise ValueError(
                "line_width must be greater than zero."
            )

        self._line_width = value

        self.update()

    @property
    def show_grid(self) -> bool:
        """bool: Whether major grid lines are displayed."""
        return self._show_grid

    @show_grid.setter
    def show_grid(self, value: bool) -> None:
        self._show_grid = bool(value)
        self.update()

    @property
    def show_axes(self) -> bool:
        """bool: Whether the main axes are displayed."""
        return self._show_axes

    @show_axes.setter
    def show_axes(self, value: bool) -> None:
        self._show_axes = bool(value)
        self.update()

    @property
    def show_ticks(self) -> bool:
        """bool: Whether tick marks are displayed."""
        return self._show_ticks

    @show_ticks.setter
    def show_ticks(self, value: bool) -> None:
        self._show_ticks = bool(value)
        self.update()

    @property
    def show_labels(self) -> bool:
        """bool: Whether tick labels are displayed."""
        return self._show_labels

    @show_labels.setter
    def show_labels(self, value: bool) -> None:
        self._show_labels = bool(value)
        self.update()

    # ==================================================================
    # Axis configuration
    # ==================================================================

    @property
    def x_title(self) -> str:
        """str: Title associated with the X data axis."""
        return self._x_title

    @x_title.setter
    def x_title(self, value: str) -> None:
        self._x_title = str(value)
        self.update()

    @property
    def y_title(self) -> str:
        """str: Title associated with the Y data axis."""
        return self._y_title

    @y_title.setter
    def y_title(self, value: str) -> None:
        self._y_title = str(value)
        self.update()

    @staticmethod
    def _parse_ticks(
        value: Sequence[float] | None,
    ) -> list[float] | None:
        """Convert a tick sequence to a list of floats.

        Parameters
        ----------
        value : Sequence[float] or None
            Tick positions.

        Returns
        -------
        list of float or None
            ``None`` if ``value`` is ``None``, otherwise the values as
            floats.

        Raises
        ------
        ValueError
            If a tick is not finite.
        """
        if value is None:
            return None

        ticks = [float(tick) for tick in value]

        if not all(math.isfinite(tick) for tick in ticks):
            raise ValueError(
                "Tick positions must be finite."
            )

        return ticks

    @property
    def x_ticks(self) -> list[float] | None:
        """list[float] or None: Explicit X-axis tick positions.

        A sequence of at least two distinct values is used as given:
        the X axis then spans ``[min(x_ticks), max(x_ticks)]``.
        Otherwise (``None``, fewer than two values, or all values
        equal), equally spaced ticks are built from the data range.
        """
        return None if self._x_ticks is None else self._x_ticks.copy()

    @x_ticks.setter
    def x_ticks(
        self,
        value: Sequence[float] | None,
    ) -> None:
        self._x_ticks = self._parse_ticks(value)
        self.update()

    @property
    def y_ticks(self) -> list[float] | None:
        """list[float] or None: Explicit Y-axis tick positions.

        A sequence of at least two distinct values is used as given:
        the Y axis then spans ``[min(y_ticks), max(y_ticks)]``, and
        values outside are clipped to the plot area. Otherwise
        (``None``, fewer than two values, or all values equal),
        equally spaced ticks are built from the data range.
        """
        return None if self._y_ticks is None else self._y_ticks.copy()

    @y_ticks.setter
    def y_ticks(
        self,
        value: Sequence[float] | None,
    ) -> None:
        self._y_ticks = self._parse_ticks(value)
        self.update()

    @property
    def x_formatter(self) -> Callable[[float], str]:
        """Callable[[float], str]: Formatter for X tick labels."""
        return self._x_formatter

    @x_formatter.setter
    def x_formatter(
        self,
        value: Callable[[float], str],
    ) -> None:
        if not callable(value):
            raise TypeError(
                "x_formatter must be callable."
            )

        self._x_formatter = value
        self.update()

    @property
    def y_formatter(self) -> Callable[[float], str]:
        """Callable[[float], str]: Formatter for Y tick labels."""
        return self._y_formatter

    @y_formatter.setter
    def y_formatter(
        self,
        value: Callable[[float], str],
    ) -> None:
        if not callable(value):
            raise TypeError(
                "y_formatter must be callable."
            )

        self._y_formatter = value
        self.update()

    # ==================================================================
    # Explicit ranges and highlighted span
    # ==================================================================

    @staticmethod
    def _parse_range(
        value: Sequence[float] | None,
        name: str,
    ) -> tuple[float, float] | None:
        """Validate an axis range.

        Parameters
        ----------
        value : Sequence[float] or None
            ``(vmin, vmax)`` or ``None``.
        name : str
            Name used in error messages.

        Returns
        -------
        tuple of float or None
            The validated range.

        Raises
        ------
        ValueError
            If the range does not hold two finite values with
            ``vmin < vmax``.
        """
        if value is None:
            return None

        values = [float(bound) for bound in value]

        if len(values) != 2:
            raise ValueError(f"{name} must be (vmin, vmax) or None.")

        vmin, vmax = values

        if not (math.isfinite(vmin) and math.isfinite(vmax)):
            raise ValueError(f"{name} bounds must be finite.")

        if vmin >= vmax:
            raise ValueError(f"{name} must satisfy vmin < vmax.")

        return vmin, vmax

    @property
    def x_range(self) -> tuple[float, float] | None:
        """tuple of float or None: Explicit range of the X axis.

        ``None`` (default): the range comes from the explicit ticks or
        from the data. Samples outside the range are not drawn.
        """
        return self._x_range

    @x_range.setter
    def x_range(self, value: Sequence[float] | None) -> None:
        value = self._parse_range(value, "x_range")

        if value != self._x_range:
            self._x_range = value
            self.update()

    @property
    def y_range(self) -> tuple[float, float] | None:
        """tuple of float or None: Explicit range of the Y axis.

        ``None`` (default): the range comes from the explicit ticks or
        from the data. Values outside the range are clipped.
        """
        return self._y_range

    @y_range.setter
    def y_range(self, value: Sequence[float] | None) -> None:
        value = self._parse_range(value, "y_range")

        if value != self._y_range:
            self._y_range = value
            self.update()

    @property
    def highlight_range(self) -> tuple[float, float] | None:
        """tuple of float or None: Highlighted span of the X axis.

        The span is drawn as a translucent band with a border, behind
        the curves. ``None`` (default) hides it. Typical use: show the
        part of an image visible in a zoomed viewer.
        """
        return self._highlight_range

    @highlight_range.setter
    def highlight_range(self, value: Sequence[float] | None) -> None:
        value = self._parse_range(value, "highlight_range")

        if value != self._highlight_range:
            self._highlight_range = value
            self.update()

    highlight_color = _color_property(
        "highlight_color"
    )

    def plot_rect(self) -> QRect:
        """Return the plotting area in widget coordinates.

        Returns
        -------
        QRect
            Rectangle whose left / right (or top / bottom in
            ``vertical`` mode) edges correspond exactly to the minimum
            and maximum of the X axis. Invalid (empty) when the widget
            is too small.

        Notes
        -----
        The X value ``x_min`` is drawn at ``rect.left()`` (``top()`` in
        ``vertical`` mode) and ``x_max`` at ``left() + width()``
        (``top() + height()``). This lets a host align the X axis with
        another widget, for example an image viewer.
        """
        left = self._margin_left
        top = self._margin_top
        right = self.width() - self._margin_right
        bottom = self.height() - self._margin_bottom

        if right <= left or bottom <= top:
            return QRect()

        return QRect(left, top, right - left, bottom - top)

    # ==================================================================
    # Ticks and range
    # ==================================================================

    @staticmethod
    def nice_ticks(
        vmin: float,
        vmax: float,
        count: int = 5,
    ) -> list[float]:
        """Return "nice" tick positions inside a range.

        Parameters
        ----------
        vmin, vmax : float
            Range, with ``vmin < vmax``.
        count : int, default=5
            Approximate number of intervals.

        Returns
        -------
        list of float
            Multiples of a step of ``1``, ``2``, ``2.5`` or ``5`` times a
            power of ten, inside ``[vmin, vmax]``.

        Examples
        --------
        >>> QtProfilePlot.nice_ticks(0, 255)
        [0.0, 50.0, 100.0, 150.0, 200.0, 250.0]
        """
        if not (math.isfinite(vmin) and math.isfinite(vmax)) or vmax <= vmin:
            return []

        count = max(int(count), 1)

        raw = (vmax - vmin) / count
        magnitude = 10.0 ** math.floor(math.log10(raw))

        # Step whose number of intervals is the closest to ``count``
        # (the larger step on a tie).
        candidates = [
            factor * magnitude
            for factor in (10.0, 5.0, 2.5, 2.0, 1.0)
        ]

        span = vmax - vmin

        step = min(
            candidates,
            key=lambda candidate: abs(span / candidate - count),
        )

        first = math.ceil(vmin / step - 1e-9)
        last = math.floor(vmax / step + 1e-9)

        ticks = []

        for index in range(first, last + 1):
            value = index * step

            # Remove floating-point noise (0.30000000000000004).
            value = round(value, 12 - int(math.floor(math.log10(step))))

            ticks.append(0.0 if value == 0 else value)

        return ticks

    @classmethod
    def _resolve_axis(
        cls,
        ticks: list[float] | None,
        values: Sequence[float] | np.ndarray,
        intervals: int,
        explicit_range: tuple[float, float] | None = None,
        fits: Callable[[list[float]], bool] | None = None,
    ) -> tuple[list[float], float, float]:
        """Return the ticks and the range of one axis.

        Parameters
        ----------
        ticks : list of float or None
            Explicit ticks.
        values : array-like
            Data values along the axis.
        intervals : int
            Approximate number of intervals of the automatic ticks.
        explicit_range : tuple of float, optional
            Explicit ``(vmin, vmax)`` range.
        fits : callable, optional
            Returns whether automatic ticks fit in the widget (labels
            not overlapping). The number of intervals is reduced until
            it does.

        Returns
        -------
        ticks : list of float
            Sorted tick positions.
        vmin, vmax : float
            Axis range, with ``vmin < vmax``.

        Raises
        ------
        ValueError
            If automatic ticks are needed and ``intervals <= 0``.

        Notes
        -----
        - Range: ``explicit_range``, else ``[min(ticks), max(ticks)]``
          for explicit ticks with at least two distinct values, else the
          finite data range (widened by ``0.5`` on each side when
          constant, ``[0, 1]`` without finite value).
        - Ticks: the explicit ticks, else nice ticks inside the range.
        """
        explicit = None

        if ticks is not None and len(ticks) >= 2:
            ordered = sorted(ticks)

            if ordered[0] < ordered[-1]:
                explicit = ordered

        if explicit_range is not None:
            vmin, vmax = explicit_range

        elif explicit is not None:
            return explicit, explicit[0], explicit[-1]

        else:
            array = np.asarray(values, dtype=np.float64)
            finite = array[np.isfinite(array)]

            if finite.size:
                vmin = float(finite.min())
                vmax = float(finite.max())
            else:
                vmin, vmax = 0.0, 1.0

            if vmin == vmax:
                vmin -= 0.5
                vmax += 0.5

        if explicit is not None:
            return explicit, vmin, vmax

        if intervals <= 0:
            raise ValueError(
                "The number of grid intervals must be greater than zero."
            )

        built = cls.nice_ticks(vmin, vmax, intervals)

        if fits is not None:
            for count in range(intervals - 1, 0, -1):
                if fits(built):
                    break

                built = cls.nice_ticks(vmin, vmax, count)

        return built, vmin, vmax

    # ==================================================================
    # Painting
    # ==================================================================

    def paintEvent(self, event) -> None:
        """Paint the complete widget.

        Parameters
        ----------
        event : QPaintEvent
            Qt paint event.
        """
        del event

        painter = QPainter(self)

        painter.setRenderHint(
            QPainter.Antialiasing
        )

        self._paint_plot(painter)

        painter.end()

    def _paint_plot(
        self,
        painter: QPainter,
    ) -> None:
        """Paint the complete plotting area."""
        painter.fillRect(
            self.rect(),
            self._background_color,
        )

        left = self._margin_left
        top = self._margin_top

        right = (
            self.width()
            - self._margin_right
        )

        bottom = (
            self.height()
            - self._margin_bottom
        )

        if right <= left or bottom <= top:
            return

        self._frame(
            painter,
            left,
            top,
            right,
            bottom,
        )

        if self._x.size < 2 or not self._curves:
            return

        horizontal = self._orientation == self.HORIZONTAL

        x_ticks, x_min, x_max = self._resolve_axis(
            self._x_ticks,
            self._x,
            self._grid_x,
            self._x_range,
            self._labels_fit(
                self._x_formatter,
                (right - left) if horizontal else (bottom - top),
                along_width=horizontal,
            ),
        )

        if self._y_range is None and self._y_ticks is None:
            y_values = self._visible_y_values(x_min, x_max)
        else:
            y_values = np.empty(0)

        y_ticks, y_min, y_max = self._resolve_axis(
            self._y_ticks,
            y_values,
            self._grid_y,
            self._y_range,
            self._labels_fit(
                self._y_formatter,
                (bottom - top) if horizontal else (right - left),
                along_width=not horizontal,
            ),
        )

        self._grid(
            painter,
            left,
            top,
            right,
            bottom,
            x_min,
            x_max,
            y_min,
            y_max,
            x_ticks,
            y_ticks,
        )

        self._highlight(
            painter,
            left,
            top,
            right,
            bottom,
            x_min,
            x_max,
        )

        self._line(
            painter,
            left,
            top,
            right,
            bottom,
            x_min,
            x_max,
            y_min,
            y_max,
        )

        self._axes(
            painter,
            left,
            top,
            right,
            bottom,
            x_min,
            x_max,
            y_min,
            y_max,
            x_ticks,
            y_ticks,
        )

    def _labels_fit(
        self,
        formatter: Callable[[float], str],
        length: int,
        along_width: bool,
    ) -> Callable[[list[float]], bool]:
        """Return a test telling whether tick labels fit along an axis.

        Parameters
        ----------
        formatter : callable
            Label formatter of the axis.
        length : int
            Length of the axis in pixels.
        along_width : bool
            ``True`` if the axis is horizontal on screen (labels side by
            side: their width matters), ``False`` if it is vertical
            (their height matters).
        """
        metrics = QFontMetrics(self._font)

        def fits(ticks: list[float]) -> bool:
            if len(ticks) < 2:
                return True

            if along_width:
                size = max(
                    metrics.horizontalAdvance(formatter(tick))
                    for tick in ticks
                ) + 10
            else:
                size = metrics.height() + 4

            return len(ticks) * size <= length

        return fits

    # ==================================================================
    # Coordinate mapping
    # ==================================================================

    def _map_x(
        self,
        value: float,
        left: int,
        right: int,
        top: int,
        bottom: int,
        x_min: float,
        x_max: float,
    ) -> float:
        """Map an X data value to its screen coordinate.

        Parameters
        ----------
        value : float
            X data value.
        left, right, top, bottom : int
            Plot boundaries.
        x_min, x_max : float
            X data range.

        Returns
        -------
        float
            Horizontal screen coordinate in ``horizontal`` mode,
            vertical screen coordinate in ``vertical`` mode.

        Notes
        -----
        ``vertical`` mode follows the image convention: ``x_min`` at
        the top, ``x_max`` at the bottom.
        """
        if self._orientation == self.HORIZONTAL:
            return (
                left
                + (value - x_min)
                / (x_max - x_min)
                * (right - left)
            )

        return (
            top
            + (value - x_min)
            / (x_max - x_min)
            * (bottom - top)
        )

    def _map_y(
        self,
        value: float,
        left: int,
        right: int,
        top: int,
        bottom: int,
        y_min: float,
        y_max: float,
    ) -> float:
        """Map a Y data value to its screen coordinate.

        Parameters
        ----------
        value : float
            Y data value.
        left, right, top, bottom : int
            Plot boundaries.
        y_min, y_max : float
            Y data range.

        Returns
        -------
        float
            Vertical screen coordinate in ``horizontal`` mode,
            horizontal screen coordinate in ``vertical`` mode.
        """
        if self._orientation == self.HORIZONTAL:
            return (
                bottom
                - (value - y_min)
                / (y_max - y_min)
                * (bottom - top)
            )

        return (
            left
            + (value - y_min)
            / (y_max - y_min)
            * (right - left)
        )

    # ==================================================================
    # Grid
    # ==================================================================

    def _grid(
        self,
        painter: QPainter,
        left: int,
        top: int,
        right: int,
        bottom: int,
        x_min: float,
        x_max: float,
        y_min: float,
        y_max: float,
        x_ticks: Sequence[float],
        y_ticks: Sequence[float],
    ) -> None:
        """Draw the grid lines at the tick positions.

        The grid lines always match the ticks and labels.
        """
        if not self._show_grid:
            return

        painter.setPen(
            QPen(
                self._grid_color,
                self._grid_width,
            )
        )

        horizontal = self._orientation == self.HORIZONTAL

        for value in x_ticks:
            if not x_min <= value <= x_max:
                continue

            position = round(
                self._map_x(value, left, right, top, bottom, x_min, x_max)
            )

            if horizontal:
                painter.drawLine(position, top, position, bottom)
            else:
                painter.drawLine(left, position, right, position)

        for value in y_ticks:
            if not y_min <= value <= y_max:
                continue

            position = round(
                self._map_y(value, left, right, top, bottom, y_min, y_max)
            )

            if horizontal:
                painter.drawLine(left, position, right, position)
            else:
                painter.drawLine(position, top, position, bottom)

    # ==================================================================
    # Highlighted span
    # ==================================================================

    def _highlight(
        self,
        painter: QPainter,
        left: int,
        top: int,
        right: int,
        bottom: int,
        x_min: float,
        x_max: float,
    ) -> None:
        """Draw the highlighted X span as a translucent band."""
        if self._highlight_range is None or x_max <= x_min:
            return

        start = max(self._highlight_range[0], x_min)
        end = min(self._highlight_range[1], x_max)

        if end <= start:
            return

        a = self._map_x(start, left, right, top, bottom, x_min, x_max)
        b = self._map_x(end, left, right, top, bottom, x_min, x_max)

        if self._orientation == self.HORIZONTAL:
            rect = QRectF(a, top, b - a, bottom - top)
        else:
            rect = QRectF(left, a, right - left, b - a)

        fill = QColor(self._highlight_color)
        fill.setAlpha(45)

        border = QColor(self._highlight_color)
        border.setAlpha(200)

        painter.save()
        painter.setPen(QPen(border, 1))
        painter.setBrush(fill)
        painter.drawRect(rect)
        painter.restore()

    # ==================================================================
    # Profile line
    # ==================================================================

    def _visible_slice(
        self,
        x_min: float,
        x_max: float,
    ) -> slice:
        """Return the samples to draw for an X range.

        One extra sample is kept on each side so that the line reaches
        the plot borders. All samples are kept when ``x`` is not
        strictly increasing.
        """
        if not self._x_sorted:
            return slice(None)

        start = int(np.searchsorted(self._x, x_min, side="left")) - 1
        stop = int(np.searchsorted(self._x, x_max, side="right")) + 1

        return slice(max(start, 0), min(stop, self._x.size))

    def _visible_y_values(
        self,
        x_min: float,
        x_max: float,
    ) -> np.ndarray:
        """Return the Y values of every curve inside ``[x_min, x_max]``.

        Used for the automatic Y range, so that it follows the visible
        part of the curves when ``x_range`` is set.
        """
        if not self._curves:
            return np.empty(0)

        if self._x_sorted:
            start = int(np.searchsorted(self._x, x_min, side="left"))
            stop = int(np.searchsorted(self._x, x_max, side="right"))
            window = slice(start, stop)
        else:
            window = (self._x >= x_min) & (self._x <= x_max)

        return np.concatenate(
            [values[window] for values, _ in self._curves]
        )

    @staticmethod
    def _reduce_per_pixel(
        x: np.ndarray,
        y: np.ndarray,
        x_min: float,
        x_max: float,
        pixels: int,
    ) -> tuple[np.ndarray, np.ndarray]:
        """Reduce a dense curve to a min / max pair per pixel column.

        Parameters
        ----------
        x, y : numpy.ndarray
            Samples, ``x`` strictly increasing.
        x_min, x_max : float
            X axis range.
        pixels : int
            Number of pixel columns along the X axis.

        Returns
        -------
        x, y : numpy.ndarray
            Reduced samples (two per non-empty column). Columns without
            finite value give ``NaN`` and break the line.
        """
        columns = np.floor(
            (x - x_min) / (x_max - x_min) * pixels
        ).astype(np.int64)

        starts = np.flatnonzero(
            np.r_[True, columns[1:] != columns[:-1]]
        )

        with np.errstate(invalid="ignore"):
            lows = np.fmin.reduceat(y, starts)
            highs = np.fmax.reduceat(y, starts)

        # x of the column: mean of its first and last samples.
        ends = np.r_[starts[1:], x.size] - 1
        centers = 0.5 * (x[starts] + x[ends])

        reduced_x = np.repeat(centers, 2)
        reduced_y = np.column_stack((lows, highs)).ravel()

        return reduced_x, reduced_y

    def _line(
        self,
        painter: QPainter,
        left: int,
        top: int,
        right: int,
        bottom: int,
        x_min: float,
        x_max: float,
        y_min: float,
        y_max: float,
    ) -> None:
        """Draw every curve.

        Parameters
        ----------
        painter : QPainter
            Painter used for rendering.
        left, top, right, bottom : int
            Plot boundaries.
        x_min, x_max : float
            X axis range.
        y_min, y_max : float
            Y axis range.

        Notes
        -----
        The lines are clipped to the plot area, so values outside the Y
        range do not overflow on the labels. Non-finite samples break
        the line. Only the samples inside the X range are drawn, and
        dense curves are reduced to a min / max pair per pixel column.
        """
        if x_max <= x_min or y_max <= y_min:
            return

        painter.save()

        painter.setClipRect(
            left,
            top,
            right - left,
            bottom - top,
        )

        horizontal = self._orientation == self.HORIZONTAL

        pixels = (right - left) if horizontal else (bottom - top)

        window = self._visible_slice(x_min, x_max)
        x_visible = self._x[window]

        for values, color in self._curves:
            x_values = x_visible
            y_values = values[window]

            if self._x_sorted and x_values.size > 4 * pixels > 0:
                x_values, y_values = self._reduce_per_pixel(
                    x_values,
                    y_values,
                    x_min,
                    x_max,
                    pixels,
                )

            along_x = self._map_x(
                x_values, left, right, top, bottom, x_min, x_max
            )
            along_y = self._map_y(
                y_values, left, right, top, bottom, y_min, y_max
            )

            # Keep the coordinates in a range Qt handles safely.
            along_x = np.clip(along_x, -1e6, 1e6)
            along_y = np.clip(along_y, -1e6, 1e6)

            if horizontal:
                screen_x, screen_y = along_x, along_y
            else:
                screen_x, screen_y = along_y, along_x

            painter.setPen(
                QPen(
                    self._line_color if color is None else color,
                    self._line_width,
                )
            )

            finite = np.isfinite(screen_x) & np.isfinite(screen_y)

            # Runs of consecutive finite samples.
            edges = np.flatnonzero(
                np.diff(np.r_[0, finite.astype(np.int8), 0])
            )

            # Independent segments: Qt strokes a wide self-intersecting
            # polyline (noisy profile) orders of magnitude slower.
            segments: list[QLineF] = []

            for start, stop in zip(edges[0::2], edges[1::2]):
                if stop - start < 2:
                    continue

                xs = screen_x[start:stop].tolist()
                ys = screen_y[start:stop].tolist()

                segments.extend(
                    QLineF(x0, y0, x1, y1)
                    for x0, y0, x1, y1 in zip(xs, ys, xs[1:], ys[1:])
                )

            if segments:
                painter.drawLines(segments)

        painter.restore()

    # ==================================================================
    # Axes
    # ==================================================================

    def _axes(
        self,
        painter: QPainter,
        left: int,
        top: int,
        right: int,
        bottom: int,
        x_min: float,
        x_max: float,
        y_min: float,
        y_max: float,
        x_ticks: Sequence[float],
        y_ticks: Sequence[float],
    ) -> None:
        """Draw axes, ticks, labels and titles.

        ``horizontal`` mode
            X axis is at the bottom.
            Y axis is at the left.

        ``vertical`` mode
            X axis is at the right.
            Y axis is at the bottom.
        """
        painter.setFont(self._font)

        if self._show_axes:
            painter.setPen(
                QPen(
                    self._axis_color,
                    self._axis_width,
                )
            )

            if self._orientation == self.HORIZONTAL:
                # X axis: bottom
                painter.drawLine(
                    left,
                    bottom,
                    right,
                    bottom,
                )

                # Y axis: left
                painter.drawLine(
                    left,
                    top,
                    left,
                    bottom,
                )

            else:
                # X axis: right
                painter.drawLine(
                    right,
                    top,
                    right,
                    bottom,
                )

                # Y axis: bottom
                painter.drawLine(
                    left,
                    bottom,
                    right,
                    bottom,
                )

        if self._show_ticks:
            self._ticks_x(
                painter,
                left,
                top,
                right,
                bottom,
                x_min,
                x_max,
                x_ticks,
            )

            self._ticks_y(
                painter,
                left,
                top,
                right,
                bottom,
                y_min,
                y_max,
                y_ticks,
            )

        if self._show_labels:
            self._labels_x(
                painter,
                left,
                top,
                right,
                bottom,
                x_min,
                x_max,
                x_ticks,
            )

            self._labels_y(
                painter,
                left,
                top,
                right,
                bottom,
                y_min,
                y_max,
                y_ticks,
            )

        self._titles(
            painter,
            left,
            top,
            right,
            bottom,
        )

    # ==================================================================
    # X ticks
    # ==================================================================

    def _ticks_x(
        self,
        painter: QPainter,
        left: int,
        top: int,
        right: int,
        bottom: int,
        x_min: float,
        x_max: float,
        ticks: Sequence[float],
    ) -> None:
        """Draw ticks associated with the X data axis.

        In ``horizontal`` mode, X ticks are displayed at the bottom.

        In ``vertical`` mode, X ticks are displayed on the right.
        """
        if x_max <= x_min:
            return

        painter.setPen(
            QPen(
                self._axis_color,
                self._tick_width,
            )
        )

        for value in ticks:
            if not x_min <= value <= x_max:
                continue

            position = round(
                self._map_x(value, left, right, top, bottom, x_min, x_max)
            )

            if self._orientation == self.HORIZONTAL:
                painter.drawLine(
                    position,
                    bottom,
                    position,
                    bottom + self._tick_length,
                )

            else:
                painter.drawLine(
                    right,
                    position,
                    right + self._tick_length,
                    position,
                )

    # ==================================================================
    # Y ticks
    # ==================================================================

    def _ticks_y(
        self,
        painter: QPainter,
        left: int,
        top: int,
        right: int,
        bottom: int,
        y_min: float,
        y_max: float,
        ticks: Sequence[float],
    ) -> None:
        """Draw ticks associated with the Y data axis.

        In ``horizontal`` mode, Y ticks are displayed on the left.

        In ``vertical`` mode, Y ticks are displayed at the bottom.
        """
        if y_max <= y_min:
            return

        painter.setPen(
            QPen(
                self._axis_color,
                self._tick_width,
            )
        )

        for value in ticks:
            if not y_min <= value <= y_max:
                continue

            position = round(
                self._map_y(value, left, right, top, bottom, y_min, y_max)
            )

            if self._orientation == self.HORIZONTAL:
                painter.drawLine(
                    left - self._tick_length,
                    position,
                    left,
                    position,
                )

            else:
                painter.drawLine(
                    position,
                    bottom,
                    position,
                    bottom + self._tick_length,
                )

    # ==================================================================
    # X labels
    # ==================================================================

    def _labels_x(
        self,
        painter: QPainter,
        left: int,
        top: int,
        right: int,
        bottom: int,
        x_min: float,
        x_max: float,
        ticks: Sequence[float],
    ) -> None:
        """Draw labels associated with the X data axis.

        In ``horizontal`` mode, labels are displayed below the plot.

        In ``vertical`` mode, labels are displayed to the right of the
        plot, ``x_min`` at the top and ``x_max`` at the bottom.
        """
        if x_max <= x_min:
            return

        painter.setPen(self._text_color)

        metrics = painter.fontMetrics()

        for value in ticks:
            if not x_min <= value <= x_max:
                continue

            label = self._x_formatter(value)

            position = self._map_x(
                value, left, right, top, bottom, x_min, x_max
            )

            if self._orientation == self.HORIZONTAL:
                width = metrics.horizontalAdvance(label)

                painter.drawText(
                    round(position - width / 2),
                    round(
                        bottom
                        + self._tick_length
                        + metrics.ascent()
                        + 4
                    ),
                    label,
                )

            else:
                baseline = (
                    position
                    + (
                        metrics.ascent()
                        - metrics.descent()
                    ) / 2
                )

                painter.drawText(
                    round(
                        right
                        + self._tick_length
                        + 6
                    ),
                    round(baseline),
                    label,
                )

    # ==================================================================
    # Y labels
    # ==================================================================

    def _labels_y(
        self,
        painter: QPainter,
        left: int,
        top: int,
        right: int,
        bottom: int,
        y_min: float,
        y_max: float,
        ticks: Sequence[float],
    ) -> None:
        """Draw labels associated with the Y data axis.

        In ``horizontal`` mode, labels are displayed to the left.

        In ``vertical`` mode, labels are displayed below the plot.
        """
        if y_max <= y_min:
            return

        painter.setPen(self._text_color)

        metrics = painter.fontMetrics()

        for value in ticks:
            if not y_min <= value <= y_max:
                continue

            label = self._y_formatter(value)

            width = metrics.horizontalAdvance(label)

            position = self._map_y(
                value, left, right, top, bottom, y_min, y_max
            )

            if self._orientation == self.HORIZONTAL:
                baseline = (
                    position
                    + (
                        metrics.ascent()
                        - metrics.descent()
                    ) / 2
                )

                painter.drawText(
                    round(
                        left
                        - self._tick_length
                        - width
                        - 6
                    ),
                    round(baseline),
                    label,
                )

            else:
                painter.drawText(
                    round(position - width / 2),
                    round(
                        bottom
                        + self._tick_length
                        + metrics.ascent()
                        + 4
                    ),
                    label,
                )

    # ==================================================================
    # Titles
    # ==================================================================

    def _titles(
        self,
        painter: QPainter,
        left: int,
        top: int,
        right: int,
        bottom: int,
    ) -> None:
        """Draw X and Y axis titles.

        ``horizontal`` mode
            * X title: centered below the plot.
            * Y title: horizontal, centered above the Y axis.

        ``vertical`` mode
            * X title: vertical, rotated 90 degrees, to the right
              of the plot.
            * Y title: horizontal, centered below the plot.
        """
        painter.setPen(self._text_color)

        metrics = painter.fontMetrics()

        if self._orientation == self.HORIZONTAL:

            # ----------------------------------------------------------
            # X title: centered below the plot
            # ----------------------------------------------------------

            if self._x_title:
                width = metrics.horizontalAdvance(
                    self._x_title
                )

                painter.drawText(
                    round(
                        (left + right - width) / 2
                    ),
                    round(
                        bottom
                        + self._tick_length
                        + metrics.height()
                        + 14
                    ),
                    self._x_title,
                )

            # ----------------------------------------------------------
            # Y title: centered above the Y axis (located at ``left``)
            # ----------------------------------------------------------

            if self._y_title:
                width = metrics.horizontalAdvance(
                    self._y_title
                )

                painter.drawText(
                    round(left - width / 2),
                    round(top - 8),
                    self._y_title,
                )

        else:

            # ----------------------------------------------------------
            # X title: rotated, to the right of the plot
            # ----------------------------------------------------------

            if self._x_title:
                painter.save()

                painter.translate(
                    right
                    + self._tick_length
                    + metrics.height()
                    + 12,
                    (top + bottom) / 2,
                )

                painter.rotate(-90)

                width = metrics.horizontalAdvance(
                    self._x_title
                )

                painter.drawText(
                    round(-width / 2),
                    round(metrics.ascent() / 2),
                    self._x_title,
                )

                painter.restore()

            # ----------------------------------------------------------
            # Y title: centered below the plot
            # ----------------------------------------------------------

            if self._y_title:
                width = metrics.horizontalAdvance(
                    self._y_title
                )

                painter.drawText(
                    round(
                        (left + right - width) / 2
                    ),
                    round(
                        bottom
                        + self._tick_length
                        + metrics.height()
                        + 14
                    ),
                    self._y_title,
                )

    # ==================================================================
    # Frame
    # ==================================================================

    def _frame(
        self,
        painter: QPainter,
        left: int,
        top: int,
        right: int,
        bottom: int,
    ) -> None:
        """Draw the border around the plotting area.

        Parameters
        ----------
        painter : QPainter
            Painter used for rendering.
        left, top, right, bottom : int
            Plot boundaries.
        """
        painter.setBrush(Qt.NoBrush)

        painter.setPen(
            QPen(
                self._border_color,
                self._border_width,
            )
        )

        painter.drawRect(
            left,
            top,
            right - left,
            bottom - top,
        )
