from chemdataextractor.model import StringType, ListType, ModelType, Compound
from chemdataextractor.parse import R, I, W, Optional, merge, join, AutoSentenceParser, AutoTableParser
from chemdataextractor.doc import Sentence, Heading, Paragraph, Document
from model_piezoelectric.PiezoVoltageModel import DielectricLossPercent
from model_piezoelectric.PiezoVoltageModel import PiezoStrainCoeff2
from model_piezoelectric.PiezoVoltageModel import PiezoStrainCoeff
from model_piezoelectric.PiezoVoltageModel import PiezoCoupling
from model_piezoelectric.PiezoVoltageModel import CoericiveElectricField
from model_piezoelectric.PiezoVoltageModel import Polarisation
from model_piezoelectric.PiezoVoltageModel import DielectricConstant
from model_piezoelectric.PiezoVoltageModel import MechanicalQualityFactor
from model_piezoelectric.PiezoVoltageModel import PiezoCouplingPercent
from model_piezoelectric.PiezoVoltageModel import DielectricLoss
from chemdataextractor.model import CurieTemperature

from chemdataextractor.relex.snowball import Snowball
from chemdataextractor.parse.template import QuantityModelTemplateParser, MultiQuantityModelTemplateParser
from pprint import pprint
from lxml import etree
from chemdataextractor.doc.text import Citation, Footnote, Caption
import json
import importlib.resources
import os
import threading
import datetime
import signal
import unicodedata

import re
import argparse

from typing import Dict, Any, Optional, Pattern, Type
from contextlib import contextmanager
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent

class SentenceTimeoutError(Exception):
    pass

def _alarm_handler(signum, frame):
    raise SentenceTimeoutError("Sentence extraction timed out")

@contextmanager
def time_limit(seconds: int):
    """Hard timeout using SIGALRM (POSIX only), nested-safe."""
    # Windows does not support SIGALRM reliably; on macOS/Linux this works.
    if os.name != "posix" or not hasattr(signal, "SIGALRM"):
        yield
        return

    old_handler = signal.getsignal(signal.SIGALRM)
    old_timer = signal.getitimer(signal.ITIMER_REAL)
    try:
        signal.signal(signal.SIGALRM, _alarm_handler)
        signal.setitimer(signal.ITIMER_REAL, float(seconds))
        yield
    finally:
        # Restore previous timer (supports nested timeouts)
        try:
            signal.setitimer(signal.ITIMER_REAL, old_timer[0], old_timer[1])
        except Exception:
            signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old_handler)


# Units that belong to other properties (used to reject false positives for dimensionless properties).
# We only reject when these units are directly paired with a raw value entity.
FORBIDDEN_UNITS_FOR_DIMENSIONLESS_REGEX = (
    r"(?:"
    r"%|percent"
    r"|pC\s*/\s*N|pC\s*·\s*N\s*[\-−–]\s*1|pC\s*N\s*\^\s*[\-−–]?1"
    r"|pm\s*/\s*V|pm\s*V\s*[\-−–]\s*1"
    r"|kV\s*/\s*cm|kV\s*cm\s*[\-−–]\s*1|kV\s*/\s*mm|V\s*/\s*mm|V\s*/\s*cm"
    r"|°\s*C|°C|deg\s*C|degrees?\s*C|\bK\b|Kelvin"
    r"|C\s*/\s*m\s*\^?\s*2|C\s*m\s*[\-−–]\s*2|C/m\^?2"
    r"|μC\s*/\s*cm\s*\^?\s*2|uC\s*/\s*cm\s*\^?\s*2|μC/cm\^?2|uC/cm\^?2"
    r")"
)

# kp anchors
KP_SPECIFIER_NEAR_VALUE_REGEX = r"(?:\bkp\b|\bk\s*[_\-]?\s*p\b|kₚ)"

# other common specifiers that appear in the same “property list” sentences
OTHER_PROPERTY_SPECIFIER_NEAR_VALUE_REGEX = (
    r"(?:"
    r"tan\s*(?:δ|delta)|tanδ|tg\s*(?:δ|delta)|tgδ|loss\s+tangent|dissipation\s+factor|dielectric\s+loss|"
    r"\bQm\b|\bQM\b|mechanical\s+quality(?:\s+factor)?|"
    r"dielectric\s+constant|relative\s+permittivity|permittivity|(?:[εϵɛ]\s*[_-]?\s*r)|(?:[εϵɛ]ᵣ)|epsilon\s*[_-]?\s*r|"
    r"\bT\s*[_-]?\s*c\b|\bTc\b|\bTC\b|\bd\s*[_-]?\s*\d{2}\b|\bd33\b"
    r")"
)

# Dimensionless specifiers that can confuse each other in crowded property lists.
# Used inside `phrase_filter_dimensionless` to reject ambiguous contexts.
DIMENSIONLESS_SPECIFIER_GUARDS = {
    # kp (dimensionless coupling)
    "kp": r"(?:\bkp\b|\bk\s*[_\-]?\s*p\b|kₚ)",
    # mechanical quality factor
    "Qm": r"(?:\bQm\b|\bQM\b|mechanical\s+quality(?:\s+factor)?|mechanical\s+quality\s+factor)",
    # dielectric constant (relative permittivity)
    "epsr": r"(?:dielectric\s+constant|relative\s+permittivity|relative\s+dielectric\s+constant|permittivity|dielectric\s+permittivity|(?:[εϵɛ]\s*[_-]?\s*r)|(?:[εϵɛ]ᵣ)|epsilon\s*[_-]?\s*r)",
    # dielectric loss / loss tangent (dimensionless)
    "tan_delta": r"(?:tan\s*(?:δ|delta)|tan\s*δ|tanδ|tg\s*(?:δ|delta)|tg\s*δ|tgδ|loss\s+tangent|dissipation\s+factor|dielectric\s+loss|\bDF\b|\bDf\b|\bD[_\-]?f\b|ε″|ε''|ε\")",
}

# -----------------------------
# Property registry
# -----------------------------
# NOTE:
# - `model` must be the CDE Model class for that property.
# - `category` controls which Snowball phrase list to use.
# - `specifier_regex` should match property mentions.
# - Optional `unit_regex` can gate sentences by unit presence.
# - `filter_tag` is the historical suffix used by your filtered DOI files.
#   Example: dielectricloss_percent currently uses "dielectricloss" in filename.

PROPERTY_REGISTRY: Dict[str, Dict[str, Any]] = {
    # Implemented model
    "dielectricloss_percent": {
        "model": DielectricLossPercent,
        "category": "hybrid",  # shares Polarisation_list.pkl
        "specifier_regex": r"(?:\bdielectric\s+loss(?:es)?\b|\bloss\s+tangent(?:s)?\b|\bdissipation\s+factor(?:s)?\b|\btan\s*(?:δ|delta)\b|tan\s*δ|tanδ|\btg\s*(?:δ|delta)\b|tg\s*δ|tgδ|\bDF\b|\bDf\b|\bD[_\-]?f\b|ε″|ε''|ε\")",
        # For percent-style values, optional unit gating can help reduce false positives.
        # Leave None if you prefer specifier-only gating.
        "unit_regex": r"%|percent",
        "filter_tag": "dielectricloss",  # legacy filtered DOI filename uses this
    },

    "dielectricloss": {
        "model": DielectricLoss,
        "category": "dimensionless",
        "specifier_regex": r"(?:\bdielectric\s+loss(?:es)?\b|\bloss\s+tangent(?:s)?\b|\bdissipation\s+factor(?:s)?\b|\btan\s*(?:δ|delta)\b|tan\s*δ|tanδ|\btg\s*(?:δ|delta)\b|tg\s*δ|tgδ|\bDF\b|\bDf\b|\bD[_\-]?f\b|ε″|ε''|ε\")",
        "unit_regex": None,
        "filter_tag": "dielectricloss",
    },



    "dij": {
        "model": PiezoStrainCoeff,
        "category": "with_dimension",  # shares Polarisation_list.pkl
        "specifier_regex": (
            r"\b(?:"
            r"dij"
            r"|d\s*[_\-]?\s*\d{2}"
            r"|piezoelectric\s+strain\s+coefficient[s]?"
            r"|piezoelectric\s+strain\s+constant[s]?"
            r")\b"
        ),
        "unit_regex": (
            r"(?<!\w)"
            r"[+\-−–±]?\s*\d+(?:\.\d+)?"
            r"(?:\s*×\s*10\s*[\^]?\s*[+\-−–]?\d+)?"
            r"\s*(?:"
            r"pC\s*/\s*N"
            r"|pC\s*·\s*N\s*[\-−–]\s*1"
            r"|pC\s*N\s*\^\s*[\-−–]?1"
            r")\b"
        ),
        "filter_tag": "dij",
    },

    "dij_2": {
        "model": PiezoStrainCoeff2,
        "category": "with_dimension",  # shares Polarisation_list.pkl
        "specifier_regex": (
            r"\b(?:"
            r"dij"
            r"|d\s*[_\-]?\s*\d{2}"
            r"|piezoelectric\s+strain\s+coefficient[s]?"
            r"|piezoelectric\s+coefficient[s]?"
            r"|piezoelectric\s+strain\s+constant[s]?"
            r"|piezoelectric\s+constant[s]?"
            r")\b"
        ),
        "unit_regex": (
            r"(?<!\w)"
            r"[+\-−–±]?\s*\d+(?:\.\d+)?"
            r"(?:\s*×\s*10\s*[\^]?\s*[+\-−–]?\d+)?"
            r"\s*(?:"
            r"pm\s*/\s*V"
            r"|pm\s*·\s*V\s*[\-−–]\s*1"
            r"|pm\s*V\s*\^\s*[\-−–]?1"
            r")\b"
        ),
        "filter_tag": "dij_2",
    },

    "kp": {
        "model": PiezoCoupling,
        "category": "dimensionless",
        "specifier_regex": (
            r"(?:\bkp\b|\bk\s*[_\-]?\s*p\b|kₚ|piezoelectric\s+coupling|electromechanical\s+coupling|planar\s+(?:electromechanical|piezoelectric)\s+coupling)"
            ),
        "unit_regex": None,
        "filter_tag": "kp",
    },

    "kp_percent": {
        "model": PiezoCouplingPercent,
        "category": "hybrid",
        "specifier_regex": (
            r"(?:\bkp\b|\bk\s*[_\-]?\s*p\b|kₚ|piezoelectric\s+coupling|electromechanical\s+coupling|planar\s+(?:electromechanical|piezoelectric)\s+coupling)"
        ),
        "unit_regex": r"%|percent",
        "filter_tag": "kp_percent",
    },

    "Ec": {
        "model": CoericiveElectricField,
        "category": "with_dimension",  # shares Polarisation_list.pkl
        "specifier_regex": (
            r"(?:"
            r"\bcoercive\s+field\b"
            r"|\bcoercive\s+electric\s+field\b"
            r"|\bE\s*[_\-]?\s*c\b"
            r"|\bEc\b"
            r")"
        ),
        "unit_regex": (
            r"(?:"
            r"kV\s*/\s*cm"
            r"|kV\s*cm\s*(?:\^\s*[-−⁻]?\s*1|[-−⁻]\s*1)"
            r"|kV\s*·\s*cm\s*(?:\^\s*[-−⁻]?\s*1|[-−⁻]\s*1)"
            r")"
        ),
        "filter_tag": "Ec",
    },

    "TC": {
        "model": CurieTemperature,
        "category": "with_dimension",  # shares Polarisation_list.pkl
        "specifier_regex": (
            r"(?:"
            r"\bcurie\s+temperature\b"
            r"|\bcurie\s+point\b"
            r"|\bT\s*[_\-]?\s*c\b"
            r"|\bTc\b"
            r"|\bT\s*[_\-]?\s*C\b"
            r")"
        ),
        "unit_regex": (
            r"(?<!\w)(?:~|≈|about|around)?\s*[+\-−–±]?\s*"
            r"\d{1,4}(?:\.\d+)?"
            r"(?:\s*[–—-]\s*\d{1,4}(?:\.\d+)?)?"
            r"(?:\s*±\s*\d{1,3}(?:\.\d+)?)?"
            r"\s*(?:°\s*C|°C|degC|degrees?\s*C|\bK\b|Kelvin)\b"
        ),
        "filter_tag": "TC",
    },

    "polarisation": {
        "model": Polarisation,
        "category": "with_dimension",  # shares Polarisation_list.pkl
        # Specifiers from your CDE parse expressions:
        # I("Pr") | I("Ps") | I("2Pr") | I("2Ps") | I("Pmax") | I("P_max") | I("P_r") | I("P_s")
        # | (R('[Rr]emanent') + I('polarization')) | (R('[Ss]aturation') + I('polarization'))
        #
        # NOTE: main() compiles with IGNORECASE globally; we use (?-i:...) groups to keep the short tokens
        # case-sensitive (so we don't match the common English bigram "pr").
        "specifier_regex": (
            r"(?:"
            r"(?-i:\bPr\b)"
            r"|(?-i:\bPs\b)"
            r"|(?-i:\b2Pr\b)"
            r"|(?-i:\b2Ps\b)"
            r"|(?-i:\bPmax\b)"
            r"|(?-i:\bP_max\b)"
            r"|(?-i:\bP_r\b)"
            r"|(?-i:\bP_s\b)"
            r"|\bremanent\s+polarization\b"
            r"|\bsaturation\s+polarization\b"
            r")"
        ),
        "unit_regex": (
            r"(?:"
            r"[µμu]\s*C\s*/\s*cm\s*(?:\^?\s*2|²)"
            r"|[µμu]\s*C\s*cm\s*(?:[-−⁻]\s*(?:\^?\s*2|2|²))"
            r")"
        ),
        "filter_tag": "polarisation",
    },

    "epsr": {
        "model": DielectricConstant,
        "category": "dimensionless",  # uses MechanicalQualityFactor_list.pkl
        "specifier_regex": (
            r"(?:dielectric\s+constant|relative\s+permittivity|relative\s+dielectric\s+constant|"
            r"permittivity|dielectric\s+permittivity|"
            r"(?:[εϵɛ]\s*[_-]?\s*r)|(?:[εϵɛ]ᵣ)|(?:epsilon\s*[_-]?\s*r))"
        ),
        "unit_regex": None,
        "filter_tag": "epsr",
    },

    "Qm": {
        "model": MechanicalQualityFactor,
        "category": "dimensionless",  # uses MechanicalQualityFactor_list.pkl
        "specifier_regex": (
            r"(?:\bQm\b|mechanical\s+quality\s+factor|mechanical\s+quality|\bQM\b)"
        ),
        "unit_regex": None,
        "filter_tag": "Qm",
    },


}


def get_phrase_list_path(category: str) -> str:
    """Map category to the Snowball phrase list (pkl) path."""
    # with_dimension + hybrid share the same phrase list
    if category in {"with_dimension", "hybrid"}:
        return str(PROJECT_ROOT / "Snowball_model" / "Polarisation_list.pkl")
    if category == "dimensionless":
        return str(PROJECT_ROOT / "Snowball_model" / "MechanicalQualityFactor.pkl")
    raise ValueError(f"Unknown category: {category}")


def build_snowball_for_property(model_cls, category: str):
    """Build and attach a Snowball parser to the given model class."""
    pkl_path = get_phrase_list_path(category)
    # Property-specific filters:
    # - kp_percent must be strict (percent values only when kp is the local anchor)
    # - dimensionless properties must be property-aware so they don't steal each other's values
    if model_cls is PiezoCouplingPercent:
        pf = phrase_filter_kp_percent

    elif model_cls is PiezoCoupling:
        pf = phrase_filter_kp_dimensionless

    elif model_cls is MechanicalQualityFactor:
        pf = phrase_filter_qm_dimensionless

    elif model_cls is DielectricConstant:
        pf = phrase_filter_epsr_dimensionless

    elif model_cls is DielectricLoss:
        pf = phrase_filter_dielectricloss_dimensionless

    else:
        # default behavior
        pf = phrase_filter_dimensionless if category == "dimensionless" else phrase_filter

    sb = Snowball(model_cls, tc=1, tsim_h=1, phrase_filter=pf)
    sb.import_from_list(path=pkl_path)
    sb.cluster_all()
    model_cls.parsers = [sb]
    return sb


def phrase_filter(phrase):
    """Generic phrase-level cleaning.

    Designed to be shared across multiple properties. It filters out:
    - inequality/negative values (e.g. '<', '>', '-' variants)
    - 'by <number><unit>' delta-style statements
    - 'shift/difference/increase of <number><unit>' delta contexts
    - comparative contexts around compound mentions

    NOTE: This is heuristic. Individual properties can still override with
    a property-specific filter later if needed.
    """

    # Precompute tokens for quick access
    toks = getattr(phrase, "sentence_tokens", []) or []

    for i, entity in enumerate(getattr(phrase, "entities", []) or []):
        tag = getattr(entity, "tag", "") or ""
        text = getattr(entity, "text", "") or ""

        # Any raw value tag
        if tag.endswith("__raw_value"):
            # contains '<' or '>', or any minus-like sign (negative/inequality)
            if re.search(r"[<>\-−–]", text):
                return False

            # 'by' within the previous 2 tokens (delta statement)
            start = getattr(entity, "start", 0) or 0
            if start >= 2:
                if "by" in toks[start - 2:start]:
                    return False
            else:
                if "by" in toks[0:start]:
                    return False

            # If the next entity looks like units, check local delta/comparison context
            if i + 1 < len(phrase.entities):
                next_tag = getattr(phrase.entities[i + 1], "tag", "") or ""
                next_end = getattr(phrase.entities[i + 1], "end", None)

                if next_tag.endswith("__raw_units"):
                    # shift/difference/raise/increase/decrease of <value><unit>
                    if start >= 2:
                        window = " ".join(toks[start - 2:start])
                        if re.search(r"(shift|difference|raise|increase|decrease)\s+of", window, flags=re.IGNORECASE):
                            return False
                        if re.search(r"(less\s+than|below)", window, flags=re.IGNORECASE):
                            return False

                    # unit followed by comparative/adjectival token
                    if isinstance(next_end, int) and next_end < len(toks):
                        if toks[next_end] in [
                            "less", "more", "higher", "wider", "narrower", "larger",
                            "smaller", "lower", "increase", "decrease"
                        ]:
                            return False

        elif tag == "compound__names":
            start = getattr(entity, "start", 0) or 0
            end = getattr(entity, "end", 0) or 0

            # higher/wider/... than that/those of (comparative statements)
            if start >= 5:
                if re.search(
                    r"(higher|wider|narrower|greater|larger|smaller|lower|less|more)\s+than\s+(those|that)\s+of\s+other",
                    " ".join(toks[start - 5:start]),
                    flags=re.IGNORECASE,
                ):
                    return False

            if start >= 4:
                if re.search(
                    r"(higher|wider|narrower|greater|larger|smaller|lower|less|more)\s+than\s+(that|those)\s+of",
                    " ".join(toks[start - 4:start]),
                    flags=re.IGNORECASE,
                ):
                    return False
                if re.search(
                    r"with\s+the\s+(increasing|decreasing|raising|addition|doping|incorporation(s)?)\s+of",
                    " ".join(toks[start - 4:start]),
                    flags=re.IGNORECASE,
                ):
                    return False

            if start >= 3:
                if re.search(
                    r"with\s+the\s+(increasing|decreasing|raising|addition|doping|incorporation(s)?)",
                    " ".join(toks[start - 3:start]),
                    flags=re.IGNORECASE,
                ):
                    return False

            if start >= 2:
                if re.search(
                    r"with\s+(increasing|decreasing|raising|addition|doping|incorporation(s)?)",
                    " ".join(toks[start - 2:start]),
                    flags=re.IGNORECASE,
                ):
                    return False
                if re.search(
                    r"(increasing|increase|decreasing|decrease|raising|addition(s)?|doping|dope|incorporation(s)?)\s+(of|in|on)",
                    " ".join(toks[start - 2:start]),
                    flags=re.IGNORECASE,
                ):
                    return False

            if start >= 1:
                if re.search(
                    r"(increasing|increase|decreasing|decrease|raising|addition|doping|containing)",
                    " ".join(toks[start - 1:start]),
                    flags=re.IGNORECASE,
                ):
                    return False

            # trailing tokens after compound mention
            if end >= 2:
                if re.search(
                    r"(is|was|are|were|be|being)\s+(increased|decreased|raised|added|doped|contained)",
                    " ".join(toks[start:end + 2]),
                    flags=re.IGNORECASE,
                ):
                    return False

            if end >= 1:
                if re.search(
                    r"(doping|addition|raising|increasing|decreasing)",
                    " ".join(toks[start:end + 1]),
                    flags=re.IGNORECASE,
                ):
                    return False

            if end < len(toks):
                # compound + phase
                if toks[end] == "phase":
                    return False

    return True



# Phrase filter for dimensionless properties
def phrase_filter_dimensionless(phrase):
    """Phrase filter for *dimensionless* properties.

    Goal: keep the generic cleaning from `phrase_filter`, but additionally reject
    phrases where a raw numeric value is actually a figure/table index, a multiplier,
    or is locally associated with units that belong to other properties.

    This is applied at Snowball phrase level.
    """

    # First apply the generic filter.
    if not phrase_filter(phrase):
        return False

    forbidden_units_re = re.compile(FORBIDDEN_UNITS_FOR_DIMENSIONLESS_REGEX, flags=re.IGNORECASE)

    # Convenience
    toks = getattr(phrase, 'sentence_tokens', []) or []

    prev_block_tokens = ['by', 'Fig', 'Figs', 'Figure', 'Figures', 'Table', 'fig', 'figs', 'figure', 'figures', 'table', 'eq', 'Eq', 'equation', 'Equation']

    bad_unit_tokens = [
        'times', 'x', '×',
        # frequency
        'Hz', 'kHz', 'MHz', 'GHz',
        # temperature
        'K', 'Kelvin', '°C', '℃', 'degC',
        # voltage / field (common confounders)
        'V', 'mV', 'kV', 'MV',
        # percent / composition style
        '%', 'wt%', 'mol%', 'at%', 'ppm', 'ppb',
        # time
        's', 'ms', 'µs', 'us', 'ns', 'min', 'h', 'hr',
        # length
        'm', 'cm', 'mm', 'µm', 'um', 'nm',
        # pressure / stress
        'Pa', 'kPa', 'MPa', 'GPa'
    ]

    entities = getattr(phrase, "entities", []) or []
    for i, entity in enumerate(entities):
        tag = getattr(entity, "tag", "") or ""

        # Only care about raw numeric values.
        if not tag.endswith("__raw_value"):
            continue

        # contains '<' or '>', or is negative-like
        if re.search(r'[<>\-−–]', getattr(entity, 'text', '') or ''):
            return False

        # reject contexts like: 'by <value>', 'Fig <value>', 'Table <value>'
        start = getattr(entity, 'start', 0) or 0
        if start >= 2:
            # print(toks[start - 2:start])
            for block_tok in prev_block_tokens:
                if block_tok in toks[start - 2:start]:
                    return False
        else:
            if any(t in prev_block_tokens for t in (toks[0:start] if toks else [])):
                return False

        # reject if unit-like tokens appear immediately around the value
        end = getattr(entity, 'end', start) or start
        before = toks[max(0, start - 3):start] if toks else []
        after = toks[end:min(len(toks), end + 4)] if toks else []
        if any(t in bad_unit_tokens for t in (before + after)):
            return False

        # If the next entity is units and matches forbidden list, reject.
        if i + 1 < len(entities):
            next_ent = entities[i + 1]
            next_tag = getattr(next_ent, "tag", "") or ""
            if next_tag.endswith("__raw_units"):
                unit_text = getattr(next_ent, "text", "") or ""
                if forbidden_units_re.search(unit_text):
                    return False

    return True

# ------------------------------
# Property-aware, picklable dimensionless filters (NO closures)
# ------------------------------

_DIM_KP_RE = re.compile(DIMENSIONLESS_SPECIFIER_GUARDS["kp"], flags=re.IGNORECASE)
_DIM_QM_RE = re.compile(DIMENSIONLESS_SPECIFIER_GUARDS["Qm"], flags=re.IGNORECASE)
_DIM_EPSR_RE = re.compile(DIMENSIONLESS_SPECIFIER_GUARDS["epsr"], flags=re.IGNORECASE)
_DIM_TAN_RE = re.compile(DIMENSIONLESS_SPECIFIER_GUARDS["tan_delta"], flags=re.IGNORECASE)


def _local3(tokens, start):
    return " ".join(tokens[max(0, start - 3):start])


def phrase_filter_kp_dimensionless(phrase):
    if not phrase_filter_dimensionless(phrase):
        return False
    toks = getattr(phrase, "sentence_tokens", []) or []
    for ent in getattr(phrase, "entities", []) or []:
        tag = getattr(ent, "tag", "") or ""
        if not tag.endswith("__raw_value") or not tag.endswith("__raw_unit"):
            continue
        start = getattr(ent, "start", 0) or 0
        w = _local3(toks, start)
        # If the value is locally anchored to other properties, kp must not steal it.
        if _DIM_QM_RE.search(w) or _DIM_EPSR_RE.search(w) or _DIM_TAN_RE.search(w):
            return False
        # # Require kp anchor locally.
        # if not _DIM_KP_RE.search(w):
        #     return False
    return True


def phrase_filter_qm_dimensionless(phrase):
    if not phrase_filter_dimensionless(phrase):
        return False
    toks = getattr(phrase, "sentence_tokens", []) or []
    for ent in getattr(phrase, "entities", []) or []:
        tag = getattr(ent, "tag", "") or ""
        if not tag.endswith("__raw_value") or not tag.endswith("__raw_unit"):
            continue
        start = getattr(ent, "start", 0) or 0
        w = _local3(toks, start)
        if _DIM_KP_RE.search(w) or _DIM_EPSR_RE.search(w) or _DIM_TAN_RE.search(w):
            return False
        # if not _DIM_QM_RE.search(w):
        #     return False
    return True


def phrase_filter_epsr_dimensionless(phrase):
    if not phrase_filter_dimensionless(phrase):
        return False
    toks = getattr(phrase, "sentence_tokens", []) or []
    for ent in getattr(phrase, "entities", []) or []:
        tag = getattr(ent, "tag", "") or ""
        if not tag.endswith("__raw_value") or not tag.endswith("__raw_unit"):
            continue
        start = getattr(ent, "start", 0) or 0
        w = _local3(toks, start)
        if _DIM_KP_RE.search(w) or _DIM_QM_RE.search(w) or _DIM_TAN_RE.search(w):
            return False
        # if not _DIM_EPSR_RE.search(w):
        #     return False
    return True


def phrase_filter_dielectricloss_dimensionless(phrase):
    if not phrase_filter_dimensionless(phrase):
        return False
    toks = getattr(phrase, "sentence_tokens", []) or []
    for ent in getattr(phrase, "entities", []) or []:
        tag = getattr(ent, "tag", "") or ""
        if not tag.endswith("__raw_value") or tag.endswith("__raw_unit"):
            continue
        start = getattr(ent, "start", 0) or 0
        w = _local3(toks, start)
        if _DIM_KP_RE.search(w) or _DIM_QM_RE.search(w) or _DIM_EPSR_RE.search(w):
            return False
        # if not _DIM_TAN_RE.search(w):
        #     return False
    return True

def phrase_filter_kp_percent(phrase):
    """Strict phrase filter for PiezoCouplingPercent (kp_percent).

    - kp_percent must NOT steal tanδ/Qm/etc percent values.
    - Only accept a percent value if kp is the local anchor right before it.
    """
    if not phrase_filter(phrase):
        return False

    toks = getattr(phrase, "sentence_tokens", []) or []
    entities = getattr(phrase, "entities", []) or []

    for i, ent in enumerate(entities):
        tag = getattr(ent, "tag", "") or ""
        if not tag.endswith("__raw_value"):
            continue

        # Only enforce this logic when the next entity is percent units,
        # and that unit is truly adjacent to THIS value (not a later value).
        if i + 1 >= len(entities):
            continue
        next_ent = entities[i + 1]
        next_tag = getattr(next_ent, "tag", "") or ""
        if not next_tag.endswith("__raw_units"):
            continue

        unit_text = getattr(next_ent, "text", "") or ""
        if not re.search(r"%|percent", unit_text, flags=re.IGNORECASE):
            continue

        start = getattr(ent, "start", 0) or 0
        end = getattr(ent, "end", start) or start
        unit_start = getattr(next_ent, "start", None)

        # Require unit entity to be right after the value entity (allow max 1 punctuation token between).
        # This prevents: "kp = 0.57, tanδ = 90 %" from attaching % to 0.57.
        if not isinstance(unit_start, int):
            return False
        gap = unit_start - end
        if gap < 0 or gap > 2:
            # unit too far away -> likely belongs to another number
            return False
        if gap == 2:
            mid_tok = toks[end] if end < len(toks) else ""
            if mid_tok not in {",", ";", ")", "]"}:
                return False

        # Ensure there is no other raw_value entity between this value and the unit.
        for j in range(i + 1, len(entities)):
            ent_j = entities[j]
            tag_j = getattr(ent_j, "tag", "") or ""
            if tag_j.endswith("__raw_value"):
                s_j = getattr(ent_j, "start", -1)
                if isinstance(s_j, int) and s_j < unit_start:
                    return False
                break

        # kp must be the local anchor right before the value (tight window)
        local3 = " ".join(toks[max(0, start - 3):start])
        # if not re.search(KP_SPECIFIER_NEAR_VALUE_REGEX, local3, flags=re.IGNORECASE):
        #     return False

        # if local context indicates another property, reject
        if re.search(OTHER_PROPERTY_SPECIFIER_NEAR_VALUE_REGEX, local3, flags=re.IGNORECASE):
            return False

    return True


class Extractor():
    """Class that extracts a document and saves records in JSON format."""

    def __init__(self, paper_root, models):
        """
        Initalise the class with the directory and name of the document, the models to extract, and the save directory.
        :param str paper_root: directory that stores the paper.
        :param str save_root: directory that the JSON results are written into.
        :param str filename: The name of output file name.
        :param list[chemdataextractor.models.BaseModel] models: list of ChemDataExtractor models to extract.
        """
        self.dic = None
        self.paper_root = paper_root
        self.models = models
        self.count = 0

    def is_incomplete_paper(self, fstring):
        """
        Method that check if a document is complete.
        :param str fstring: document in plain text string.
        :returns: if the document is complete or not.
        :rtype: Boolean.
        """
        print('Checking completeness.')
        if "(Note: The full text of this document is currently only available in the" in fstring:
            # RSC case
            return True
        elif "<xocs:rawtext" in fstring:
            # Elsevier case
            return True
        return False

    def load_document(self, file):
        """
        Method that load a document into a chemdataextractor.doc.Document object.
        :param str file: path to the document.
        :returns: the Document object and if the document is incomplete.
        :rtype: chemdataextractor.doc.Document, Boolean
        """

        d = Document.from_file(file)
        incomplete = False
        with open(file, encoding="utf8") as f:
            fstring = f.read()
        if self.is_incomplete_paper(fstring):
            incomplete = True

        return d, incomplete

    def extraction(self, file):
        """
        Method that load a extract records from a document and save them in JSON.
        :param str file: path to the document.
        """

        print(f'Attempting to extract {file}.')

        if True:
            doc, incomplete = self.load_document(os.path.join(self.paper_root, file))

            if incomplete:
                print(f'{file} is incomplete!')
                return

            else:
                print(f"{file} is complete, extracting.")
                doc_start_time = datetime.datetime.now()
                print(f'Starting at {doc_start_time}.')

                try:
                    doi = doc.metadata.doi
                except Exception:
                    # Metadata can be empty or missing depending on source
                    print("MetaData is Empty.")
                    doi = getattr(file, "name", str(file))

                doc.models = self.models
                doc.skip_elements = [Citation, Footnote, Caption]
                # signal.alarm(10)
                rough = doc.records

                records = []
                for r in rough:
                    self.dic = r.serialize()
                    self.dic['doi'] = doi
                    self.dic['record_method'] = r.record_method
                    # Optional metadata fields (filled by runner when available)
                    if hasattr(self, "year") and self.year is not None:
                        self.dic['year'] = str(self.year)
                    if hasattr(self, "property_name") and self.property_name is not None:
                        self.dic['property_name'] = str(self.property_name)
                    if hasattr(self, "paper_index") and self.paper_index is not None:
                        self.dic['paper_index'] = int(self.paper_index)
                    records.append(self.dic)
                    self.count += 1

                doc_end_time = datetime.datetime.now()
                print(f'Finished at {doc_end_time}.')

                pprint(f"{self.count} records in total")
                pprint(f"{file} extracted.")
                pprint(f'spent time taken: {doc_end_time - doc_start_time}')
                pprint(records)

                return records

    def extraction_with_timeout(self, file, timeout=2400):
        """
        Method that extracts records from a document with a time limit.
        :param str file: path to the document.
        :param int timeout: maximum time allowed for extraction in seconds.
        """

        def target():
            self.records = self.extraction(file)
            self.finished.set()

        self.finished = threading.Event()
        thread = threading.Thread(target=target)
        thread.start()
        finished = self.finished.wait(timeout)

        if not finished:
            print(f"Extraction of {file} timed out!")
            return None
        else:
            return self.records

    def sanitize(self, s: str) -> str:
        # standardize Unicode
        s = unicodedata.normalize("NFC", s)
        # Common invisible blank
        s = s.replace("\u00A0", " ")  # NBSP
        s = s.replace("\u202F", " ")
        s = s.replace("\u2009", " ")  # thin space
        s = s.replace("\u200A", " ")
        s = s.replace("\u200B", "")  # zero-width space
        # ASCII slash
        s = s.replace("\u2010", "-").replace("\u2011", "-").replace("\u2013", "-").replace("\u2014", "-")
        s = s.replace("∕", "/").replace("／", "/")
        # multiple space
        s = re.sub(r"\s+", " ", s).strip()
        return s

    def debug_repr(self, s: str) -> str:
        # debug codepoints
        codes = " ".join(f"U+{ord(c):04X}" for c in s)
        return f"[SANITIZED='{s}']\n[CODES={codes}]"

    def should_skip_long_sentence(self, text: str) -> bool:
        """Heuristic guard to avoid BERT(512) crashes in the CDE BERT-CRF tagger.

        We avoid calling `s.records` on extremely long sequences that can exceed
        the transformer positional limit after tokenization.
        """
        # Very long strings or very high whitespace-token counts are high risk.
        # (CDE tokenization can explode on some XML/text artifacts.)
        if not text:
            return True
        if len(text) > 4000:
            return True
        if len(text.split()) > 450:
            return True
        return False

    def slice_sentences(self, file, model_cls, specifier_pattern: Pattern, year: str, property_name: str, paper_index: int, unit_pattern: Optional[Pattern] = None):
        document_file, incomplete = self.load_document(os.path.join(self.paper_root, file))
        doi_ = document_file.metadata.doi
        result_list = []
        count = 0
        print("starting: ", doi_)
        start_time = datetime.datetime.now()
        print(f'Starting at {start_time}.')
        for p in document_file.paragraphs:
            for s in p.sentences:
                t = self.sanitize(s.text)
                has_specifier = bool(specifier_pattern.search(t))

                if not has_specifier:
                    continue

                if unit_pattern is not None and not unit_pattern.search(t):
                    continue

                # check if sentence is found 21jan26
                # print("Found sentence:")
                # print(s)

                # Heuristic guard to avoid BERT positional-embedding limit (512) crashes
                # from the BERT-CRF tagger when a "sentence" becomes too long after tokenization.
                if self.should_skip_long_sentence(t):
                    continue

                # keep the original char-offset guard as a secondary safety net
                if (s.end - s.start) > 600:
                    continue

                try:
                    # Sentence-level hard timeout: if a single sentence takes too long to tag/parse,
                    # skip it and continue.
                    with time_limit(120):
                        s_local = Sentence(t)
                        s_local.add_models([model_cls])
                        rough = s_local.records

                except SentenceTimeoutError:
                    print(f"[WARN] Skipping sentence due to >120s timeout: {doi_}")
                    continue

                except RuntimeError as e:
                    msg = str(e)
                    if "must match the size of tensor" in msg and "512" in msg:
                        print(f"[WARN] Skipping sentence due to BERT max length crash: {doi_}")
                        continue
                    raise

                except Exception as e:
                    print(f"[WARN] Skipping sentence due to parse/tagging error: {type(e).__name__}: {e}")
                    continue

                for r in rough:
                    result_dic = r.serialize()
                    if result_dic != []:
                        result_dic['doi'] = doi_
                        result_dic['method'] = r.record_method
                        result_dic['year'] = str(year)
                        result_dic['property_name'] = str(property_name)
                        result_dic['paper_index'] = int(paper_index)
                        result_list.append(result_dic)
                        count += 1
                        print(result_dic)
        model_key = getattr(model_cls, "__name__", str(model_cls))
        cleaned_list = [
            entry for entry in result_list
            if model_key in entry
               and isinstance(entry[model_key], dict)
               and 'compound' in entry[model_key]
               and isinstance(entry[model_key]['compound'], dict)
               and 'Compound' in entry[model_key]['compound']
        ]
        end_time = datetime.datetime.now()
        print(f'Finished at {end_time}.')
        print(f'spent time taken: {end_time - start_time}')
        print(f"Extracted {len(cleaned_list)} records from {doi_}")
        return cleaned_list




def save_results_independently(doi, result_list, result_folder):
    result_file = os.path.join(result_folder, f"{doi.replace('/', '_')}_results.json")
    with open(result_file, 'w') as f:
        json.dump(result_list, f, indent=4)
    pprint(f"results for {doi} saved to {result_file}.")

def get_dois_from_file(doi_file):
    if os.path.exists(doi_file):
        with open(doi_file, 'r') as f:
            return set([line.strip() for line in f])
    return set()

def ensure_file_exists(filename="processed_dois.txt"):
    parent = os.path.dirname(filename)
    if parent:
        os.makedirs(parent, exist_ok=True)  # create folders if missing
    if not os.path.exists(filename):
        open(filename, "w", encoding="utf-8").close()

def load_processed_dois(filename="processed_dois.txt"):
    ensure_file_exists(filename)
    with open(filename, "r", encoding="utf-8") as file:
        return set(line.strip() for line in file if line.strip())


def save_doi(doi, filename="processed_dois.txt"):
    with open(filename, "a", encoding="utf-8") as file:
        file.write(doi + "\n")


# ------------------------------
# Unified CLI runner
# ------------------------------

def resolve_doi_list_file(property_name: str, year: str, filter_tag: str) -> str:
    """Resolve the DOI list file path.

    Preferred new convention:
      Elsevier_paper/<property_name>/phrase_found_dois_<year>_<property_name>.txt

    Backward-compatible legacy convention:
      Elsevier_paper/<property_name>/phrase_found_dois_<year>_<filter_tag>.txt
    """
    preferred = f"Elsevier_paper/{property_name}/phrase_found_dois_{year}_{property_name}.txt"
    legacy = f"Elsevier_paper/{property_name}/phrase_found_dois_{year}_{filter_tag}.txt"

    if os.path.exists(preferred):
        return preferred
    if os.path.exists(legacy):
        return legacy

    # If neither exists, return preferred (caller will error with a clear message)
    return preferred


def main():
    parser = argparse.ArgumentParser(description="Unified CDE sentence parsing runner (Elsevier).")
    parser.add_argument("--property", dest="property_name", required=True, help="Property key, e.g. dielectricloss_percent")
    parser.add_argument(
        "--year",
        default="demo",
        help="Year folder, e.g. 2005, or a range like 2005-2025",
    )
    parser.add_argument("--start-index", type=int, default=0, help="Start index in DOI list")
    parser.add_argument("--timeout", type=int, default=2400, help="Per-DOI/article timeout in seconds (default 2400). If exceeded, the DOI is skipped.")
    parser.add_argument("--paper-root", default=None, help="Override paper root. Default: Elsevier_paper/elsevier_paper_<year>/")
    parser.add_argument("--paper-file", default=None, help="Run on a single local paper file instead of the DOI-list workflow.")
    parser.add_argument("--output-dir", default=None, help="Output directory for single-paper mode.")
    args = parser.parse_args()

    year_arg = str(args.year).strip()
    if "-" in year_arg:
        parts = [p.strip() for p in year_arg.split("-", 1)]
        y0 = int(parts[0])
        y1 = int(parts[1])
        if y1 < y0:
            raise ValueError(f"Invalid year range: {year_arg}")
        years = [str(y) for y in range(y0, y1 + 1)]
    else:
        years = [year_arg]

    property_name = str(args.property_name)

    if property_name not in PROPERTY_REGISTRY:
        raise ValueError(
            f"Unknown property '{property_name}'. Add it to PROPERTY_REGISTRY in this script. "
            f"Known keys: {list(PROPERTY_REGISTRY.keys())}"
        )

    cfg = PROPERTY_REGISTRY[property_name]
    model_cls = cfg["model"]
    category = cfg["category"]
    specifier_regex = cfg["specifier_regex"]
    unit_regex = cfg.get("unit_regex")
    filter_tag = cfg.get("filter_tag", property_name)

    # Build and attach Snowball parser to this property model
    build_snowball_for_property(model_cls, category)

    specifier_pattern = re.compile(specifier_regex, flags=re.IGNORECASE)
    unit_pattern = re.compile(unit_regex, flags=re.IGNORECASE) if unit_regex else None

    if args.paper_file:
        paper_path = Path(args.paper_file)
        if not paper_path.is_absolute():
            paper_path = (PROJECT_ROOT / paper_path).resolve()
        if not paper_path.exists():
            raise FileNotFoundError(f"Paper file not found: {paper_path}")

        output_dir = Path(args.output_dir) if args.output_dir else (PROJECT_ROOT / "outputs" / "raw" / property_name)
        if not output_dir.is_absolute():
            output_dir = (PROJECT_ROOT / output_dir).resolve()
        output_dir.mkdir(parents=True, exist_ok=True)

        extractor = Extractor(paper_root=str(paper_path.parent), models=[model_cls])
        extractor.year = year_arg
        extractor.property_name = property_name
        extractor.paper_index = 0

        with time_limit(int(args.timeout)):
            results_list = extractor.slice_sentences(
                paper_path.name,
                model_cls=model_cls,
                specifier_pattern=specifier_pattern,
                unit_pattern=unit_pattern,
                year=year_arg,
                property_name=property_name,
                paper_index=0,
            )

        output_file = output_dir / f"{paper_path.stem}_{property_name}_results.jsonl"
        with open(output_file, "w", encoding="utf-8") as f:
            for record in (results_list or []):
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
        print(f"Saved {len(results_list or [])} records to {output_file}")
        return

    processed_file = f"Elsevier_paper/{property_name}/processed_dois_elsevier_sentence_{property_name}.txt"
    no_data_file = f"Elsevier_paper/{property_name}/no_data_elsevier_sentence_{property_name}.txt"
    failed_file = f"Elsevier_paper/{property_name}/failed_dois_elsevier_sentence_{property_name}.txt"
    ensure_file_exists(processed_file)
    ensure_file_exists(no_data_file)
    ensure_file_exists(failed_file)

    start_index_first_year = int(args.start_index)

    for yi, year in enumerate(years):
        doi_file = resolve_doi_list_file(property_name, year, filter_tag)
        if not os.path.exists(doi_file):
            print(f"[WARN] DOI list file not found for year {year}: {doi_file} (skipping this year)")
            continue

        doi_list = [
            line.strip().replace('/', '_')
            for line in open(doi_file, 'r', encoding='utf-8')
            if line.strip()
        ]

        results_folder = f"evaluation_{property_name}/by_year/{year}/"
        os.makedirs(results_folder, exist_ok=True)

        paper_root = args.paper_root or f"Elsevier_paper/elsevier_paper_{year}/"

        i0 = start_index_first_year if yi == 0 else 0
        for idx in range(i0, len(doi_list)):
            doi = doi_list[idx]
            doi_xml = doi + '.xml'

            processed_doi = load_processed_dois(filename=processed_file)
            no_data_elsevier = load_processed_dois(filename=no_data_file)

            if doi in processed_doi:
                print(f'[{year}] DOI {doi} already processed, skipping.')
                continue
            if doi in no_data_elsevier:
                print(f'[{year}] DOI {doi} has no data from Elsevier, skipping.')
                continue

            print(f"[{year}] {idx}: Processing DOI: {doi}")

            try:
                extractor = Extractor(paper_root=paper_root, models=[model_cls])
                extractor.year = year
                extractor.property_name = property_name
                extractor.paper_index = idx

                try:
                    # Per-DOI/article hard timeout. If a whole article gets stuck (e.g., pathological parsing),
                    # skip it and continue.
                    with time_limit(int(args.timeout)):
                        results_list = extractor.slice_sentences(
                            doi_xml,
                            model_cls=model_cls,
                            specifier_pattern=specifier_pattern,
                            unit_pattern=unit_pattern,
                            year=year,
                            property_name=property_name,
                            paper_index=idx,
                        )
                except SentenceTimeoutError:
                    print(f"[WARN] [{year}] {idx} DOI {doi} skipped due to article timeout >{int(args.timeout)}s")
                    with open(failed_file, 'a', encoding='utf-8') as f:
                        f.write(f"{year}\t{idx}\t{doi}\tARTICLE_TIMEOUT>{int(args.timeout)}s\n")
                    continue

                if not results_list or len(results_list) == 0:
                    with open(no_data_file, 'a', encoding='utf-8') as f:
                        f.write(f"{year}\t{idx}\t{doi}\n")
                    with open(processed_file, 'a', encoding='utf-8') as f:
                        f.write(f"{year}\t{idx}\t{doi}\n")
                    save_doi(doi_xml)
                    continue

                save_results_independently(doi, results_list, results_folder)
                with open(processed_file, 'a', encoding='utf-8') as f:
                    f.write(f"{year}\t{idx}\t{doi}\n")
                save_doi(doi_xml)

            except Exception as e:
                print(f"[ERROR] [{year}] {idx} DOI {doi} failed: {type(e).__name__}: {e}")
                with open(failed_file, 'a', encoding='utf-8') as f:
                    f.write(f"{year}\t{idx}\t{doi}\t{type(e).__name__}: {e}\n")
                # Do NOT mark as processed, so you can retry later.
                continue


if __name__ == "__main__":
    main()
