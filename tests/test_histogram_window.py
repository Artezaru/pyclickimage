"""Histogram window, its regions and the interpolation link."""

import numpy as np
import pytest


def test_whole_image(window, gray_image, flush):
    window.set_image(gray_image)
    window.compute_histogram_on_image()
    flush()

    histogram = window.histogram
    assert window.histogram_window.region == "image"
    assert len(histogram.bins) == 256
    assert sum(histogram.bins) == gray_image.size

    table = window.histogram_window.statistics_table
    assert table.columnCount() == 1
    assert table.item(0, 0).text() == "120 000"


def test_selection_keeps_pixel_centers_and_draws_region(window, gray_image, flush):
    window.set_image(gray_image)

    # Edges of pixels 10..59 x 100..139.
    window.compute_histogram_on_rectangle(9.5, 99.5, 50.0, 40.0)
    flush()

    assert window.histogram_window.region == "selection"
    assert sum(window.histogram.bins) == 50 * 40
    assert window.viewer._region_item is not None

    window.histogram_window.close()
    flush()
    assert window.viewer._region_item is None


def test_visible_area_follows_zoom(window, gray_image, zoom, flush):
    window.set_image(gray_image)
    window.histogram_window.region = "view"
    window.open_histogram()
    zoom(window.viewer)
    flush()

    x1, y1, x2, y2 = window._region_bounds("view")
    assert sum(window.histogram.bins) == (x2 - x1) * (y2 - y1) < gray_image.size


def test_x_axis_modes_and_bins(window, gray_image, flush):
    settings = window.histogram_window
    window.set_image(gray_image)
    window.open_histogram()
    flush()

    settings.custom_range = (50, 150)
    settings.x_mode = "custom"
    assert window.histogram.edges[0] >= 49 and window.histogram.edges[-1] <= 151

    settings.bins = 20
    assert len(window.histogram.bins) == 17   # 101 values, width 6

    settings.source = "processed"
    settings.x_mode = "dtype"
    flush()
    assert window.histogram.edges[0] == 0.0 and window.histogram.edges[-1] == 1.0


def test_color_image_series(window, color_image, flush):
    window.set_image(color_image)
    window.open_histogram()
    flush()

    assert [series.name for series in window.histogram._series] == ["R", "G", "B", "Y"]
    assert window.histogram_window.statistics_table.columnCount() == 4


def test_interpolation_background_and_auto_contrast(window, gray_image, flush):
    window.set_image(gray_image)
    window.show_processed()
    window.open_interpolation()
    flush()

    assert window.interpolator._background_histogram is not None

    window.auto_contrast(0.5)
    nodes = window.interpolator.nodes

    assert nodes[0] == (0.0, 0.0) and nodes[-1] == (255.0, 1.0)
    assert len(nodes) in (3, 4)

    with pytest.raises(ValueError):
        window.auto_contrast(60)

    window.clear_image()
    flush()
    assert window.interpolator._background_histogram is None


def test_histogram_widget_log_scale(qapp):
    from pyclickimage.qt_histogram import QtHistogram

    histogram = QtHistogram()
    histogram.set_bins([0, 1, 10, 1000], [0, 1, 2, 3, 4])
    histogram.log_scale = True

    y_min, y_max, ticks = histogram._y_scale([np.array([0, 1, 10, 1000.0])])
    assert (y_min, y_max) == (1.0, 1000.0)
    assert ticks == [1.0, 10.0, 100.0, 1000.0]
