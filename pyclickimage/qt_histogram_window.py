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
from typing import NamedTuple, Optional, Sequence

import numpy as np
from PyQt5 import QtCore, QtGui, QtWidgets

from .histogram_tools import STATISTICS, channel_statistics, histogram_counts
from .qt_histogram import QtHistogram
from .qt_settings_widgets import (
    RangeEditor,
    checked_choice,
    radio_group,
    select_radio,
)


HISTOGRAM_SOURCES: dict[str, str] = {
    "original": "Original",
    "processed": "Processed",
}
"""dict[str, str]: Values the histogram can show, and their labels."""

HISTOGRAM_REGIONS: dict[str, str] = {
    "image": "Whole image",
    "view": "Visible area (follows the zoom)",
    "selection": "Selection (right-drag on the image)",
}
"""dict[str, str]: Image regions the histogram can analyze."""

HISTOGRAM_X_MODES: dict[str, str] = {
    "dtype": "Type range  [0, max(dtype)]",
    "data": "Data range  [min, max]",
    "custom": "Custom range",
}
"""dict[str, str]: Modes of the histogram X axis."""

_STATISTIC_LABELS: dict[str, str] = {
    "pixels": "Pixels",
    "nan": "NaN",
    "min": "Min",
    "max": "Max",
    "mean": "Mean",
    "std": "Std",
    "median": "Median",
    "saturated_low": "Saturated low [%]",
    "saturated_high": "Saturated high [%]",
}


class HistogramChannel(NamedTuple):
    """One channel given to :meth:`QtHistogramWindow.set_channels`.

    Attributes
    ----------
    name : str
        Name shown in the legend and the statistics table.
    values : numpy.ndarray
        Values of the analyzed region (any shape).
    color : QColor
        Curve color when several channels are shown.
    """

    name: str
    values: np.ndarray
    color: QtGui.QColor


class QtHistogramWindow(QtWidgets.QMainWindow):
    """Histogram window: plot, settings and statistics.

    The window does not know the image. The host gives it the values to
    analyze with :meth:`set_channels`, and computes them according to
    :attr:`source` and :attr:`region`. When one of these two settings
    changes, :attr:`settings_changed` asks the host for new channels.
    The X axis and the number of bins only change the binning, which the
    window handles itself.

    A single channel is drawn as bars; several channels (R, G, B, Y of a
    color image) as colored step lines.

    Parameters
    ----------
    parent : QWidget, optional
        Parent widget.

    Signals
    -------
    settings_changed : pyqtSignal()
        :attr:`source` or :attr:`region` changed: the host must call
        :meth:`set_channels` again.
    closed : pyqtSignal()
        The window was closed.

    Attributes
    ----------
    histogram : QtHistogram
        Plot widget.
    statistics_table : QTableWidget
        One row per statistic (see :data:`histogram_tools.STATISTICS`),
        one column per channel.
    """

    settings_changed = QtCore.pyqtSignal()
    closed = QtCore.pyqtSignal()

    def __init__(self, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowFlags(QtCore.Qt.Window)
        self.setWindowTitle("Histogram")

        self._channels: list[HistogramChannel] = []
        self._type_range = (0.0, 1.0)

        self._source = "original"
        self._region = "image"
        self._x_mode = "dtype"
        self._custom_range = (0.0, 255.0)
        self._bins = 256

        self.histogram = QtHistogram()
        self.histogram.x_title = "Intensity"

        self.statistics_table = QtWidgets.QTableWidget(len(STATISTICS), 0)
        self.statistics_table.setVerticalHeaderLabels(
            [_STATISTIC_LABELS[key] for key in STATISTICS]
        )
        self.statistics_table.setEditTriggers(
            QtWidgets.QAbstractItemView.NoEditTriggers
        )
        self.statistics_table.horizontalHeader().setSectionResizeMode(
            QtWidgets.QHeaderView.Stretch
        )

        # Layout: [histogram over statistics | settings].
        plots = QtWidgets.QSplitter(QtCore.Qt.Vertical)
        plots.addWidget(self.histogram)
        plots.addWidget(self.statistics_table)
        plots.setStretchFactor(0, 1)
        plots.setChildrenCollapsible(False)

        splitter = QtWidgets.QSplitter(QtCore.Qt.Horizontal)
        splitter.addWidget(plots)
        splitter.addWidget(self._create_settings_panel())
        splitter.setStretchFactor(0, 1)
        splitter.setChildrenCollapsible(False)

        self.setCentralWidget(splitter)
        self._sync_controls()
        self.resize(1050, 760)
        plots.setSizes([420, 340])
        splitter.setSizes([720, 330])

    # ======================================================================
    # Settings
    # ======================================================================

    @property
    def source(self) -> str:
        """str: Analyzed values, a key of :data:`HISTOGRAM_SOURCES`.

        ``"original"`` by default. Setting it emits
        :attr:`settings_changed`.
        """
        return self._source

    @source.setter
    def source(self, value: str) -> None:
        self._set_data_setting("_source", value, HISTOGRAM_SOURCES)

    @property
    def region(self) -> str:
        """str: Analyzed region, a key of :data:`HISTOGRAM_REGIONS`.

        ``"image"`` by default. Setting it emits
        :attr:`settings_changed`.
        """
        return self._region

    @region.setter
    def region(self, value: str) -> None:
        self._set_data_setting("_region", value, HISTOGRAM_REGIONS)

    @property
    def x_mode(self) -> str:
        """str: Range of the X axis, a key of :data:`HISTOGRAM_X_MODES`.

        - ``"dtype"`` (default): type range given to
          :meth:`set_channels`;
        - ``"data"``: finite minimum and maximum of the channels;
        - ``"custom"``: :attr:`custom_range`. Values outside are not
          counted in the histogram (the statistics still use them).
        """
        return self._x_mode

    @x_mode.setter
    def x_mode(self, value: str) -> None:
        value = checked_choice(value, HISTOGRAM_X_MODES)
        self._x_mode = value
        self._sync_controls()
        self._update_histogram()

    @property
    def custom_range(self) -> tuple[float, float]:
        """tuple of float: ``(min, max)`` of the ``"custom"`` X axis.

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
        self._update_histogram()

    @property
    def bins(self) -> int:
        """int: Requested number of bins (``256`` by default).

        Integer images get integer-aligned bins, possibly fewer, see
        :func:`histogram_tools.histogram_edges`.
        """
        return self._bins

    @bins.setter
    def bins(self, value: int) -> None:
        value = int(value)

        if value < 1:
            raise ValueError("bins must be greater than or equal to 1.")

        self._bins = value
        self._sync_controls()
        self._update_histogram()

    def _set_data_setting(
        self,
        attribute: str,
        value: str,
        choices: dict[str, str],
    ) -> None:
        """Set :attr:`source` or :attr:`region` and ask for new data."""
        value = checked_choice(value, choices)

        if getattr(self, attribute) == value:
            return

        setattr(self, attribute, value)
        self._sync_controls()
        self.settings_changed.emit()

    # ======================================================================
    # Data
    # ======================================================================

    def set_channels(
        self,
        channels: Sequence[HistogramChannel],
        type_range: tuple[float, float],
    ) -> None:
        """Set the analyzed values and update the plot and statistics.

        Parameters
        ----------
        channels : sequence of HistogramChannel
            Values of the analyzed region, one item per channel.
        type_range : tuple of float
            Nominal ``(min, max)`` of the values: X axis of the
            ``"dtype"`` mode and saturation thresholds.
        """
        self._channels = list(channels)
        self._type_range = (float(type_range[0]), float(type_range[1]))

        self._update_histogram()
        self._update_statistics()

    def _value_range(self) -> tuple[float, float]:
        """Return the X range for the current :attr:`x_mode`."""
        if self._x_mode == "custom":
            return self._custom_range

        if self._x_mode == "dtype":
            return self._type_range

        lows, highs = [], []

        for channel in self._channels:
            values = np.asarray(channel.values, dtype=np.float64)
            values = values[np.isfinite(values)]

            if values.size:
                lows.append(values.min())
                highs.append(values.max())

        if not lows:
            return self._type_range

        return float(min(lows)), float(max(highs))

    def _update_histogram(self) -> None:
        """Bin the channels and send them to the plot."""
        if not self._channels:
            self.histogram.clear()
            return

        value_range = self._value_range()

        results = [
            histogram_counts(channel.values, self._bins, value_range)
            for channel in self._channels
        ]
        edges = results[0][1]

        if len(self._channels) == 1:
            self.histogram.set_bins(results[0][0], edges)
            return

        self.histogram.set_series(
            edges,
            [
                (channel.name, counts, channel.color)
                for channel, (counts, _) in zip(self._channels, results)
            ],
        )

    def _update_statistics(self) -> None:
        """Fill the statistics table, one column per channel."""
        table = self.statistics_table
        table.setColumnCount(len(self._channels))
        table.setHorizontalHeaderLabels(
            [channel.name for channel in self._channels]
        )

        for column, channel in enumerate(self._channels):
            statistics = channel_statistics(channel.values, self._type_range)

            for row, key in enumerate(STATISTICS):
                item = QtWidgets.QTableWidgetItem(
                    self._format_statistic(key, statistics[key])
                )
                item.setTextAlignment(
                    QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter
                )
                table.setItem(row, column, item)

    @staticmethod
    def _format_statistic(key: str, value: float) -> str:
        """Format one statistic for the table."""
        if math.isnan(value):
            return "—"

        if key in ("pixels", "nan"):
            return f"{value:,.0f}".replace(",", " ")

        if key.startswith("saturated"):
            return f"{value:.3f}"

        return f"{value:.6g}"

    # ======================================================================
    # Controls
    # ======================================================================

    def _create_settings_panel(self) -> QtWidgets.QWidget:
        """Create the settings and statistics panel."""
        panel = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(panel)
        layout.setContentsMargins(6, 6, 6, 6)

        box, self._source_group = radio_group(
            self, "Values", HISTOGRAM_SOURCES, "source"
        )
        layout.addWidget(box)

        box, self._region_group = radio_group(
            self, "Region", HISTOGRAM_REGIONS, "region"
        )
        layout.addWidget(box)

        box, self._x_mode_group = radio_group(
            self, "X axis", HISTOGRAM_X_MODES, "x_mode"
        )

        self._range_editor = RangeEditor()
        self._range_editor.range_edited.connect(
            lambda vmin, vmax: setattr(self, "custom_range", (vmin, vmax))
        )
        box.layout().addWidget(self._range_editor)

        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel("Bins"))
        self._bins_spin = QtWidgets.QSpinBox()
        self._bins_spin.setRange(1, 65536)
        self._bins_spin.setKeyboardTracking(False)
        self._bins_spin.setToolTip(
            "Requested number of bins. Integer images use bins containing "
            "the same number of values, possibly fewer bins."
        )
        self._bins_spin.valueChanged.connect(
            lambda value: setattr(self, "bins", value)
        )
        row.addWidget(self._bins_spin, 1)
        box.layout().addLayout(row)

        layout.addWidget(box)

        layout.addStretch(1)

        return panel

    def _sync_controls(self) -> None:
        """Show the current settings in the controls."""
        select_radio(self._source_group, self._source)
        select_radio(self._region_group, self._region)
        select_radio(self._x_mode_group, self._x_mode)

        self._range_editor.set_range(*self._custom_range)
        self._range_editor.setEnabled(self._x_mode == "custom")

        self._bins_spin.blockSignals(True)
        self._bins_spin.setValue(self._bins)
        self._bins_spin.blockSignals(False)

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        """Emit :attr:`closed`."""
        super().closeEvent(event)
        self.closed.emit()
