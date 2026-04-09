`example`
===============

This folder is a compact reproduction trail for the paper code release.

It keeps:

- the custom piezoelectric models in `model_piezoelectric/`
- the main extraction script `parsing_sentence_general.py`
- the data-cleaning step in `data_cleaning/`
- two bundled papers:
  - a small handcrafted demo paper
  - one real example paper: `10.1016/j.ceramint.2022.07.052`
- both script-based and notebook-based demos

It does not keep the large local downloader, evaluation, and corpus folders from the original working directory.


Workflow
--------

1. Extract raw records from the handcrafted demo paper

```bash
python example/parsing_sentence_general.py \
  --property dij \
  --paper-file data/demo_paper.html
```

2. Extract raw records from the example paper

```bash
python example/parsing_sentence_general.py \
  --property dij \
  --paper-file data/10.1016_j.ceramint.2022.07.052.xml
```

3. Clean records with the same pipeline logic

```bash
python example/data_cleaning/jsonl_cleaning.py \
  example/outputs/raw/dij/10.1016_j.ceramint.2022.07.052_dij_results.jsonl
```


Files
-----

- `model_piezoelectric/`: custom property models used by the extraction workflow
- `Snowball_model/`: Snowball resources used by the parser
- `parsing_sentence_general.py`: main extraction script retained from the paper workflow
- `data_cleaning/jsonl_cleaning.py`: retained cleaning stage
- `data/demo_paper.html`: bundled demonstration paper
- `data/10.1016_j.ceramint.2022.07.052.xml`: bundled example paper
- `demo_extraction.ipynb`: notebook demo
- `outputs/raw/`: raw extraction output
- `outputs/clean/`: cleaned output


Options
-------

Extract one property from the real example paper:

```bash
python example/parsing_sentence_general.py \
  --property TC \
  --paper-file data/10.1016_j.ceramint.2022.07.052.xml
```
