"""Spatial functions for stats19, backed by DuckDB Spatial (not geopandas).

Port of R ``format_sf()``: converts STATS19 tabular data to spatial points
using the OSGB36 / British National Grid (EPSG:27700) easting/northing
columns, with optional transform to lon/lat (EPSG:4326).

Unlike the R package (which uses the ``sf`` package), this module uses
DuckDB's spatial extension: geometries are created with ``ST_Point`` and
returned as a DuckDB relation, a DataFrame of WKB bytes, or (when the
optional ``stats19[geo]`` extra is installed) a ``geopandas.GeoDataFrame``.
"""

from __future__ import annotations

from typing import Any, Literal

import duckdb
import pandas as pd

#: CRS identifiers used by DuckDB spatial's ST_Transform.
_CRS_OSGB = "EPSG:27700"  # British National Grid (easting/northing)
_CRS_WGS84 = "EPSG:4326"  # lon/lat (with always_xy := true)


def _sql_lit(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _connect_spatial() -> duckdb.DuckDBPyConnection:
    """Open an in-memory DuckDB connection with the spatial extension loaded.

    Tries ``LOAD spatial`` first so offline environments with a cached
    extension never attempt a network download, falling back to
    ``INSTALL spatial`` only if loading fails.
    """
    con = duckdb.connect()
    try:
        con.execute("LOAD spatial")
    except duckdb.Error:
        con.execute("INSTALL spatial")
        con.execute("LOAD spatial")
    return con


def _coordinate_columns(x: pd.DataFrame) -> list[str]:
    """Find easting/northing column names (R: grep 'easting|northing')."""
    return [c for c in x.columns if "easting" in c.lower() or "northing" in c.lower()]


def format_sf(
    x: pd.DataFrame,
    lonlat: bool = False,
    return_type: Literal["relation", "dataframe", "wkb", "geodataframe"] = "dataframe",
) -> Any:
    """Convert STATS19 data to spatial points (R ``format_sf()``).

    Args:
        x: STATS19 DataFrame with easting/northing columns (e.g. collisions).
        lonlat: if True, transform geometry from EPSG:27700 to EPSG:4326 in
            standard ``(longitude, latitude)`` axis order.
        return_type:
            - ``"dataframe"`` (default): DataFrame with a ``geom`` WKB column
            - ``"relation"``: DuckDB relation (in-memory) with ``geom``
            - ``"wkb"``: DataFrame with raw WKB bytes in ``geom``
            - ``"geodataframe"``: ``geopandas.GeoDataFrame`` (requires ``stats19[geo]``)

    Returns:
        Spatial DataFrame/relation/GeoDataFrame; rows with missing coordinates
        are dropped (a message reports how many, mirroring R).
    """
    coords = _coordinate_columns(x)
    if len(coords) < 2:
        raise ValueError("No easting/northing columns found for spatial conversion")
    easting_col, northing_col = coords[0], coords[1]

    coord_null = x[[easting_col, northing_col]].isna().any(axis=1)
    coord_null = coord_null.fillna(False).astype(bool)  # type: ignore[union-attr]
    n_null = int(sum(coord_null.tolist()))
    if n_null > 0:
        print(f"{n_null} rows removed with no coordinates")
    x = x.loc[~coord_null].copy()

    con = _connect_spatial()
    con.register("stats19_spatial", x)

    geom_expr = f'ST_Point("{easting_col}", "{northing_col}")'
    if lonlat:
        geom_expr = (
            f'ST_Transform(ST_Point("{easting_col}", "{northing_col}"), '
            f"{_sql_lit(_CRS_OSGB)}, {_sql_lit(_CRS_WGS84)}, always_xy := true)"
        )
    rel = con.sql(
        f'SELECT * EXCLUDE ("{easting_col}", "{northing_col}"), '
        f"{geom_expr} AS geom FROM stats19_spatial"
    )

    if return_type == "relation":
        return rel
    df = rel.df()
    con.close()
    # duckdb spatial returns geometry as WKB bytearray already
    df["geom"] = df["geom"].map(lambda g: bytes(g) if g is not None else None)
    if return_type == "geodataframe":
        try:
            import geopandas as gpd  # type: ignore[import-not-found]
        except ImportError as exc:
            raise ImportError(
                "geopandas is required for return_type='geodataframe'. "
                "Install it with `pip install stats19[geo]`."
            ) from exc
        crs = _CRS_WGS84 if lonlat else _CRS_OSGB
        geometry = gpd.GeoSeries.from_wkb(df["geom"], crs=crs)
        return gpd.GeoDataFrame(df.drop(columns=["geom"]), geometry=geometry, crs=crs)
    if return_type == "wkb":
        return df
    # "dataframe": keep WKB bytes in a plain column (no geopandas dependency)
    return df


def st_transform_geometry(
    rel: duckdb.DuckDBPyRelation,
    to_crs: str = _CRS_WGS84,
    from_crs: str = _CRS_OSGB,
) -> duckdb.DuckDBPyRelation:
    """Transform a DuckDB spatial relation's geometry column to another CRS.

    Uses ``always_xy := true`` so geographic CRS outputs keep standard
    ``(longitude, latitude)`` axis order.

    Args:
        rel: relation with a ``geom`` column (from :func:`format_sf`).
    """
    con = _connect_spatial()
    df = rel.df()
    df["geom"] = df["geom"].map(lambda g: bytes(g) if g is not None else None)
    con.register("transform_src", df)
    return con.sql(
        "SELECT * EXCLUDE (geom), "
        "ST_Transform(ST_GeomFromWKB(geom), "
        f"{_sql_lit(from_crs)}, {_sql_lit(to_crs)}, always_xy := true) AS geom "
        "FROM transform_src"
    )


def read_geoparquet(path: str) -> duckdb.DuckDBPyRelation:
    """Read a GeoParquet file into a DuckDB relation (spatial column preserved)."""
    con = _connect_spatial()
    return con.sql(f"SELECT * FROM read_parquet({_sql_lit(path)})")


def write_geoparquet(df: pd.DataFrame, path: str) -> str:
    """Write a DataFrame with a WKB ``geom`` column to valid GeoParquet."""
    if "geom" not in df.columns:
        raise ValueError("DataFrame must contain a 'geom' column of WKB bytes")
    con = _connect_spatial()
    try:
        con.register("g", df)
        con.execute(
            "COPY (SELECT * EXCLUDE (geom), ST_GeomFromWKB(geom) AS geom FROM g) "
            f"TO {_sql_lit(path)} (FORMAT parquet)"
        )
    finally:
        con.close()
    return path
