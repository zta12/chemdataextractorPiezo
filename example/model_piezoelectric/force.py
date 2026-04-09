# -*- coding: utf-8 -*-
"""
Units and models for force.
"""

from __future__ import absolute_import
from __future__ import division
from __future__ import print_function
from __future__ import unicode_literals

from chemdataextractor.model.units.dimension import Dimension
from chemdataextractor.model.units.quantity_model import QuantityModel
from chemdataextractor.model.units.unit import Unit
from chemdataextractor.parse.elements import R


class Force(Dimension):
    pass


class ForceModel(QuantityModel):
    dimensions = Force()


class ForceUnit(Unit):
    def __init__(self, magnitude=0.0, powers=None):
        super(ForceUnit, self).__init__(Force(), magnitude, powers)


class Newton(ForceUnit):
    def convert_value_to_standard(self, value):
        return value

    def convert_value_from_standard(self, value):
        return value

    def convert_error_to_standard(self, error):
        return error

    def convert_error_from_standard(self, error):
        return error


Force.units_dict.update({R(r"(N|n)(ewton)?", group=0): Newton})
Force.standard_units = Newton()

