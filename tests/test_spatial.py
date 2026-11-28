"""Slice 6 spatial: DuckDB Spatial format_sf, transform, GeoParquet I/O."""

from __future__ import annotations

import struct

import duckdb
import pandas as pd
import pytest

from stats19 import (
    format_sf,
    read_geoparquet,
    st_transform_geometry,
    write_geoparquet,
)
from stats19.spatial import _connect_spatial


def _has_spatial() -> bool:
    try:
        con = _connect_spatial()
        con.close()
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    not _has_spatial(),
    reason="DuckDB spatial extension unavailable",
)

#: Two known points in Leeds/Yorkshire (OSGB easting/northing)
SAMPLE = pd.DataFrame(
    {
        "collision_index": ["2024X001", "2024X002", "2024X003"],
        "location_easting_osgr": [430000.0, 444670.0, None],
        "location_northing_osgr": [433500.0, 364248.0, 430000.0],
    }
)


def test_format_sf_creates_geometry() -> None:
    df = format_sf(SAMPLE)
    assert isinstance(df, pd.DataFrame)
    assert "geom" in df.columns
    assert len(df) == 2  # one row dropped (missing coordinate)
    # WKB of POINT(430000 433500): byte prefix confirms POINT type
    wkb = df.iloc[0]["geom"]
    assert isinstance(wkb, bytes)
    assert wkb[0:1] == b"\x01"  # little-endian
    assert wkb[1:5] == b"\x01\x00\x00\x00"  # POINT type id
    x, y = struct.unpack("<dd", wkb[5:21])
    assert x == pytest.approx(430000.0)
    assert y == pytest.approx(433500.0)


def test_format_sf_lonlat_transform() -> None:
    df = format_sf(SAMPLE, lonlat=True)
    assert isinstance(df, pd.DataFrame)
    assert len(df) == 2
    # Standard (longitude, latitude) WGS84 axis order (always_xy := true).
    # Leeds city centre (430000, 433500) ~ lon -1.55, lat 53.80.
    wkb = df.iloc[0]["geom"]
    assert isinstance(wkb, bytes)
    lon, lat = struct.unpack("<dd", wkb[5:21])
    assert -2.0 < lon < -1.0  # longitude (X)
    assert 53.5 < lat < 54.0  # latitude (Y)


def test_format_sf_missing_coords_message(capsys) -> None:
    format_sf(SAMPLE)
    out = capsys.readouterr().out
    assert "1 rows removed with no coordinates" in out


def test_format_sf_relation_type() -> None:
    rel = format_sf(SAMPLE, return_type="relation")
    assert isinstance(rel, duckdb.DuckDBPyRelation)
    n = rel.count("*")
    row = n.fetchone()
    assert row is not None and int(row[0]) == 2


def test_format_sf_raises_without_coords() -> None:
    with pytest.raises(ValueError, match="easting/northing"):
        format_sf(pd.DataFrame({"a": [1, 2]}))


def test_geoparquet_roundtrip(tmp_path) -> None:
    df = format_sf(SAMPLE, lonlat=True)
    assert isinstance(df, pd.DataFrame)
    path = str(tmp_path / "pts.parquet")
    write_geoparquet(df, path)

    con = _connect_spatial()
    try:
        posix = (tmp_path / "pts.parquet").as_posix()
        kv_rows = con.sql(f"SELECT key FROM parquet_kv_metadata('{posix}')").fetchall()
        kv_keys = {k for (k,) in kv_rows}
        assert b"geo" in kv_keys
        schema = dict(
            (r[0], r[1])
            for r in con.sql(f"DESCRIBE SELECT * FROM read_parquet('{posix}')").fetchall()
        )
        assert schema["geom"].startswith("GEOMETRY")
    finally:
        con.close()

    rel = read_geoparquet(path)
    out = rel.df()
    assert len(out) == 2
    assert "geom" in out.columns


def test_st_transform_relation() -> None:
    rel = format_sf(SAMPLE, return_type="relation")
    assert isinstance(rel, duckdb.DuckDBPyRelation)
    rel2 = st_transform_geometry(rel, to_crs="EPSG:4326")
    out = rel2.df()
    wkb = bytes(out["geom"].iloc[0])
    lon, lat = struct.unpack("<dd", wkb[5:21])
    assert -2.0 < lon < -1.0
    assert 53.5 < lat < 54.0
