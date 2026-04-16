# -*- coding: utf-8 -*-
"""
New and improved named entity recognition (NER) for Chemical entity mentions (CEM).
"""

from __future__ import absolute_import
from __future__ import division
from __future__ import print_function
from __future__ import unicode_literals

from .tag import EnsembleTagger
from .tag import NER_TAG_TYPE
from .bertcrf_tagger import _BertCrfTokenTagger, ProcessedTextTagger
from .bertcrf_tagger import BertCrfTagger


tokentagger = _BertCrfTokenTagger()
processtagger = ProcessedTextTagger()


class _LazyBertCrfTagger(object):
    """Delay heavy BertCrf model setup until the tagger is actually used."""

    tag_type = NER_TAG_TYPE
    _shared_backend = None

    def __init__(self, *args, **kwargs):
        self._init_args = args
        self._init_kwargs = kwargs

    def can_tag(self, tag_type):
        return tag_type == self.tag_type

    def can_batch_tag(self, tag_type):
        return tag_type == self.tag_type

    def _backend(self):
        if type(self)._shared_backend is None:
            type(self)._shared_backend = BertCrfTagger(
                *self._init_args, **self._init_kwargs
            )
        return type(self)._shared_backend

    def tag(self, tokens):
        return self._backend().tag(tokens)

    def batch_tag(self, sents):
        return self._backend().batch_tag(sents)


class CemTagger(EnsembleTagger):
    """
    A state of the art Named Entity Recognition tagger for both organic and inorganic materials
    that uses a tagger based on BERT with a Conditional Random Field to constrain the outputs.
    More details in the paper (https://pubs.acs.org/doi/full/10.1021/acs.jcim.1c01199).
    """

    taggers = [
        tokentagger,
        processtagger,
        _LazyBertCrfTagger(),
    ]
