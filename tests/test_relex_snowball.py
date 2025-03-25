# -*- coding: utf-8 -*-
"""

Test relex snowball

"""

from __future__ import absolute_import
from __future__ import division
from __future__ import print_function
from __future__ import unicode_literals
import io
import sys
import logging
import os
import unittest

from chemdataextractor.relex import Snowball, Relation, Entity, Cluster, Pattern, Phrase
from chemdataextractor.model import TemperatureModel
from chemdataextractor.model.units.energy import EnergyModel
from chemdataextractor.model import BaseModel, StringType, ListType, ModelType, Compound
from chemdataextractor.parse.elements import I, R, Any, OneOrMore, Optional, W
from chemdataextractor.parse.common import lrb, rrb, delim
from chemdataextractor.parse.actions import join, merge
from chemdataextractor.parse.cem import chemical_name
from chemdataextractor.doc import Sentence
from chemdataextractor.parse.auto import AutoSentenceParser

from pprint import pprint


logging.basicConfig(level=logging.DEBUG)
log = logging.getLogger(__name__)

# Define a test model
class CurieTemperature(TemperatureModel):
    specifier_expression = (W('Curie') + R('temperatures?')).add_action(join)
    specifier = StringType(parse_expression=specifier_expression, required=True, updatable=True)
    compound = ModelType(Compound, required=True)
    parsers = [AutoSentenceParser()]

sb = Snowball(CurieTemperature, tc=0.5, tsim_h=0.5)

class Temperature(TemperatureModel):
    specifier_expression =(I('temperature') | W('T'))
    specifier = StringType(parse_expression=specifier_expression, required=True, contextual=False, updatable=True)
    compound = ModelType(Compound, required=False, contextual=False, updatable=False)
    parsers = [AutoSentenceParser()]

class BandGap(EnergyModel):
    specifier_expression =((I('band') + I('gap')) | W('Eg')).add_action(join)
    specifier = StringType(parse_expression=specifier_expression, required=True, contextual=True, updatable=True)
    compound = ModelType(Compound, required=True, contextual=True, binding=True, updatable=False)
    temperature = ModelType(Temperature, required=False, contextual=False)
    temperature.model_class.fields['raw_value'].required = False
    temperature.model_class.fields['raw_units'].required = False
    parsers = [AutoSentenceParser()]

nested_snowball = Snowball(model=BandGap, tc=0.5, tsim_h=0.5, max_candidate_combinations=40)


class TestSnowball(unittest.TestCase):

    maxDiff = None
    training_corpus = 'tests/data/relex/curie_training_set/'

    def test_snowball_candidates(self):
        """Test that Candidate Relation objects are correctly created
        """
        sentence = Sentence('The Curie temperature Tc of MnO is 120 K,')
        candidates = [r.serialize() for r in sb.find_candidates(sentence.tokens)][0]
        pprint(candidates)
        expected = [{'compound': {'names': 'MnO'}, 'confidence': 1.0, 'curietemperature': {'raw_units': 'K', 'raw_value': '120', 'specifier': 'Curie temperature'}}]

        self.assertDictEqual(expected[0], candidates)

    def test_retrieve_entities(self):
        """Test entity retrieval from a parse result
        """
        sentence = Sentence('BiFeO3 displays a Curie temperature of 1103 K,')
        sentence_parser = [p for p in sb.model.parsers if isinstance(p, AutoSentenceParser)][0]
        detected = []
        for result in sentence_parser.root.scan(sentence.tokens):
            if result:
                for entity in sb.retrieve_entities(CurieTemperature, result[0]):
                    detected.append((entity[0], entity[1]))
        expected = [('1103', ('curietemperature__raw_value')), ('K', ('curietemperature__raw_units')), ('Curie temperature', ('curietemperature__specifier')), ('BiFeO3', ('compound__names'))]
        self.assertCountEqual(detected, expected)

    def test_find_entity(self):
        """Test entity finding from tagged tokens
        """
        sentence = Sentence('The Curie temperature of BiFeO3 is 1103 K')
        entity_list = sb.find_entity(sentence.tokens)
        entity_tuples = [(e.text, e.tag, e.start, e.end) for e in entity_list]
        expected = [('Curie temperature', 'curietemperature__specifier', 1, 3),
                    ('BiFeO3', 'compound__names', 4, 5),
                    ('1103', 'curietemperature__raw_value', 6, 7),
                    ('K', 'curietemperature__raw_units', 7, 8)]
        self.assertEqual(expected, entity_tuples)

    def test_group_entity(self):
        """Test grouping of entities into candidate relation structures"""
        sentence = Sentence('The Curie temperatures of BiFeO3 and MnO are 1103 K and 120 K.')
        entities = sb.find_entity(sentence.tokens)
        grouped = sb.group_entity(entities)

        def normalize(group_dict):
            return {
                key: [(e.text, e.tag, e.start, e.end) if hasattr(e, 'text') else e for e in value]
                for key, value in group_dict.items()
            }

        grouped_normalized = [normalize(g) for g in grouped]

        expected = [{
            'curietemperature__specifier': [('Curie temperatures', 'curietemperature__specifier', 1, 3)],
            'compound__names': [('BiFeO3', 'compound__names', 4, 5), ('MnO', 'compound__names', 6, 7)],
            'curietemperature__raw_value': [('1103', 'curietemperature__raw_value', 8, 9),
                                            ('120', 'curietemperature__raw_value', 11, 12)],
            'curietemperature__raw_units': [('K', 'curietemperature__raw_units', 9, 10),
                                            ('K', 'curietemperature__raw_units', 12, 13)]
        }]

        self.assertEqual(expected, grouped_normalized)

    def test_parse_sentence(self):
        """Test Snowball Sentence Parsing
        """
        train_sentence = Sentence('The Curie temperature of BiFeO3 is 1103 K')
        candidates = sb.find_candidates(train_sentence.tokens)
        pprint("candidates::")
        pprint(candidates)
        pprint('Tokens:: ')
        pprint(train_sentence.raw_tokens)
        sb.update(train_sentence.raw_tokens, candidates)

        test_sentence = Sentence('The Curie temperature for MnO is 120 K')
        models = []
        for model in sb.parse_sentence(test_sentence.tokens):
            models.append(model.serialize())
        expected = [{'CurieTemperature': {'compound': {'Compound': {'names': ['MnO']}},
                      'confidence': 0.7333333333333333,
                      'raw_units': 'K',
                      'raw_value': '120',
                      'sentence': 'The Curie temperature for MnO is 120 K',
                      'specifier': 'Curie temperature',
                      'units': 'Kelvin^(1.0)',
                      'value': [120.0]}}]
        self.assertDictEqual(expected[0], models[0])

    def test_parse_nested_sentence(self):
        s1 = Sentence('Si has a  band gap of 1.1 eV at an applied temperature of 300 K.')
        s2 = Sentence('MnO has a band gap of 5 eV in an applied temperature of 700 K.')
        candidates = nested_snowball.find_candidates(s1.tokens)
        c = [i for i in candidates if i.entities[2].tag == 'bandgap__raw_value']
        nested_snowball.update(s1.raw_tokens, c)

        models = []
        for model in nested_snowball.parse_sentence(s2.tokens):
            models.append(model.serialize())
        expected = [{'BandGap': {'compound': {'Compound': {'names': ['MnO']}},
             'confidence': 0.9555555555555555,
             'raw_units': 'eV',
             'raw_value': '5',
             'sentence': 'MnO has a band gap of 5 eV in an applied temperature '
                         'of 700 K .',
             'specifier': 'band gap',
             'temperature': {'Temperature': {'compound': {'Compound': {'names': ['MnO']}},
                                             'raw_units': 'K',
                                             'raw_value': '700',
                                             'specifier': 'temperature',
                                             'units': 'Kelvin^(1.0)',
                                             'value': [700.0]}},
             'units': 'ElectronVolt^(1.0)',
             'value': [5.0]}}]
        self.assertDictEqual(expected[0], models[0])



if __name__ == '__main__':
    unittest.main()
