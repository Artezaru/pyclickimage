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

Numerical helpers for histograms and image statistics.

These functions only depend on NumPy, so they can be tested and reused
without Qt.
"""

from __future__ import annotations

import math

import numpy as np


STATISTICS: tuple[str, ...] = (
    "pixels",
    "nan",
    "min",
    "max",
    "mean",
    "std",
    "median",
    "saturated_low",
    "saturated_high",
)
"""tuple of str: Keys returned by :func:`channel_statistics`, in display
order."""


def histogram_edges(
    vmin: float,
    vmax: float,
    bins: int = 256,
    integer: bool = False,
) -> np.ndarray:
    """Return equally spaced bin edges covering ``[vmin, vmax]``.

    Parameters
    ----------
    vmin, vmax : float
        Range to cover. A constant range is widened by ``0.5`` on each
        side.
    bins : int, default=256
        Requested number of bins.
    integer : bool, default=False
        ``True`` for integer values: each bin then contains the same
        number of integers, so no "comb" artifact appears (empty bins
        alternating with double bins). The edges are placed at
        half-integers and the bin width is an integer, which may give
        fewer bins than requested.

    Returns
    -------
    numpy.ndarray
        ``float64`` edges, strictly increasing, at least two values.

    Raises
    ------
    ValueError
        If ``bins < 1`` or a bound is not finite.

    Examples
    --------
    >>> histogram_edges(0, 255, 256, integer=True)[:3]
    array([-0.5,  0.5,  1.5])
    """
    if bins < 1:
        raise ValueError("bins must be greater than or equal to 1.")

    if not (math.isfinite(vmin) and math.isfinite(vmax)):
        raise ValueError("The histogram range must be finite.")

    vmin, vmax = min(vmin, vmax), max(vmin, vmax)

    if integer:
        first = math.floor(vmin)
        count = math.floor(vmax) - first + 1
        width = max(1, math.ceil(count / bins))
        number = math.ceil(count / width)

        return first - 0.5 + width * np.arange(number + 1, dtype=np.float64)

    if vmin == vmax:
        vmin, vmax = vmin - 0.5, vmax + 0.5

    return np.linspace(vmin, vmax, bins + 1)


def histogram_counts(
    values: np.ndarray,
    number_of_bins: int = 256,
    value_range: tuple[float, float] | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Compute a histogram over the finite values of an array.

    Parameters
    ----------
    values : numpy.ndarray
        Values of any shape.
    number_of_bins : int, default=256
        Requested number of bins, see :func:`histogram_edges`.
    value_range : tuple of float, optional
        ``(vmin, vmax)`` covered by the bins. Defaults to the finite
        range of ``values``. Values outside are not counted.

    Returns
    -------
    counts : numpy.ndarray
        ``float64`` array of length ``len(edges) - 1``.
    edges : numpy.ndarray
        ``float64`` bin edges.

    Notes
    -----
    Integer arrays get integer-aligned bins (see
    :func:`histogram_edges`). An array without finite values produces
    zero counts on ``[0, 1]``.
    """
    values = np.asarray(values).ravel()

    if np.issubdtype(values.dtype, np.floating):
        values = values[np.isfinite(values)]

    integer = np.issubdtype(values.dtype, np.integer)

    if value_range is None:
        if values.size == 0:
            value_range = (0.0, 1.0)
        else:
            value_range = (float(values.min()), float(values.max()))

    edges = histogram_edges(*value_range, number_of_bins, integer)

    # Uniform edges: ``bins=int`` + ``range`` uses the fast linear binning
    # of NumPy instead of a binary search per value.
    counts, _ = np.histogram(
        values,
        bins=edges.size - 1,
        range=(edges[0], edges[-1]),
    )

    return counts.astype(np.float64), edges


def channel_statistics(
    values: np.ndarray,
    type_range: tuple[float, float],
) -> dict[str, float]:
    """Return the statistics of one channel.

    Parameters
    ----------
    values : numpy.ndarray
        Values of any shape.
    type_range : tuple of float
        Nominal ``(min, max)`` of the values, used for the saturation.

    Returns
    -------
    dict
        Keys of :data:`STATISTICS`:

        - ``pixels``: number of values (including non-finite ones);
        - ``nan``: number of non-finite values;
        - ``min``, ``max``, ``mean``, ``std``, ``median``: over the
          finite values (``nan`` when there is none);
        - ``saturated_low``, ``saturated_high``: percentage of the
          finite values ``<= type_range[0]`` and ``>= type_range[1]``.
    """
    values = np.asarray(values).ravel()

    if np.issubdtype(values.dtype, np.floating):
        finite = values[np.isfinite(values)]
    else:
        finite = values

    statistics = dict.fromkeys(STATISTICS, math.nan)
    statistics["pixels"] = float(values.size)
    statistics["nan"] = float(values.size - finite.size)

    if finite.size == 0:
        return statistics

    as_float = finite.astype(np.float64, copy=False)

    statistics.update(
        min=float(as_float.min()),
        max=float(as_float.max()),
        mean=float(as_float.mean()),
        std=float(as_float.std()),
        median=float(np.median(as_float)),
        saturated_low=100.0 * np.count_nonzero(as_float <= type_range[0])
        / finite.size,
        saturated_high=100.0 * np.count_nonzero(as_float >= type_range[1])
        / finite.size,
    )

    return statistics
