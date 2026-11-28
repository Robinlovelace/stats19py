"""Data cleaning functions for STATS19 vehicle data (R package clean.R).

Ports of ``extract_make_stats19()``, ``clean_make()``, ``clean_model()`` and
``clean_make_model()``. All are pure string transformations on the DfT
``generic_make_model`` field, so they are fully testable offline.
"""

from __future__ import annotations

import re

import pandas as pd

#: Multi-word makes matched by prefix, in priority order (R case_when order).
_MULTIWORD_MAKES: list[tuple[str, str]] = [
    ("ALFA ROMEO", "ALFA ROMEO"),
    ("ASTON MARTIN", "ASTON MARTIN"),
    ("AUSTIN MORRIS", "AUSTIN MORRIS"),
    ("LAND ROVER", "LAND ROVER"),
    ("RANGE ROVER", "LAND ROVER"),
    ("LONDON TAXIS", "LONDON TAXIS INTERNATIONAL"),
    ("JOHN DEERE", "JOHN DEERE"),
    ("NEW HOLLAND", "NEW HOLLAND"),
    ("ALEXANDER DENNIS", "ALEXANDER DENNIS"),
    ("ROYAL ENFIELD", "ROYAL ENFIELD"),
    ("ROLLS ROYCE", "ROLLS ROYCE"),
    ("MASSEY FERGUSON", "MASSEY FERGUSON"),
    ("LEYLAND DAF", "LEYLAND DAF"),
    ("DAF TRUCKS", "DAF"),
    ("LEYLAND CARS MINI", "MINI"),
    ("IVECO FORD", "IVECO"),
    ("FREIGHT ROVER", "FREIGHT ROVER"),
]

#: Makes kept in their all-caps form (R case_when first branch).
_UPPERCASE_MAKES = frozenset(
    {
        "GM",
        "BYD",
        "VW",
        "NIO",
        "ORA",
        "IM",
        "MG",
        "MINI",
        "EV",
        "EV6",
        "EV9",
        "EQC",
        "EQB",
        "EQA",
        "EQE",
        "XPENG",
        "CUPRA",
        "DS",
        "GEELY",
        "SAIC",
        "BMW",
        "DAF",
        "KTM",
        "MAN",
        "VDL",
        "LEVC",
        "ERF",
        "LDV",
        "MCW",
        "JCB",
        "MZ",
        "MCC",
        "BSA",
        "TVR",
        "CZ",
        "MBK",
        "AJS",
        "CPI",
        "PGO",
    }
)

#: Values treated as missing/NA after extraction (R clean_make).
_NA_MAKES = frozenset(
    {"-1", "Make", "Other", "Generic", "All", "Better", "Easy", "David", "White", "Int.", "Data"}
)

#: Model strings that are invalid -> NA (R clean_model).
_INVALID_MODELS = frozenset({"AND MODEL REDACTED", "MISSING OR OUT OF RANGE", "MODEL UNKNOWN"})

#: Model names kept uppercase (R clean_model).
_UPPERCASE_MODELS = frozenset({"CBR", "RS", "SQ", "GS", "BZ4X", "BZ2X", "BZ1X"})


def _str_to_title(s: str) -> str:
    """Mirror R stringr::str_to_title (ICU title-case rules).

    Within each maximal run of letters+digits, the first letter is
    capitalised and every other letter lowercased. Digits neither start a
    new word nor stop the lowercasing: "500X" -> "500x", "A1B2" -> "A1b2",
    "X500" -> "X500". This differs from Python's ``str.title()``, which
    treats every character after a non-letter (incl. digits) as a word start.
    """
    out: list[str] = []
    in_word = False
    seen_first = False
    for ch in s:
        if ch.isalnum():
            if not in_word:
                in_word = True
                seen_first = False
            if not seen_first:
                seen_first = True
                out.append(ch.upper() if ch.isalpha() else ch)
            elif ch.isalpha():
                out.append(ch.lower())
            else:
                out.append(ch)  # digit inside word: unchanged
        else:
            in_word = False
            seen_first = False
            out.append(ch)
    return "".join(out)


#: Mercedes "Class" model regex (R: ^(Cla|Gla|Clk|Cls|Cle|Eqa|Eqb|Eqc|Eqe|Sl[ck]|Amg)\s*Class$)
_MERC_CLASS_RE = re.compile(
    r"^(Cla|Gla|Clk|Cls|Cle|Eqa|Eqb|Eqc|Eqe|Sl[ck]|Amg)\s*Class$", re.IGNORECASE
)


def _normalise(s: object) -> str | None:
    """Uppercase, strip parentheticals and trim (R stringr steps)."""
    if s is None or (isinstance(s, float) and pd.isna(s)):
        return None
    text = str(s).upper()
    text = re.sub(r"\s*\([^)]+\)", "", text)
    return text.strip()


def extract_make_stats19(generic_make_model: pd.Series) -> pd.Series:
    """Extract vehicle make from generic make/model strings (R extract_make_stats19).

    Handles multi-word makes first, then falls back to the first word.
    """
    out = generic_make_model.map(_normalise).astype("object")
    matched = out.isna()
    for prefix, make in _MULTIWORD_MAKES:
        mask = out.str.startswith(prefix, na=False) & ~matched
        out.loc[mask] = make
        matched = matched | mask
    # Default: first word (only for rows that matched no multi-word prefix)
    sub = out.loc[~matched]
    if len(sub) > 0:
        first_word = sub.str.split(" ", n=1, expand=True)[0]
        out.loc[~matched] = first_word.values
    return out


def clean_make(make: pd.Series, extract_make: bool = True) -> pd.Series:
    """Clean vehicle makes (R ``clean_make()``)."""
    if extract_make:
        make = extract_make_stats19(make)

    def _title_or_keep(v: object) -> str | None:
        if v is None or (isinstance(v, float) and pd.isna(v)):
            return None
        text = str(v)
        return text if text in _UPPERCASE_MAKES else _str_to_title(text)

    # Title-case everything except the all-caps brands
    out = make.map(_title_or_keep)

    def _fix(v: object) -> str | None:
        if v is None or (isinstance(v, float) and pd.isna(v)):
            return None
        s = str(v)
        if s in _NA_MAKES:
            return None
        if re.search(r"Volksw|VW", s, re.IGNORECASE):
            return "Volkswagen"
        if "Citro" in s:
            return "Citroen"
        if "Merc" in s:
            return "Mercedes"
        if "Range Rover" in s:
            return "Land Rover"
        if "Geely" in s:
            return "Geely"
        if re.search(r"oda|Oda", s):
            return "Skoda"
        if s == "Daf":
            return "DAF"
        if s == "Leyland Daf":
            return "DAF"
        if s == "Dennis":
            return "Alexander Dennis"
        if s == "Case":
            return "Case IH"
        if s in ("London Taxis Int", "London Taxis International"):
            return "London Taxis International"
        if s == "Ssangyong":
            return "SsangYong"
        if s in ("Smart", "smart"):
            return "smart"
        if s == "Mini":
            return "MINI"
        if s == "Iveco-Ford":
            return "Iveco"
        if s == "Enfield":
            return "Royal Enfield"
        if re.search(r"Man/Vw", s, re.IGNORECASE):
            return "MAN"
        if s == "Int.":
            return "International"
        if s in ("Freight", "Freight Rover"):
            return "Freight Rover"
        if s == "Austin Morris":
            return "Austin Morris"
        if "Redacted" in s:
            return None
        return s

    return out.map(_fix)


def clean_model(model: pd.Series) -> pd.Series:
    """Clean vehicle models (R ``clean_model()``).

    Extracts the make, removes it from the string, and title-cases the rest.
    """
    upper = model.map(_normalise)
    make_part = extract_make_stats19(upper)

    def _extract(v: str, m: str) -> str | None:
        if m is None or (isinstance(m, float) and pd.isna(m)):
            return None
        rest = v[len(m) + 1 :] if len(v) > len(m) else ""
        rest = re.sub(r"^TRUCKS\s*", "", rest).strip()
        return rest or None

    out = pd.Series(
        [
            _extract(str(v), str(m)) if not pd.isna(v) else None
            for v, m in zip(upper, make_part, strict=False)
        ],
        index=model.index,
        dtype="object",
    )

    # Vectorised invalid-string masking (R clean_model)
    invalid = upper.str.contains("REDACTED", na=False) | out.str.contains(
        "MISSING", na=False, regex=False
    )
    invalid = invalid | out.isin(_INVALID_MODELS)
    out = out.where(~invalid)

    # Whole-number normalisation: "1.0" -> "1"
    whole = out.str.match(r"^[0-9]+\.0$", na=False)
    out = out.where(~whole, out.str.replace(r"\.0$", "", regex=True))

    # Title-case unless in the uppercase set (R str_to_title semantics)
    def _case(v: object) -> object:
        if v is None or (isinstance(v, float) and pd.isna(v)):
            return None
        return v if v in _UPPERCASE_MODELS else _str_to_title(str(v))

    out = out.map(_case)

    # Mercedes "Class" models lowercased
    merc = out.map(
        lambda v: (
            bool(_MERC_CLASS_RE.match(str(v)))
            if v is not None and not (isinstance(v, float) and pd.isna(v))
            else False
        )
    )
    out = out.where(~merc, out.map(lambda v: str(v).lower() if v is not None else None))

    # LandCruiser capitalisation
    out = out.map(
        lambda v: (
            str(v).replace("Landcruiser", "LandCruiser")
            if v is not None and not (isinstance(v, float) and pd.isna(v))
            else None
        )
    )
    return out


def clean_make_model(generic_make_model: pd.Series) -> pd.Series:
    """Combined clean make + model (R ``clean_make_model()``)."""
    make = clean_make(generic_make_model)
    model = clean_model(generic_make_model)
    out: list[str | None] = []
    for mk, md in zip(make, model, strict=True):
        mk_ok = mk is not None and not pd.isna(mk)
        md_ok = md is not None and not pd.isna(md)
        if mk_ok and md_ok:
            out.append(f"{mk} {md}")
        elif mk_ok:
            out.append(str(mk))
        elif md_ok:
            out.append(str(md))
        else:
            out.append(None)
    return pd.Series(out, index=generic_make_model.index, dtype="object")


def _match_stats19_code(values: pd.Series, variable: str, codes: set[int]) -> pd.Series:
    """True where ``values`` matches ``codes`` as raw numbers, code strings, or labels."""
    from stats19 import data

    if pd.api.types.is_numeric_dtype(values):
        return values.isin(list(codes)).fillna(False).astype(bool)
    code_list = [str(c) for c in codes]
    schema = data.schema()
    mask = (schema["variable"] == variable) & schema["code"].astype(str).isin(code_list)
    labels = {str(lbl) for lbl in schema.loc[mask, "label"].tolist() if pd.notna(lbl)}
    allowed = set(code_list) | labels
    return values.map(
        lambda v: (str(v) in allowed) if (v is not None and not pd.isna(v)) else False
    ).astype(bool)


def junction_status(
    junction_detail: pd.Series,
    junction_detail_historic: pd.Series | None = None,
    road_type: pd.Series | None = None,
) -> pd.Series:
    """Classify collisions as ``"junction"`` or ``"not junction"`` (R ``junction_status()``).

    In DfT STATS19 data, ``junction_detail`` code 0 ("Not at junction or within
    20 metres") also covers roundabouts, mini-roundabouts, and slip roads, which
    puts ~113,000 junction collisions (2015–2023) in the non-junction group when
    filtering on ``junction_detail`` alone (see ``ropensci/stats19#328``).

    Uses ``junction_detail_historic`` where known, falling back to
    ``junction_detail`` and ``road_type`` (roundabout / slip road). Works on
    both raw numeric/string codes and formatted text labels.
    """
    idx = junction_detail.index
    hist = (
        junction_detail_historic
        if junction_detail_historic is not None
        else pd.Series([pd.NA] * len(idx), index=idx, dtype="object")
    )
    rt = (
        road_type
        if road_type is not None
        else pd.Series([pd.NA] * len(idx), index=idx, dtype="object")
    )

    historic_not_junction = _match_stats19_code(hist, "junction_detail_historic", {0})
    historic_junction = _match_stats19_code(
        hist, "junction_detail_historic", {1, 2, 3, 5, 6, 7, 8, 9}
    )
    historic_known = historic_not_junction | historic_junction

    new_junction = _match_stats19_code(junction_detail, "junction_detail", {13, 16, 17, 18, 19})
    new_zero = _match_stats19_code(junction_detail, "junction_detail", {0})
    roundabout_or_slip = _match_stats19_code(rt, "road_type", {1, 7})

    out = pd.Series([None] * len(idx), index=idx, dtype="object")
    out.loc[~historic_known & new_zero & ~roundabout_or_slip] = "not junction"
    out.loc[~historic_known & new_zero & roundabout_or_slip] = "junction"
    out.loc[~historic_known & new_junction] = "junction"
    out.loc[historic_junction] = "junction"
    out.loc[historic_not_junction] = "not junction"
    return out
