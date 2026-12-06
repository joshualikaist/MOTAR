"""Optional native copy of the finite float64 segment/AABB certificate.

Nothing is compiled or enabled on import. ``load(cache_dir)`` builds outside the
repository and returns an object with ``classify(p0, p1, lo_b, hi_b, lo, hi)``.
The caller retains its NumPy implementation for unsupported inputs.
"""
from __future__ import annotations

import ctypes
import copy
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import threading
import time
from collections import OrderedDict

import numpy as np


_FLAGS = ("-shared", "-fPIC", "-O3", "-ffp-contract=off", "-fno-fast-math", "-std=c++11")
_SOURCE = r"""
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <new>
#include <queue>
#include <tuple>
#include <vector>
extern "C" void classify_segments(
    const double* p0, const double* p1, std::size_t n,
    const double* boxes_lo, const double* boxes_hi, std::size_t k,
    const double* arena_lo, const double* arena_hi, std::uint8_t* result) {
  for (std::size_t i = 0; i < n; ++i) {
    const double ox = p0[2*i], oy = p0[2*i+1];
    const double ex = p1[2*i], ey = p1[2*i+1];
    bool safe = ox > arena_lo[0] && ox < arena_hi[0]
             && oy > arena_lo[1] && oy < arena_hi[1]
             && ex > arena_lo[0] && ex < arena_hi[0]
             && ey > arena_lo[1] && ey < arena_hi[1];
    if (!safe) { result[i] = 0; continue; }
    const double dx = ex - ox, dy = ey - oy;
    const bool px = std::abs(dx) <= 1e-12;
    const bool py = std::abs(dy) <= 1e-12;
    for (std::size_t j = 0; j < k; ++j) {
      const double lx = boxes_lo[2*j], ly = boxes_lo[2*j+1];
      const double hx = boxes_hi[2*j], hy = boxes_hi[2*j+1];
      if ((px && (ox < lx || ox > hx)) || (py && (oy < ly || oy > hy))) continue;
      double enter = 0.0, leave = 1.0;
      if (!px) {
        const double a = (lx - ox) / dx, b = (hx - ox) / dx;
        const double near = a < b ? a : b, far = a > b ? a : b;
        if (near > enter) enter = near;
        if (far < leave) leave = far;
      }
      if (!py) {
        const double a = (ly - oy) / dy, b = (hy - oy) / dy;
        const double near = a < b ? a : b, far = a > b ? a : b;
        if (near > enter) enter = near;
        if (far < leave) leave = far;
      }
      if (enter <= leave) { safe = false; break; }
    }
    result[i] = safe ? 1 : 0;
  }
}
extern "C" int grid_astar(
    const std::uint8_t* free, std::size_t n0, std::size_t n1,
    std::int64_t si, std::int64_t sj, std::int64_t gi, std::int64_t gj,
    const std::int64_t* offsets, const double* weights, std::size_t neighbours,
    const double* heuristic, std::size_t max_expansions,
    std::int64_t* output, std::size_t* output_count) {
  try {
    const std::size_t size = n0*n1;
    const double infinity = std::numeric_limits<double>::infinity();
    std::vector<double> score(size, infinity);
    std::vector<std::int64_t> parent(size, -1);
    typedef std::tuple<double, double, std::int64_t, std::int64_t> Item;
    std::priority_queue<Item, std::vector<Item>, std::greater<Item> > queue;
    const std::size_t start = si*n1+sj, goal = gi*n1+gj;
    const auto h = [&](std::int64_t i, std::int64_t j) {
      const std::size_t di = i >= gi ? i-gi : gi-i;
      const std::size_t dj = j >= gj ? j-gj : gj-j;
      return heuristic[di*n1+dj];
    };
    score[start] = 0.0;
    queue.emplace(h(si,sj), 0.0, si, sj);
    std::size_t expanded = 0;
    bool found = false;
    *output_count = 0;
    while (!queue.empty()) {
      const Item item = queue.top(); queue.pop();
      const double cost = std::get<1>(item);
      const std::int64_t i = std::get<2>(item), j = std::get<3>(item);
      if (cost != score[i*n1+j]) continue;
      ++expanded;
      if (expanded > max_expansions) return 2;
      if (i == gi && j == gj) { found = true; break; }
      for (std::size_t q = 0; q < neighbours; ++q) {
        const std::int64_t di = offsets[2*q], dj = offsets[2*q+1];
        const std::int64_t ii = i+di, jj = j+dj;
        if (ii < 0 || jj < 0 || ii >= static_cast<std::int64_t>(n0)
            || jj >= static_cast<std::int64_t>(n1) || !free[ii*n1+jj]) continue;
        if (di && dj && (!free[(i+di)*n1+j] || !free[i*n1+j+dj])) continue;
        const double candidate = cost+weights[q];
        const std::size_t index = ii*n1+jj;
        if (candidate < score[index]) {
          score[index] = candidate;
          parent[index] = static_cast<std::int64_t>(i*n1+j);
          queue.emplace(candidate+h(ii,jj), candidate, ii, jj);
        }
      }
    }
    if (!found && score[goal] == infinity) return 1;
    std::size_t at = goal, count = 0;
    while (true) {
      if (count >= size) return 3;
      output[2*count] = at/n1; output[2*count+1] = at%n1;
      ++count;
      if (at == start) break;
      if (parent[at] < 0) return 3;
      at = static_cast<std::size_t>(parent[at]);
    }
    for (std::size_t q = 0; q < count/2; ++q) {
      const std::size_t other = count-1-q;
      std::swap(output[2*q], output[2*other]);
      std::swap(output[2*q+1], output[2*other+1]);
    }
    *output_count = count;
    return 0;
  } catch (const std::bad_alloc&) { return 4; }
}
"""
_KEY = hashlib.sha256((_SOURCE + "\n" + " ".join(_FLAGS)).encode("utf-8")).hexdigest()
_LOADED = {}
_LOCK = threading.Lock()


def _array(value, shape_tail, name):
    arr = np.asarray(value)
    if arr.dtype != np.float64 or arr.ndim != len(shape_tail):
        raise ValueError("%s must have float64 dtype and shape %s" % (name, shape_tail))
    if any(want is not None and arr.shape[i] != want for i, want in enumerate(shape_tail)):
        raise ValueError("%s must have shape %s" % (name, shape_tail))
    if not np.isfinite(arr).all() or bool((np.abs(arr) > 1e6).any()):
        raise ValueError("%s requires finite coordinates with absolute value <= 1e6" % name)
    return np.ascontiguousarray(arr)


class _Certificate:
    def __init__(self, library, artifact):
        self._library = library
        self._artifact = copy.deepcopy(artifact)
        self._fn = library.classify_segments
        double_p = ctypes.POINTER(ctypes.c_double)
        self._fn.argtypes = [double_p, double_p, ctypes.c_size_t, double_p, double_p,
                             ctypes.c_size_t, double_p, double_p, ctypes.POINTER(ctypes.c_uint8)]
        self._fn.restype = None
        self._astar = library.grid_astar
        int64_p = ctypes.POINTER(ctypes.c_int64)
        self._astar.argtypes = [ctypes.POINTER(ctypes.c_uint8), ctypes.c_size_t, ctypes.c_size_t,
                               ctypes.c_int64, ctypes.c_int64, ctypes.c_int64, ctypes.c_int64,
                               int64_p, double_p, ctypes.c_size_t, double_p, ctypes.c_size_t,
                               int64_p, ctypes.POINTER(ctypes.c_size_t)]
        self._astar.restype = ctypes.c_int
        self._hypot_tables = OrderedDict()

    @property
    def artifact(self):
        """A copy of the verified executable provenance manifest and its paths."""
        return copy.deepcopy(self._artifact)

    def classify(self, p0, p1, lo_b, hi_b, adm_lo, adm_hi):
        """Return bool[M], using closed boxes and strict arena endpoints.

        Inputs are float64 p0/p1[M,2], box bounds[K,2], arena bounds[2].
        Unsupported values raise ValueError before calling native code.
        """
        p0 = _array(p0, (None, 2), "p0")
        p1 = _array(p1, (None, 2), "p1")
        lo_b = _array(lo_b, (None, 2), "lo_b")
        hi_b = _array(hi_b, (None, 2), "hi_b")
        adm_lo = _array(adm_lo, (2,), "adm_lo")
        adm_hi = _array(adm_hi, (2,), "adm_hi")
        if p0.shape != p1.shape or lo_b.shape != hi_b.shape:
            raise ValueError("paired endpoint and box arrays must have equal shapes")
        if bool((lo_b > hi_b).any()) or bool((adm_lo >= adm_hi).any()):
            raise ValueError("box bounds must be ordered and arena bounds strictly ordered")
        result = np.empty(p0.shape[0], dtype=np.bool_)
        ptr = lambda arr: arr.ctypes.data_as(ctypes.POINTER(ctypes.c_double))
        self._fn(ptr(p0), ptr(p1), p0.shape[0], ptr(lo_b), ptr(hi_b), lo_b.shape[0],
                 ptr(adm_lo), ptr(adm_hi), result.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)))
        return result

    def grid_astar(self, free, sc, gc, neighbours, max_expansions):
        """Exact grid heap search; endpoint anchoring and smoothing stay external.

        Heuristics are computed by Python's math.hypot, as in the reference.
        Returns (``ok``/``no_path``/``expansion_limit``, int64 cells[K,2]).
        """
        free = np.asarray(free)
        if free.dtype != np.bool_ or free.ndim != 2 or not free.size or free.size > 1048576:
            raise ValueError("free must be a nonempty bool raster with at most 1048576 cells")
        free = np.ascontiguousarray(free)
        ends = np.asarray((sc, gc))
        if (ends.shape != (2, 2) or not np.issubdtype(ends.dtype, np.integer)
                or bool((ends < 0).any()) or bool((ends >= np.array(free.shape)).any())):
            raise ValueError("start/goal cells must be integer raster indices")
        ends = ends.astype(np.int64, copy=False)
        neighbours = np.asarray(neighbours, dtype=np.float64)
        if (neighbours.ndim != 2 or neighbours.shape[1:] != (3,) or not len(neighbours)
                or len(neighbours) > 64 or not np.isfinite(neighbours).all()
                or bool((np.abs(neighbours[:, :2]) > 1).any())
                or bool((neighbours[:, :2] != np.floor(neighbours[:, :2])).any())
                or bool((neighbours[:, :2] == 0).all(-1).any())
                or bool(((neighbours[:, 2] <= 0) | (neighbours[:, 2] > 1e6)).any())):
            raise ValueError("neighbours must contain bounded adjacent integer offsets and positive finite weights")
        if (isinstance(max_expansions, (bool, np.bool_)) or not isinstance(max_expansions, (int, np.integer))
                or max_expansions < 0 or max_expansions > 10000000):
            raise ValueError("max_expansions must be an integer in [0,10000000]")
        shape = free.shape
        table = self._hypot_tables.get(shape)
        if table is None:
            table = np.fromiter((math.hypot(i, j) for i in range(shape[0]) for j in range(shape[1])),
                                dtype=np.float64, count=free.size).reshape(shape)
            self._hypot_tables[shape] = table
            if len(self._hypot_tables) > 8:
                self._hypot_tables.popitem(last=False)
        else:
            self._hypot_tables.move_to_end(shape)
        offsets = np.ascontiguousarray(neighbours[:, :2], dtype=np.int64)
        weights = np.ascontiguousarray(neighbours[:, 2])
        output = np.empty((free.size, 2), dtype=np.int64)
        count = ctypes.c_size_t()
        int64_p = ctypes.POINTER(ctypes.c_int64)
        double_p = ctypes.POINTER(ctypes.c_double)
        status = self._astar(free.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)), *shape,
                             int(ends[0, 0]), int(ends[0, 1]), int(ends[1, 0]), int(ends[1, 1]),
                             offsets.ctypes.data_as(int64_p), weights.ctypes.data_as(double_p), len(weights),
                             table.ctypes.data_as(double_p), int(max_expansions), output.ctypes.data_as(int64_p),
                             ctypes.byref(count))
        if status in (0, 1, 2):
            return ("ok", "no_path", "expansion_limit")[status], output[:count.value].copy()
        raise RuntimeError("native grid A* internal failure (%d)" % status)


def _verified_artifact(shared, manifest):
    try:
        record = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RuntimeError("native certificate manifest is missing or invalid; preserved") from exc
    if not isinstance(record, dict):
        raise RuntimeError("native certificate manifest must be an object; preserved")
    if record.get("source_key") != _KEY or record.get("flags") != list(_FLAGS):
        raise RuntimeError("native certificate source/flag binding mismatch; preserved")
    compiler = record.get("compiler")
    if (not isinstance(compiler, dict) or not isinstance(compiler.get("path"), str)
            or not compiler["path"] or not isinstance(compiler.get("version"), str)
            or not compiler["version"]):
        raise RuntimeError("native certificate compiler provenance is invalid; preserved")
    try:
        actual = hashlib.sha256(shared.read_bytes()).hexdigest()
    except OSError as exc:
        raise RuntimeError("native certificate binary is missing; preserved") from exc
    if record.get("sha256") != actual:
        raise RuntimeError("native certificate binary SHA-256 mismatch; preserved")
    record.update(manifest_path=str(manifest), shared_path=str(shared))
    return record


def load(cache_dir):
    """Build/load the optional kernel in a caller-supplied external directory.

    Builds use unique temporary paths and atomically publish their shared library;
    compilation has a 30-second timeout. Compiler/load failures propagate.
    """
    cache = Path(cache_dir).expanduser().resolve()
    repo = Path(__file__).resolve().parents[1]
    if cache == repo or repo in cache.parents:
        raise ValueError("native certificate cache must be outside the repository")
    key = (str(cache), _KEY)
    with _LOCK:
        cache.mkdir(parents=True, exist_ok=True)
        shared = cache / ("segment_certificate_" + _KEY + ".so")
        manifest = shared.with_suffix(".manifest.json")
        # Independent workers may initialize simultaneously. A partial entry is
        # rejected after the writer's lock releases, never overwritten as a repair.
        with (cache / ("segment_certificate_" + _KEY + ".lock")).open("a+b") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            try:
                if shared.exists() != manifest.exists():
                    raise RuntimeError("incomplete native certificate artifact; preserved")
                if not shared.exists():
                    compiler = shutil.which("c++")
                    if compiler is None:
                        raise RuntimeError("optional native certificate requires c++")
                    compiler = str(Path(compiler).resolve())
                    version = subprocess.run([compiler, "--version"], stdout=subprocess.PIPE,
                                             stderr=subprocess.PIPE, timeout=5, check=True)
                    compiler_version = version.stdout.decode("utf-8", errors="replace").strip()
                    if not compiler_version:
                        raise RuntimeError("native certificate compiler version is empty")
                    stem = ".segment_certificate_%s_%d_%d" % (_KEY, os.getpid(), time.monotonic_ns())
                    source = cache / (stem + ".cpp")
                    temporary = cache / (stem + ".so")
                    temporary_manifest = cache / (stem + ".manifest.json")
                    try:
                        source.write_text(_SOURCE, encoding="utf-8")
                        compiled = subprocess.run([compiler, *_FLAGS, str(source), "-o", str(temporary)],
                                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                                  timeout=30, check=False)
                        if compiled.returncode:
                            raise RuntimeError("native certificate compile failed: " +
                                               compiled.stderr.decode("utf-8", errors="replace")[-4000:])
                        record = {"source_key": _KEY, "flags": list(_FLAGS),
                                  "compiler": {"path": compiler, "version": compiler_version},
                                  "sha256": hashlib.sha256(temporary.read_bytes()).hexdigest()}
                        temporary_manifest.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
                        os.replace(str(temporary), str(shared))
                        os.replace(str(temporary_manifest), str(manifest))
                    finally:
                        source.unlink(missing_ok=True)
                        temporary.unlink(missing_ok=True)
                        temporary_manifest.unlink(missing_ok=True)
                artifact = _verified_artifact(shared, manifest)
            finally:
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
        if key in _LOADED:
            if artifact != _LOADED[key].artifact:
                raise RuntimeError("native certificate manifest changed after loading; preserved")
            return _LOADED[key]
        classifier = _Certificate(ctypes.CDLL(str(shared)), artifact)
        _LOADED[key] = classifier
        return classifier


def describe(cache_dir):
    """Return the verified native executable provenance, compiling if absent."""
    return load(cache_dir).artifact
