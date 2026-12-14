"""Numerical helpers of the histogram (no Qt)."""

import math

import numpy as np
import pytest

from pyclickimage.histogram_tools import (
    STATISTICS,
    channel_statistics,
    histogram_counts,
    histogram_edges,
)


def test_integer_edges_are_centered_on_values():
    edges = histogram_edges(3, 248, 256, integer=True)

    assert edges[0] == 2.5
    assert np.allclose(np.diff(edges), 1.0)
    assert edges[-1] == 248.5


def test_integer_edges_group_values_evenly():
    edges = histogram_edges(0, 65535, 256, integer=True)

    assert len(edges) == 257
    assert np.allclose(np.diff(edges), 256.0)


def test_float_edges_and_constant_range():
    assert np.allclose(histogram_edges(0.0, 1.0, 4), [0, 0.25, 0.5, 0.75, 1])
    assert np.allclose(histogram_edges(2.0, 2.0, 2), [1.5, 2.0, 2.5])


@pytest.mark.parametrize("bins", [0, -1])
def test_edges_reject_invalid_bins(bins):
    with pytest.raises(ValueError):
        histogram_edges(0, 1, bins)


def test_integer_histogram_has_no_comb():
    values = np.random.default_rng(0).integers(3, 249, (500, 500)).astype(np.uint8)

    counts, edges = histogram_counts(values)

    assert np.count_nonzero(counts == 0) == 0
    assert counts.sum() == values.size


def test_histogram_ignores_values_outside_range_and_non_finite():
    values = np.array([0.0, 0.5, 1.0, 5.0, np.nan, np.inf])

    counts, _ = histogram_counts(values, 2, (0.0, 1.0))

    assert counts.sum() == 3


def test_statistics_of_integer_channel():
    values = np.array([0, 0, 128, 255, 255, 255], np.uint8)

    statistics = channel_statistics(values, (0, 255))

    assert tuple(statistics) == STATISTICS
    assert statistics["pixels"] == 6 and statistics["nan"] == 0
    assert statistics["min"] == 0 and statistics["max"] == 255
    assert statistics["median"] == 191.5
    assert statistics["saturated_low"] == pytest.approx(100 * 2 / 6)
    assert statistics["saturated_high"] == 50


def test_statistics_with_non_finite_values():
    statistics = channel_statistics(np.array([np.nan, 1.0, 2.0]), (0, 1))

    assert statistics["pixels"] == 3 and statistics["nan"] == 1
    assert statistics["mean"] == 1.5

    empty = channel_statistics(np.array([np.nan]), (0, 1))
    assert math.isnan(empty["mean"])
