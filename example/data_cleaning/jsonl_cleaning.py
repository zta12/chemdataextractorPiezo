#!/usr/bin/env python3
"""
Clean piezo JSONL by compound name using the same rules as cleaning_csv.py.

Logic:
1) For each JSON object (one per line):
   - Look up the property block (default: "PiezoStrainCoeff").
   - Extract the first compound name from ["PiezoStrainCoeff"]["compound"]["Compound"]["names"][0].
   - Clean it with `clean_compound_name`.
   - Decide whether to reject using `reject_reason`.

2) If rejected:
   - Add top-level field "reject_reason" with the reason string.
   - Write the full JSON object to the rejected JSONL file.

3) If kept:
   - Write the (possibly name-cleaned) JSON object to the cleaned JSONL file.

This preserves all other fields such as sentence, doi, etc.
"""

import argparse
import json
import re
from pathlib import Path

# =========
# Sanitizer (strictly strip the table artifact)
# =========
def clean_compound_name(name: str) -> str:
    if not name:
        return name
    # strip whitespace, then remove the exact trailing " 🙃🙃🙃🙃" once if present
    s = name.strip()
    if s.endswith(" 🙃🙃🙃🙃"):
        s = s[: -len(" 🙃🙃🙃🙃")].rstrip()
    elif s.endswith(" ("):
        s = s[: -len(" (")].rstrip()
    return s

# --- Periodic table reference (IUPAC names & symbols) -------------------------

ALL_ELEMENT_NAMES = [
    "actinium","aluminium","americium","antimony","argon","arsenic","astatine",
    "barium","berkelium","beryllium","bismuth","bohrium","boron","bromine",
    "cadmium","caesium","calcium","californium","carbon","cerium","chlorine",
    "chromium","cobalt","copernicium","copper","curium","darmstadtium","dubnium",
    "dysprosium","einsteinium","erbium","europium","fermium","flerovium",
    "fluorine","francium","gadolinium","gallium","germanium","gold","hafnium",
    "hassium","helium","holmium","hydrogen","indium","iodine","iridium","iron",
    "krypton","lanthanum","lawrencium","lithium","livermorium","lutetium",
    "magnesium","manganese","meitnerium","mendelevium","mercury","molybdenum",
    "moscovium","neodymium","neon","neptunium","nickel","nihonium","niobium",
    "nitrogen","nobelium","oganesson","osmium","oxygen","palladium","phosphorus",
    "platinum","plutonium","polonium","potassium","praseodymium","promethium",
    "protactinium","radium","radon","rhenium","rhodium","roentgenium","rubidium",
    "ruthenium","rutherfordium","samarium","scandium","seaborgium","selenium",
    "silicon","silver","sodium","strontium","sulfur","tantalum","technetium",
    "tellurium","tennessine","terbium","thallium","thorium","thulium","tin",
    "titanium","tungsten","uranium","vanadium","xenon","ytterbium","yttrium",
    "zinc","zirconium","halogen"
]

ALL_ELEMENT_SYMBOLS = [
    "H","He","Li","Be","B","C","N","O","F","Ne",
    "Na","Mg","Al","Si","P","S","Cl","Ar",
    "K","Ca","Sc","Ti","V","Cr","Mn","Fe","Co","Ni","Cu","Zn",
    "Ga","Ge","As","Se","Br","Kr",
    "Rb","Sr","Y","Zr","Nb","Mo","Tc","Ru","Rh","Pd","Ag","Cd",
    "In","Sn","Sb","Te","I","Xe",
    "Cs","Ba","La","Ce","Pr","Nd","Pm","Sm","Eu","Gd","Tb","Dy","Ho","Er","Tm","Yb","Lu",
    "Hf","Ta","W","Re","Os","Ir","Pt","Au","Hg",
    "Tl","Pb","Bi","Po","At","Rn",
    "Fr","Ra","Ac","Th","Pa","U","Np","Pu","Am","Cm","Bk","Cf","Es","Fm","Md","No","Lr",
    "Rf","Db","Sg","Bh","Hs","Mt","Ds","Rg","Cn","Nh","Fl","Mc","Lv","Ts","Og"
]

ION_SYMBOL = re.compile(
    r"^(Li|Be|Na|Mg|Al|Ca|Sc|Ti|V|Cr|K|Mn|Fe|Co|Ni|Cu|Zn|Ga|Rb|Sr|Y|Zr|Nb|Mo|Tc|Ru|Rh|Pd|Ag|Cd|In|Sn|Cs|Ba|La|Ce|Pr|Nd|Pm|Sm|Eu|Gd|Tb|Dy|Ho|Er|Tm|Yb|Lu|Hf|Ta|W|Re|Os|Ir|Pt|Au|Hg|Tl|Pb|Bi|Po|Fr|Ra|Ac|Th|Pa|U|Np|Pu|Am|Cm|Bk|Cf|Es|Fm|Md|No|Lr|Rf|Db|Sg|Bh|Hs|Mt|Ds|Rg|Cn|Uut|Fl|Uup|Lv)((\s?[2|3|4|5|6|7]?\s?\+?)|\(I{2,7}\))?$",
    re.X,
)

BLOCKLIST_TERMS = [
    "XRD","HRXRD","SXRD","SEM","TEM","HRTEM","STEM","SAED","USA",
    "AFM","PFM","EDS","EDX","XPS","UPS","FTIR","UVVIS",
    "TGA","DSC","DTA","BET","CVD","PLD","ALD","(O3","PPT","[001]C",
    "MOCVD","RF","SSCG","SHS","HPHT","PSM","MLD","EC","E0","sE33","sE11",
    "DFT","FEM","MD","AIMD","VASP","CASTEP","COMSOL","TO","KP","SFSSCG",
    "GGA","LDA","PAW","PBE","GW","BSE","PLE","TGG","TSSG","IEEE","FZM","MPa","GPa","Pa",
    "LCR","IV","CV","HV","AC","DC","PE","SE","HBM","pCN","εRT","PEHT","MRayl","-1", "PC", "pCN-1", "pCN−1",
    "RT","MPB","TC","TP","SBH","RTGG","TRT","FFF","PENG","PENGs","CPENG","PEG","TENG","TENGs","NLO","PEH","P4mm","TF","F001","FOM",
    "FIB","EBL","PVD","SPS","HIP","III","NW","εT33","NWs","CDs","O2","N2","TJ","ET","EI","AS","ACP","DCP","1Cl", "1Br","1I","Yc(N/m2)","Cp(F)","RL","TC4",
    "ICP","MS","NMR","XAS","XANES","EXAFS","XES","XRF","CH2","DMAc","HFP","TR","AM", "NN","EP", "VRMS", "VOP","PPI","PU","S11E","monoclinic MB","MB","CIP",
    "VPP", "STN", "VPF", "stainless", "ER", "HFOM", "NPR", "ROS", "FE", "FE-RE", "TB", "UK", "LS", "SR", "PMMA", "Metglas", "MFC"
]

PCN_INV = re.compile(r"^pCN[\-\u2212]1$", re.I)

BLOCKLIST_REGEX = re.compile(r"^(?:" + "|".join(map(re.escape, BLOCKLIST_TERMS)) + r")$", re.I)

ELEMENT_NAME = re.compile(r"^(?:" + "|".join(ALL_ELEMENT_NAMES) + r")$", re.I)

ELEMENT_SYMBOL = re.compile(r"^(?:" + "|".join(ALL_ELEMENT_SYMBOLS) + r")$")

STARTS_WITH_PERCENT = re.compile(r"^\s*(mol)?\s?%")

CS_DIGITS = re.compile(r"^[A-Z]\d?\d?\s?\(?\)?$", re.I)

_SYMBOL_ALT = "(?:" + "|".join(map(re.escape, ALL_ELEMENT_SYMBOLS)) + ")"

_OXIDATION_OPT = r"(?:\s*(?:[1-9][0-9]?\s?\+|\((?:I|II|III|IV|V|VI|VII)\)))?"

MOL_PERCENT_ELEMENT = re.compile(
    rf"""^
        \s*
        \(?                  # optional opening parenthesis
        \d+(?:\.\d+)?        # number (int or decimal)
        \s*mol\.?\s*%        # 'mol', optional dot, optional spaces, then percent sign
        \s*
        {_SYMBOL_ALT}        # element symbol
        {_OXIDATION_OPT}     # optional oxidation / charge
        \)?                  # optional closing parenthesis
        \s*
        $""",
    re.IGNORECASE | re.VERBOSE,
)

ION_OR_ELEM = rf"{_SYMBOL_ALT}{_OXIDATION_OPT}?"

ELEMENT_SLASH_COMBO = re.compile(
    rf"^{ION_OR_ELEM}(?:/{ION_OR_ELEM})+$",
    re.IGNORECASE,
)

STARTS_WITH_HYPHEN = re.compile(r"^\s*[\-\u2212]")

def reject_reason(name: str) -> str | None:
    s = (name or "").strip()
    if not s:
        return None
    if STARTS_WITH_PERCENT.search(s):
        return "starts_with_%"
    if STARTS_WITH_HYPHEN.search(s):
        return "starts_with_hyphen"
    if CS_DIGITS.fullmatch(s):
        return "C_or_S_plus_digits"
    if ION_SYMBOL.fullmatch(s):
        return "single_ion_symbol"
    if ELEMENT_SYMBOL.fullmatch(s):
        return "single_element_symbol"
    if ELEMENT_NAME.fullmatch(s):
        return "single_element_name"
    if BLOCKLIST_REGEX.fullmatch(s):
        return "blocklist_term"
    if MOL_PERCENT_ELEMENT.fullmatch(s):
        return "mol_percent_element"
    if PCN_INV.fullmatch(s):
        return "pCN_inverse"
    if ELEMENT_SLASH_COMBO.fullmatch(s):
        return "element_slash_combo"
    return None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "input_jsonl",
        help="Path to input JSONL (Snowball results; one JSON object per line)",
    )
    ap.add_argument(
        "--property-key",
        default="PiezoStrainCoeff",
        help="Top-level key for the piezo record (default: PiezoStrainCoeff).",
    )
    ap.add_argument("--out-clean", default="cleaned.jsonl")
    ap.add_argument("--out-rejected", default="rejected.jsonl")
    args = ap.parse_args()

    in_path = Path(args.input_jsonl)
    out_clean = Path(args.out_clean)
    out_rej = Path(args.out_rejected)

    n_keep = 0
    n_rej = 0

    with in_path.open("r", encoding="utf-8") as fin, \
         out_clean.open("w", encoding="utf-8") as fclean, \
         out_rej.open("w", encoding="utf-8") as frej:

        for line in fin:
            line = line.strip()
            if not line:
                continue

            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                # If the line is malformed, just skip it (or you could log it).
                continue

            prop = obj.get(args.property_key)
            if not isinstance(prop, dict):
                # No piezo block: keep as-is
                fclean.write(json.dumps(obj, ensure_ascii=False) + "\n")
                n_keep += 1
                continue

            compound = (
                prop.get("compound", {})
                .get("Compound", {})
            )

            names = compound.get("names")
            primary_name = None

            if isinstance(names, list) and names:
                primary_name = names[0]

            # If we have a primary name, clean it and decide keep/reject
            reason = None
            if primary_name is not None:
                cleaned = clean_compound_name(primary_name)
                # write back cleaned primary name
                compound["names"][0] = cleaned
                reason = reject_reason(cleaned)

            if reason:
                # Attach reason and send to rejected
                obj["reject_reason"] = reason
                frej.write(json.dumps(obj, ensure_ascii=False) + "\n")
                n_rej += 1
            else:
                fclean.write(json.dumps(obj, ensure_ascii=False) + "\n")
                n_keep += 1

    print(f"[DONE] Kept {n_keep} records -> {out_clean}")
    print(f"[DONE] Rejected {n_rej} records -> {out_rej}")

if __name__ == "__main__":
    main()