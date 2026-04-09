# -*- coding: utf-8 -*-
"""
Units and models for piezoelectric strain coefficient in pC/N.
"""

from __future__ import absolute_import
from __future__ import division
from __future__ import print_function
from __future__ import unicode_literals

from chemdataextractor.model.units.charge import Charge
from chemdataextractor.model.units.dimension import Dimension
from chemdataextractor.model.units.quantity_model import QuantityModel
from chemdataextractor.model.units.unit import Unit
from .force import Force


class PiezoelectricConstant(Dimension):
    constituent_dimensions = Charge() / Force()


class PiezoelectricConstantModel(QuantityModel):
    dimensions = PiezoelectricConstant()


class PiezoelectricConstantUnit(Unit):
    def __init__(self, magnitude=0.0, powers=None):
        super(PiezoelectricConstantUnit, self).__init__(
            PiezoelectricConstant(), magnitude, powers
        )


class pCPerNewton(PiezoelectricConstantUnit):
    def convert_value_to_standard(self, value):
        return value

    def convert_value_from_standard(self, value):
        return value

    def convert_error_to_standard(self, error):
        return error

    def convert_error_from_standard(self, error):
        return error


PiezoelectricConstant.standard_units = pCPerNewton()

