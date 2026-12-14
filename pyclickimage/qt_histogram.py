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
from typing import Callable, Optional, Sequence

import numpy as np

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QFont, QPainter, QPen, QPolygonF
from PyQt5.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .qt_profile_plot import QtProfilePlot


class _Series:
    """One histogram series: absolute counts, name and color.

    ``color=None`` means a single series drawn as bars with the bar
    colors of the widget.
    """

    __slots__ = ("name", "counts", "color")

    def __init__(
        self,
        name: str,
        counts: np.ndarray,
        color: Optional[QColor],
    ) -> None:
        self.name = name
        self.counts = counts
        self.color = color


class QtHistogram(QWidget):
    """Histogram widget with cumulative, percentage and log displays.

    The widget displays one or several histograms sharing the same bin
    edges:

    * a single series (:meth:`set_bins`, :meth:`set_data`) is drawn as
      bars;
    * several series (:meth:`set_series`), for example the R, G and B
      channels of a color image, are drawn as colored step lines.

    Three display options, controlled by checkboxes below the plot, can
    be combined:

    * *Cumulative*: running sum of the counts;
    * *Percentage*: counts divided by the total of the series;
    * *Log scale*: logarithmic Y axis, so that a dominant bin (uniform
      background, saturated pixels) does not flatten the rest.

    The stored counts are always absolute: display options are applied
    only while painting.

    Hovering the plot shows the bin under the cursor and its value for
    every series (the cumulative value in *Cumulative* mode, which gives
    a percentile directly).

    Parameters
    ----------
    data : Sequence[float], optional
        Raw samples, see :meth:`set_data`.
    bins : Sequence[float], optional
        Precomputed counts, see :meth:`set_bins`.
    edges : Sequence[float], optional
        Bin edges associated with ``bins``.
    parent : QWidget, optional
        Parent Qt widget.

    Examples
    --------
    >>> histogram = QtHistogram(data=[1, 2, 2, 3, 3, 3])
    >>> histogram.cumulative = True
    >>> histogram.log_scale = True
    >>> histogram.set_series(
    ...     [0, 1, 2],
    ...     [("R", [4, 1], QColor("red")), ("G", [2, 3], QColor("green"))],
    ... )
    """

    def __init__(
        self,
        data: Sequence[float] | None = None,
        bins: Sequence[float] | None = None,
        edges: Sequence[float] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)

        # Data: common edges and the series drawn against them.
        self._edges = np.empty(0)
        self._series: list[_Series] = []

        # Default number of bins of set_data.
        self._bin_count = 10

        # Display options.
        self._cumulative = False
        self._percentage = False
        self._log_scale = False

        # Plot margins (left / top / right / bottom), in pixels.
        self._margin_left = 76
        self._margin_top = 36
        self._margin_right = 32
        self._margin_bottom = 52
        self._content_margins = (12, 8, 12, 10)

        # Colors (restyled by theme.style_plot_widget).
        palette = self.palette()
        self._background_color = palette.base().color()
        self._border_color = palette.mid().color()
        self._bar_color = palette.highlight().color()
        self._bar_border_color = palette.highlight().color()
        self._grid_color = QColor(210, 210, 210)
        self._axis_color = QColor(80, 80, 80)
        self._text_color = QColor(80, 80, 80)
        self._coordinate_background_color = QColor(255, 255, 255, 220)

        self._font = QFont()
        self._font.setPointSize(8)

        # Axis configuration.
        self._grid_x = 5
        self._grid_y = 5
        self._tick_length = 4
        self._show_grid = True
        self._show_axes = True
        self._show_ticks = True
        self._show_labels = True
        self._x_title = ""
        self._x_ticks: Optional[list[float]] = None
        self._x_formatter: Callable[[float], str] = lambda value: f"{value:g}"

        # Mouse position in widget coordinates, or None.
        self._mouse: Optional[QPointF] = None

        self._build_mode_controls()

        self.setMouseTracking(True)
        self.setMinimumSize(120, 80)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        if bins is not None:
            self.set_bins(bins, edges)
        elif data is not None:
            self.set_data(data)

    # ==================================================================
    # Display options
    # ==================================================================

    def _build_mode_controls(self) -> None:
        """Create the display checkboxes below the plot."""
        self._cumulative_checkbox = QCheckBox("Cumulative", self)
        self._percentage_checkbox = QCheckBox("Percentage", self)
        self._log_checkbox = QCheckBox("Log scale", self)

        self._cumulative_checkbox.toggled.connect(self.set_cumulative)
        self._percentage_checkbox.toggled.connect(self.set_percentage)
        self._log_checkbox.toggled.connect(self.set_log_scale)

        controls = QHBoxLayout()
        controls.setContentsMargins(0, 0, 0, 0)
        controls.setSpacing(12)
        controls.addWidget(self._cumulative_checkbox)
        controls.addWidget(self._percentage_checkbox)
        controls.addWidget(self._log_checkbox)
        controls.addStretch()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(*self._content_margins)
        layout.setSpacing(2)
        layout.addStretch(1)
        layout.addLayout(controls)

    def _set_option(
        self,
        name: str,
        checkbox: QCheckBox,
        value: bool,
    ) -> None:
        """Set a boolean display option and keep its checkbox in sync."""
        value = bool(value)

        if getattr(self, name) == value:
            return

        setattr(self, name, value)
        checkbox.setChecked(value)
        self.update()

    @property
    def cumulative(self) -> bool:
        """bool: Whether cumulative values are displayed."""
        return self._cumulative

    @cumulative.setter
    def cumulative(self, value: bool) -> None:
        self.set_cumulative(value)

    def set_cumulative(self, value: bool) -> None:
        """Enable or disable the cumulative display."""
        self._set_option("_cumulative", self._cumulative_checkbox, value)

    @property
    def percentage(self) -> bool:
        """bool: Whether values are displayed as percentages."""
        return self._percentage

    @percentage.setter
    def percentage(self, value: bool) -> None:
        self.set_percentage(value)

    def set_percentage(self, value: bool) -> None:
        """Enable or disable the percentage display.

        Each series is divided by its own total, so a cumulative
        percentage ends at 100.
        """
        self._set_option("_percentage", self._percentage_checkbox, value)

    @property
    def log_scale(self) -> bool:
        """bool: Whether the Y axis is logarithmic."""
        return self._log_scale

    @log_scale.setter
    def log_scale(self, value: bool) -> None:
        self.set_log_scale(value)

    def set_log_scale(self, value: bool) -> None:
        """Enable or disable the logarithmic Y axis.

        Empty bins are drawn on the bottom of the plot.
        """
        self._set_option("_log_scale", self._log_checkbox, value)

    # ==================================================================
    # Data
    # ==================================================================

    @property
    def bins(self) -> list[float]:
        """list[float]: Copy of the counts of the first series."""
        return self._series[0].counts.tolist() if self._series else []

    @property
    def edges(self) -> list[float]:
        """list[float]: Copy of the bin edges."""
        return self._edges.tolist()

    @property
    def bin_count(self) -> int:
        """int: Default number of bins used by :meth:`set_data`."""
        return self._bin_count

    @bin_count.setter
    def bin_count(self, value: int) -> None:
        value = int(value)

        if value <= 0:
            raise ValueError("bin_count must be greater than zero.")

        self._bin_count = value

    def set_data(
        self,
        data: Sequence[float],
        bins: int | Sequence[float] | None = None,
    ) -> None:
        """Build a single histogram from raw samples.

        Parameters
        ----------
        data : Sequence[float]
            Raw samples. Non-finite values are ignored.
        bins : int or Sequence[float], optional
            Number of equally spaced bins between the minimum and the
            maximum of the data (default :attr:`bin_count`), or explicit
            edges. The last edge is inclusive.

        Raises
        ------
        ValueError
            If the number of bins is not positive or the edges are
            invalid.
        """
        values = np.asarray(data, dtype=np.float64).ravel()
        values = values[np.isfinite(values)]

        if values.size == 0:
            self.clear()
            return

        if bins is None or isinstance(bins, (int, np.integer)):
            count = self._bin_count if bins is None else int(bins)

            if count <= 0:
                raise ValueError("bins must be greater than zero.")

            vmin, vmax = values.min(), values.max()

            if vmin == vmax:
                vmin, vmax = vmin - 0.5, vmax + 0.5

            edges = np.linspace(vmin, vmax, count + 1)
        else:
            edges = self._validate_edges(bins)

        counts, _ = np.histogram(values, bins=edges)
        self.set_bins(counts, edges)

    def set_bins(
        self,
        bins: Sequence[float],
        edges: Sequence[float] | None = None,
    ) -> None:
        """Set a single precomputed histogram, drawn as bars.

        Parameters
        ----------
        bins : Sequence[float]
            Non-negative counts.
        edges : Sequence[float], optional
            ``len(bins) + 1`` strictly increasing edges. Defaults to
            ``0, 1, ..., len(bins)``.

        Raises
        ------
        ValueError
            If a count is negative or the edges are invalid.
        """
        if edges is None:
            edges = np.arange(len(bins) + 1, dtype=np.float64)

        self.set_series(edges, [("", bins, None)])

    def set_series(
        self,
        edges: Sequence[float],
        series: Sequence[tuple[str, Sequence[float], Optional[QColor]]],
    ) -> None:
        """Set several histograms sharing the same edges.

        Parameters
        ----------
        edges : Sequence[float]
            Strictly increasing bin edges.
        series : Sequence of tuple
            ``(name, counts, color)`` per histogram, drawn in order.
            ``counts`` must hold ``len(edges) - 1`` non-negative values.
            A single series with ``color=None`` is drawn as bars;
            otherwise each series is a step line of its color and the
            names are shown in a legend.

        Raises
        ------
        ValueError
            If the edges are invalid, or a series has a wrong length or
            negative counts.
        """
        edges = self._validate_edges(edges)

        parsed = []

        for name, counts, color in series:
            counts = np.asarray(counts, dtype=np.float64).ravel()

            if counts.size != edges.size - 1:
                raise ValueError("edges must contain len(bins) + 1 values.")

            if np.any(counts < 0):
                raise ValueError("Histogram values must be non-negative.")

            parsed.append(
                _Series(
                    str(name),
                    counts,
                    None if color is None else QColor(color),
                )
            )

        self._edges = edges
        self._series = parsed

        self.update()

    def clear(self) -> None:
        """Remove the data. Display options and appearance are kept."""
        self._edges = np.empty(0)
        self._series = []
        self.update()

    @staticmethod
    def _validate_edges(edges: Sequence[float]) -> np.ndarray:
        """Return the edges as an array, checking them.

        Raises
        ------
        ValueError
            If there are fewer than two edges, or they are not finite
            and strictly increasing.
        """
        edges = np.asarray(edges, dtype=np.float64).ravel()

        if edges.size < 2:
            raise ValueError("Bin edges must contain at least two values.")

        if not np.all(np.isfinite(edges)) or np.any(np.diff(edges) <= 0):
            raise ValueError(
                "Bin edges must be finite and strictly increasing."
            )

        return edges

    # ==================================================================
    # Appearance
    # ==================================================================

    def _bool_property(name: str, doc: str):
        """Create a boolean property that repaints the widget."""

        def getter(self) -> bool:
            return getattr(self, name)

        def setter(self, value: bool) -> None:
            setattr(self, name, bool(value))
            self.update()

        return property(getter, setter, doc=doc)

    show_grid = _bool_property("_show_grid", "bool: Show the grid.")
    show_axes = _bool_property("_show_axes", "bool: Show the axes.")
    show_ticks = _bool_property("_show_ticks", "bool: Show tick marks.")
    show_labels = _bool_property("_show_labels", "bool: Show tick labels.")

    @property
    def x_title(self) -> str:
        """str: Title of the X axis."""
        return self._x_title

    @x_title.setter
    def x_title(self, value: str) -> None:
        self._x_title = str(value)
        self.update()

    @property
    def x_ticks(self) -> Optional[list[float]]:
        """list of float or None: Explicit X ticks (``None``: automatic)."""
        return self._x_ticks

    @x_ticks.setter
    def x_ticks(self, value: Optional[Sequence[float]]) -> None:
        self._x_ticks = None if value is None else [float(v) for v in value]
        self.update()

    @property
    def x_formatter(self) -> Callable[[float], str]:
        """Callable[[float], str]: Formatter of the X tick labels."""
        return self._x_formatter

    @x_formatter.setter
    def x_formatter(self, value: Callable[[float], str]) -> None:
        if not callable(value):
            raise TypeError("x_formatter must be callable.")

        self._x_formatter = value
        self.update()

    # ==================================================================
    # Displayed values and scales
    # ==================================================================

    def _display_values(self, series: _Series) -> np.ndarray:
        """Return the counts of a series transformed by the options.

        The cumulative sum is applied first, then the division by the
        total, so a cumulative percentage ends at 100.
        """
        values = series.counts

        if self._cumulative:
            values = np.cumsum(values)

        if self._percentage:
            total = series.counts.sum()
            values = values / total * 100.0 if total > 0 else 0.0 * values

        return values

    def _y_scale(
        self,
        displayed: list[np.ndarray],
    ) -> tuple[float, float, list[float]]:
        """Return the Y range and ticks for the displayed values.

        Returns
        -------
        y_min, y_max : float
            Y range. In log scale these are powers of ten.
        ticks : list of float
            Tick positions.
        """
        values = np.concatenate(displayed)
        top = float(values.max()) if values.size else 0.0

        if not self._log_scale:
            y_max = top * 1.05 if top > 0 else 1.0
            return 0.0, y_max, QtProfilePlot.nice_ticks(0.0, y_max, self._grid_y)

        positive = values[values > 0]

        if positive.size == 0:
            return 1.0, 10.0, [1.0, 10.0]

        low = math.floor(math.log10(positive.min()))
        high = max(math.ceil(math.log10(top)), low + 1)

        # At most about ``grid_y`` labelled decades.
        step = max(1, math.ceil((high - low) / self._grid_y))
        ticks = [10.0 ** exponent for exponent in range(low, high + 1, step)]

        return 10.0 ** low, 10.0 ** high, ticks

    def _y_to_pixel(
        self,
        values: np.ndarray,
        y_min: float,
        y_max: float,
        top: int,
        bottom: int,
    ) -> np.ndarray:
        """Map Y values to vertical pixel positions.

        In log scale, values below ``y_min`` (empty bins) are drawn on
        the bottom of the plot.
        """
        values = np.asarray(values, dtype=np.float64)

        if self._log_scale:
            ratio = (
                np.log10(np.maximum(values, y_min)) - math.log10(y_min)
            ) / (math.log10(y_max) - math.log10(y_min))
        else:
            ratio = values / y_max

        return bottom - np.clip(ratio, 0.0, 1.0) * (bottom - top)

    def _x_to_pixel(
        self,
        values: np.ndarray,
        left: int,
        right: int,
    ) -> np.ndarray:
        """Map X values (bin edges) to horizontal pixel positions."""
        x_min, x_max = self._edges[0], self._edges[-1]

        return left + (np.asarray(values) - x_min) / (x_max - x_min) * (
            right - left
        )

    def _y_label(self, value: float) -> str:
        """Format a Y tick label."""
        if self._log_scale:
            return f"{value:g}"

        if self._percentage:
            return f"{value:.1f}"

        return f"{value:,.0f}".replace(",", " ")

    def _y_title(self) -> str:
        """Return the Y axis title for the current options."""
        title = "Cumulative count" if self._cumulative else "Count"
        return title + (" [%]" if self._percentage else "")

    # ==================================================================
    # Painting
    # ==================================================================

    def _plot_area(self) -> tuple[int, int, int, int]:
        """Return ``(left, top, right, bottom)`` of the plotting area.

        The plot ends ``margin_bottom`` pixels above the checkbox row.
        """
        controls_top = self._cumulative_checkbox.geometry().top()

        if controls_top <= 0:
            controls_top = (
                self.height()
                - self._content_margins[3]
                - self._cumulative_checkbox.sizeHint().height()
            )

        return (
            self._margin_left,
            self._margin_top,
            self.width() - self._margin_right,
            controls_top - self._margin_bottom,
        )

    def paintEvent(self, event) -> None:
        """Paint the grid, the histograms, the axes and the hover box."""
        del event

        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setFont(self._font)
        painter.fillRect(self.rect(), self._background_color)

        left, top, right, bottom = self._plot_area()

        if right > left and bottom > top and self._series:
            displayed = [self._display_values(s) for s in self._series]
            y_min, y_max, y_ticks = self._y_scale(displayed)
            x_ticks = self._x_ticks or QtProfilePlot.nice_ticks(
                self._edges[0], self._edges[-1], self._grid_x
            )

            def y_pixel(values):
                return self._y_to_pixel(values, y_min, y_max, top, bottom)

            self._draw_grid(
                painter, left, top, right, bottom, x_ticks, y_ticks, y_pixel
            )
            self._draw_series(painter, left, right, bottom, displayed, y_pixel)
            self._draw_axes(
                painter, left, top, right, bottom, x_ticks, y_ticks, y_pixel
            )
            self._draw_legend(painter, right, top)
            self._draw_hover(painter, left, top, right, bottom, displayed)

        if right > left and bottom > top:
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(self._border_color, 1))
            painter.drawRect(left, top, right - left, bottom - top)

        painter.end()

    def _draw_grid(
        self,
        painter: QPainter,
        left: int,
        top: int,
        right: int,
        bottom: int,
        x_ticks: Sequence[float],
        y_ticks: Sequence[float],
        y_pixel: Callable[[np.ndarray], np.ndarray],
    ) -> None:
        """Draw the grid lines at the tick positions."""
        if not self._show_grid:
            return

        painter.setPen(QPen(self._grid_color, 1))

        for x in self._x_to_pixel(x_ticks, left, right):
            if left <= x <= right:
                painter.drawLine(QPointF(x, top), QPointF(x, bottom))

        for y in y_pixel(y_ticks):
            painter.drawLine(QPointF(left, y), QPointF(right, y))

    def _draw_series(
        self,
        painter: QPainter,
        left: int,
        right: int,
        bottom: int,
        displayed: list[np.ndarray],
        y_pixel: Callable[[np.ndarray], np.ndarray],
    ) -> None:
        """Draw the bars (single series) or the step lines."""
        x = self._x_to_pixel(self._edges, left, right)

        if len(self._series) == 1 and self._series[0].color is None:
            heights = y_pixel(displayed[0])

            painter.setBrush(self._bar_color)
            painter.setPen(QPen(self._bar_border_color, 1))
            painter.drawRects(
                [
                    QRectF(x0, y, max(x1 - x0, 1.0), bottom - y)
                    for x0, x1, y in zip(
                        x[:-1].tolist(), x[1:].tolist(), heights.tolist()
                    )
                ]
            )
            return

        for series, values in zip(self._series, displayed):
            y = y_pixel(values).tolist()

            # Step line: horizontal segment over each bin, vertical
            # segment between bins.
            points = [QPointF(x[0], bottom)]

            for x0, x1, height in zip(x[:-1].tolist(), x[1:].tolist(), y):
                points.append(QPointF(x0, height))
                points.append(QPointF(x1, height))

            points.append(QPointF(x[-1], bottom))

            color = series.color or self._bar_border_color
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(color, 1.5))
            painter.drawPolyline(QPolygonF(points))

    def _draw_axes(
        self,
        painter: QPainter,
        left: int,
        top: int,
        right: int,
        bottom: int,
        x_ticks: Sequence[float],
        y_ticks: Sequence[float],
        y_pixel: Callable[[np.ndarray], np.ndarray],
    ) -> None:
        """Draw the axes, the tick marks, the labels and the titles."""
        metrics = painter.fontMetrics()
        tick = self._tick_length

        painter.setPen(QPen(self._axis_color, 1))

        if self._show_axes:
            painter.drawLine(left, bottom, right, bottom)
            painter.drawLine(left, top, left, bottom)

        x_positions = self._x_to_pixel(x_ticks, left, right).tolist()
        y_positions = y_pixel(y_ticks).tolist()

        for value, x in zip(x_ticks, x_positions):
            if not left - 0.5 <= x <= right + 0.5:
                continue

            if self._show_ticks:
                painter.setPen(QPen(self._axis_color, 1))
                painter.drawLine(QPointF(x, bottom), QPointF(x, bottom + tick))

            if self._show_labels:
                label = self._x_formatter(value)
                painter.setPen(self._text_color)
                painter.drawText(
                    QPointF(
                        x - metrics.horizontalAdvance(label) / 2,
                        bottom + tick + metrics.ascent() + 4,
                    ),
                    label,
                )

        for value, y in zip(y_ticks, y_positions):
            if self._show_ticks:
                painter.setPen(QPen(self._axis_color, 1))
                painter.drawLine(QPointF(left - tick, y), QPointF(left, y))

            if self._show_labels:
                label = self._y_label(value)
                painter.setPen(self._text_color)
                painter.drawText(
                    QPointF(
                        left - tick - 6 - metrics.horizontalAdvance(label),
                        y + (metrics.ascent() - metrics.descent()) / 2,
                    ),
                    label,
                )

        painter.setPen(self._text_color)

        if self._x_title:
            painter.drawText(
                QPointF(
                    (left + right - metrics.horizontalAdvance(self._x_title))
                    / 2,
                    bottom + tick + metrics.height() + 14,
                ),
                self._x_title,
            )

        y_title = self._y_title()
        painter.drawText(
            QPointF(
                max(
                    self._content_margins[0],
                    left - metrics.horizontalAdvance(y_title) // 2,
                ),
                top - metrics.descent() - 10,
            ),
            y_title,
        )

    def _draw_legend(
        self,
        painter: QPainter,
        right: int,
        top: int,
    ) -> None:
        """Draw the series names above the top-right corner of the plot.

        Only drawn when the series have colors (several channels).
        """
        named = [s for s in self._series if s.color is not None and s.name]

        if not named:
            return

        metrics = painter.fontMetrics()
        x = float(right)
        baseline = top - metrics.descent() - 10

        for series in reversed(named):
            x -= metrics.horizontalAdvance(series.name) + 4
            painter.setPen(self._text_color)
            painter.drawText(QPointF(x, baseline), series.name)

            x -= 14
            painter.setPen(QPen(series.color, 2.5))
            middle = baseline - metrics.ascent() / 2 + 1
            painter.drawLine(QPointF(x, middle), QPointF(x + 10, middle))

            x -= 8

    # ==================================================================
    # Hover information
    # ==================================================================

    def _bin_label(self, index: int) -> str:
        """Describe a bin, or the values up to it in cumulative mode.

        Integer-aligned bins (edges at half-integers) are described by
        their integer values, other bins by ``[a, b[``.
        """
        start, end = self._edges[index], self._edges[index + 1]
        integer = np.allclose(self._edges - 0.5, np.round(self._edges - 0.5))

        if self._cumulative:
            if integer:
                return f"Values ≤ {round(end - 0.5)}"

            return f"Values < {self._x_formatter(end)}"

        if integer:
            first, last = round(start + 0.5), round(end - 0.5)

            if first == last:
                return f"Value {first}"

            return f"Values {first} – {last}"

        return f"[{self._x_formatter(start)}, {self._x_formatter(end)}["

    def _draw_hover(
        self,
        painter: QPainter,
        left: int,
        top: int,
        right: int,
        bottom: int,
        displayed: list[np.ndarray],
    ) -> None:
        """Highlight the bin under the cursor and describe it.

        For every series the box shows the count and its percentage of
        the series total; in cumulative mode, the cumulative count and
        percentage (the percentile of the bin end).
        """
        if self._mouse is None:
            return

        mouse_x, mouse_y = self._mouse.x(), self._mouse.y()

        if not (left <= mouse_x <= right and top <= mouse_y <= bottom):
            return

        x_min, x_max = self._edges[0], self._edges[-1]
        value = x_min + (mouse_x - left) / (right - left) * (x_max - x_min)
        index = int(np.searchsorted(self._edges, value, side="right")) - 1
        index = min(max(index, 0), self._edges.size - 2)

        x0, x1 = self._x_to_pixel(self._edges[index : index + 2], left, right)
        band = QColor(self._axis_color)
        band.setAlpha(40)
        painter.fillRect(QRectF(x0, top, max(x1 - x0, 1.0), bottom - top), band)

        lines = [self._bin_label(index)]

        for series in self._series:
            counts = np.cumsum(series.counts) if self._cumulative else series.counts
            total = series.counts.sum()
            count = counts[index]
            share = count / total * 100.0 if total > 0 else 0.0
            prefix = f"{series.name}: " if series.name else ""

            lines.append(
                f"{prefix}{count:,.0f}  ({share:.2f} %)".replace(",", " ")
            )

        metrics = painter.fontMetrics()
        padding = 5
        width = max(metrics.horizontalAdvance(line) for line in lines)
        height = metrics.height() * len(lines)

        box = QRectF(
            right - width - 2 * padding - 4,
            top + 4,
            width + 2 * padding,
            height + 2 * padding,
        )

        painter.setPen(Qt.NoPen)
        painter.setBrush(self._coordinate_background_color)
        painter.drawRoundedRect(box, 4, 4)

        painter.setPen(self._text_color)

        for row, line in enumerate(lines):
            painter.drawText(
                QPointF(
                    box.left() + padding,
                    box.top() + padding + metrics.ascent()
                    + row * metrics.height(),
                ),
                line,
            )

    def mouseMoveEvent(self, event) -> None:
        """Track the cursor for the hover information."""
        self._mouse = QPointF(event.pos())
        self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        """Hide the hover information."""
        self._mouse = None
        self.update()
        super().leaveEvent(event)
