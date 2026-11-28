# Changelog

All notable changes to `stats19` (Python) will be documented in this file.

## [0.1.0] - Unreleased

### Added
- Schema-driven download, read, and format pipeline for UK DfT STATS19 collisions, casualties, and vehicles (`dl_stats19`, `read_*`, `format_*`, `get_stats19`, `get_collisions`, `get_casualties`, `get_vehicles`).
- Multi-vintage local file resolver and offline mode (`stats19.local`, `STATS19_OFFLINE`, `OfflineError`, `manifest_mismatches`).
- DuckDB-backed area/year Parquet export (`casualty_layer`) including `junction_detail` and `junction_detail_historic`, plus the `stats19` CLI (`stats19 casualties`, `stats19 check`).
- `junction_status()` helper disambiguating `junction_detail` code 0 (matching `ropensci/stats19#328`).
- DuckDB Spatial conversion (`format_sf`, `st_transform_geometry`, `read_geoparquet`, `write_geoparquet`) with optional GeoDataFrame output (`geo` extra) and proper `(lon, lat)` axis order (`always_xy := true`) and GeoParquet metadata.
- Vehicle make/model cleaning (`clean_make`, `clean_model`, `clean_make_model`, `extract_make_stats19`) and DVSA MOT / TfL ULEZ API helpers.
- Switched package license to MIT; added `py.typed`, PEP 639 license metadata, and GitHub Actions CI/publish workflows.
