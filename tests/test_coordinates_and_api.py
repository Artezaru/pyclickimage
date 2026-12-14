"""Pixel-center convention and removed APIs."""

import pytest
from PyQt5 import QtCore, QtGui

from pyclickimage.annotation_session import AnnotationSession
from pyclickimage.click_manager import ClickManager
from pyclickimage.qt_image_tool_window import QtImageToolWindow
from pyclickimage.qt_image_viewer import QtImageViewer
from pyclickimage.qt_linear_interpolator import QtLinearInterpolator


def test_pixel_centers_are_integers(qapp):
    viewer = QtImageViewer()

    assert viewer._scene_to_image(QtCore.QPointF(10.5, 3.5)) == (10.0, 3.0)
    assert viewer._image_to_scene(10.0, 3.0) == QtCore.QPointF(10.5, 3.5)


@pytest.mark.parametrize(
    "coordinate, index",
    [(-0.5, 0), (9.6, 10), (10.0, 10), (10.49, 10), (10.5, 11), (200, 99)],
)
def test_pixel_index_rounds_to_nearest_center(window, coordinate, index):
    assert window._pixel_index(coordinate, 100) == index


@pytest.mark.parametrize(
    "owner, name",
    [
        (QtImageViewer, "half_shift"),
        (QtImageViewer, "crosshair_color"),
        (QtImageToolWindow, "half_shift"),
        (QtImageToolWindow, "is_profiles_fitted"),
        (QtImageToolWindow, "hide_profile_cursor"),
        (ClickManager, "to_half_shift_on"),
        (AnnotationSession, "apply_half_shift"),
    ],
)
def test_removed_api(owner, name):
    assert not hasattr(owner, name)


def test_crosshair_color(qapp):
    viewer = QtImageViewer()
    viewer.set_crosshair_color(QtGui.QColor("blue"))

    assert viewer.get_crosshair_color().name() == "#0000ff"


def test_interpolator_ticks(qapp):
    interpolator = QtLinearInterpolator(xmin=0, xmax=255, ymin=0, ymax=1)

    assert list(interpolator._get_ticks("x")) == [0, 50, 100, 150, 200, 250]

    interpolator.x_ticks = [0, 128, 255]
    assert interpolator.x_ticks == (0.0, 128.0, 255.0)

    with pytest.raises(ValueError):
        interpolator.x_ticks = [0, 300]

    interpolator.x_ticks = None
    assert interpolator.x_ticks is None


def test_application_starts(qapp):
    from pyclickimage.click_image_app import ClickImageApp

    app = ClickImageApp()
    app.show()
    qapp.processEvents()

    assert not hasattr(app, "half_shift_checkbox")
    app.close()
