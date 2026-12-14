"""Profiles of QtImageToolWindow and their settings."""

import numpy as np
import pytest
from PyQt5 import QtCore


def test_grayscale_profile_type_range(window, gray_image, flush):
    window.set_image(gray_image)
    window.update_profiles(200.0, 150.0)

    plot = window.horizontal_profile
    assert len(plot.curves) == 1
    assert plot.curves[0][1].name() == "#000000"
    assert plot.y_range == (0.0, 255.0)
    assert plot.x_range == (-0.5, 399.5)
    assert plot.highlight_range is None


def test_intensity_modes(window, gray_image):
    settings = window.profile_settings
    window.set_image(gray_image)
    window.update_profiles(200.0, 150.0)

    settings.y_mode = "image"
    assert window.horizontal_profile.y_range == (
        float(gray_image.min()),
        float(gray_image.max()),
    )

    settings.custom_range = (10, 100)
    settings.y_mode = "custom"
    assert window.horizontal_profile.y_range == (10.0, 100.0)

    with pytest.raises(ValueError):
        settings.custom_range = (5, 5)


def test_averaged_lines(window, gray_image):
    settings = window.profile_settings
    window.set_image(gray_image)
    settings.average_width = 5
    window.update_profiles(200.0, 150.0)

    expected = gray_image[148:153, :].astype(float).mean(axis=0)
    assert np.allclose(window.horizontal_profile.curves[0][0], expected)

    with pytest.raises(ValueError):
        settings.average_width = 4


def test_even_width_typed_in_the_window_is_rounded_up(window):
    window.profile_settings._width_spin.setValue(4)

    assert window.profile_settings.average_width == 5


def test_color_image_gives_rgb_and_luminance(window, color_image):
    window.set_image(color_image)
    window.update_profiles(100.0, 100.0)

    curves = window.horizontal_profile.curves
    assert [color.name() for _, color in curves] == [
        "#d62728", "#2ca02c", "#1f77dc", "#000000"
    ]
    assert np.allclose(curves[0][0], color_image[100, :, 2])
    assert window.horizontal_profile.y_range == (0.0, 65535.0)

    window.profile_settings.show_luminance = False
    assert len(window.horizontal_profile.curves) == 3


def test_processed_values(window, gray_image):
    window.set_image(gray_image)
    window.profile_settings.source = "processed"
    window.update_profiles(10.0, 10.0)

    assert len(window.horizontal_profile.curves) == 1
    assert window.horizontal_profile.y_range == (0.0, 1.0)


def test_float_image_outside_unit_range(window):
    rows, columns = np.mgrid[0:50, 0:400]
    window.set_image((columns * 10.0).astype(np.float32))
    window.update_profiles(10.0, 10.0)

    assert window.horizontal_profile.y_range == (0.0, 3990.0)


def test_zoom_highlights_visible_part(window, gray_image, zoom):
    window.set_image(gray_image)
    window.update_profiles(200.0, 150.0)
    zoom(window.viewer)

    assert window.horizontal_profile.highlight_range is not None


def test_follow_view_is_pixel_aligned(window, gray_image, zoom, flush):
    window.set_image(gray_image)
    window.update_profiles(200.0, 150.0)
    zoom(window.viewer)
    window.profile_settings.x_mode = "view"
    flush(50)

    plot = window.horizontal_profile
    assert plot.highlight_range is None

    # The left edge of the plotting area, projected on the viewer, must
    # be the start of the X range.
    rect = plot.plot_rect()
    point = window.viewer.viewport().mapFromGlobal(
        plot.mapToGlobal(QtCore.QPoint(rect.left(), 0))
    )
    image_x, _ = window.viewer.map_viewport_to_image(point.x(), point.y())

    assert image_x == pytest.approx(plot.x_range[0], abs=0.3)

    before = plot.x_range
    bar = window.viewer.horizontalScrollBar()
    bar.setValue(bar.value() + 100)
    flush(50)

    assert plot.x_range != before
