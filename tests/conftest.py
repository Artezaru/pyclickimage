"""Shared fixtures.

The tests run Qt without a display (``offscreen`` platform), so they
also work in a terminal or a CI job.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import time

import numpy as np
import pytest
from PyQt5 import QtWidgets

from pyclickimage.qt_image_tool_window import QtImageToolWindow


@pytest.fixture(scope="session")
def qapp():
    """The QApplication shared by every test."""
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def flush(qapp):
    """Process the Qt events for ``ms`` milliseconds (timers included)."""

    def _flush(ms: int = 150) -> None:
        end = time.monotonic() + ms / 1000
        while time.monotonic() < end:
            qapp.processEvents()
            time.sleep(0.01)
        qapp.processEvents()

    return _flush


@pytest.fixture
def window(qapp, flush):
    """A shown image tool window with visible profiles."""
    tool = QtImageToolWindow(show_profiles=True)
    tool.resize(1200, 800)
    tool.show()
    flush(50)

    yield tool

    tool.close()
    tool.deleteLater()


@pytest.fixture
def gray_image():
    """uint8 300 x 400 image: horizontal ramp plus a saturated band."""
    rows, columns = np.mgrid[0:300, 0:400]
    image = (columns / 400 * 200 + 20 * np.sin(rows / 10) + 20).astype(np.uint8)
    image[:50, :] = 255
    return image


@pytest.fixture
def color_image():
    """uint16 300 x 400 BGR image with a different pattern per channel."""
    rows, columns = np.mgrid[0:300, 0:400]
    image = np.zeros((300, 400, 3), np.uint16)
    image[..., 2] = columns / 400 * 60000                    # R
    image[..., 1] = 30000 + 10000 * np.sin(columns / 20)     # G
    image[..., 0] = rows / 300 * 40000                       # B
    return image


@pytest.fixture
def zoom(flush):
    """Zoom a viewer in with ``notches`` mouse-wheel steps (x1.1 each)."""
    from PyQt5 import QtCore, QtGui

    def _zoom(viewer, notches: int = 15) -> None:
        center = QtCore.QPointF(viewer.viewport().rect().center())

        for _ in range(notches):
            event = QtGui.QWheelEvent(
                center,
                QtCore.QPointF(viewer.viewport().mapToGlobal(center.toPoint())),
                QtCore.QPoint(0, 0),
                QtCore.QPoint(0, 120),
                QtCore.Qt.NoButton,
                QtCore.Qt.NoModifier,
                QtCore.Qt.NoScrollPhase,
                False,
            )
            viewer.wheelEvent(event)

        flush(50)

    return _zoom
