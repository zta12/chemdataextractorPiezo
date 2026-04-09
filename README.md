ChemDataExtractor Development for Piezoelectric Property Extraction
===================================================================

This repository contains a development version of ChemDataExtractor that I used for piezoelectric materials information extraction in the paper accompanying this code release.

For the GitHub submission, I kept the repository focused on:

- the modified `chemdataextractor` source code
- a compact reproducible pipeline in `example/`
- tests and documentation already present in the project

Large local evaluation folders, downloader workflows, and one-off research scripts were removed from `example`, but the release still keeps the custom piezoelectric models, the main sentence-extraction script, Snowball resources, and the cleaning step so a reviewer can follow the same workflow on bundled example papers.


Requirements
------------

- Python 3.9-3.11


Installation
------------

Create and activate a virtual environment, then install the package in editable mode:

```bash
python -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -e .
```


Reproduction Trail
------------------

A compact end-to-end reviewer workflow is provided in `example/`.

Step 1: extract raw records from a bundled paper

```bash
python example/parsing_sentence_general.py \
  --property dij \
  --paper-file data/demo_paper.html
```

Step 2: clean the extracted records

```bash
python example/data_cleaning/jsonl_cleaning.py <input_jsonl>
```

This compact workflow keeps:

- the custom piezoelectric property models
- the original `parsing_sentence_general.py` extraction script
- the data-cleaning pipeline
- one handcrafted demo paper
- one real example paper: `10.1016/j.ceramint.2022.07.052`
- a notebook demo alongside the script workflow

The bundled demonstration input file is:

- `example/data/demo_paper.html`


Repository Layout
-----------------

- `chemdataextractor/`: modified ChemDataExtractor source
- `example/`: compact reviewer-facing pipeline for this release
- `tests/`: test suite and test resources
- `docs/`: project documentation


Notes
-----

- This repository is a research code release, not a polished production package.
- The included `example` workflow is intended to show the extraction trail used for the paper in a lightweight, reproducible form.
