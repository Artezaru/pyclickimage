"""QtProfilePlot widget."""

import numpy as np
import pytest
from PyQt5.QtGui import QColor

from pyclickimage.qt_profile_plot import QtProfilePlot


@pytest.mark.parametrize(
    "vmin, vmax, expected",
    [
        (0, 255, [0, 50, 100, 150, 200, 250]),
        (0, 1, [0, 0.2, 0.4, 0.6, 0.8, 1.0]),
        (12.3, 47.9, [20, 30, 40]),
    ],
)
def test_nice_ticks(vmin, vmax, expected):
    assert QtProfilePlot.nice_ticks(vmin, vmax) == pytest.approx(expected)


def test_set_curves_and_compatibility_accessors(qapp):
    plot = QtProfilePlot()
    plot.set_curves([0, 1, 2], [([1, 2, 3], QColor("red")), [4, 5, 6]])

    assert plot.x == [0, 1, 2]
    assert plot.y == [1, 2, 3]
    assert plot.curves[0][1].name() == "#ff0000"
    assert plot.curves[1][1] is None

    with pytest.raises(ValueError):
        plot.set_curves([0, 1], [[1, 2, 3]])


@pytest.mark.parametrize("value", [(1, 1), (2, 1), (0, np.inf)])
def test_invalid_ranges_are_rejected(qapp, value):
    plot = QtProfilePlot()

    with pytest.raises(ValueError):
        plot.x_range = value


def test_dense_curve_is_reduced_per_pixel():
    x = np.arange(10000.0)
    y = np.sin(x)

    reduced_x, reduced_y = QtProfilePlot._reduce_per_pixel(x, y, 0, 9999, 100)

    assert reduced_x.size == reduced_y.size <= 2 * 101
    assert reduced_y.max() == pytest.approx(y.max())
    assert reduced_y.min() == pytest.approx(y.min())


def test_paint_does_not_fail(qapp):
    plot = QtProfilePlot()
    plot.resize(400, 200)
    plot.set_curves(np.arange(1000), [np.random.rand(1000)])
    plot.highlight_range = (100, 200)
    plot.orientation = "vertical"

    assert not plot.grab().isNull()
