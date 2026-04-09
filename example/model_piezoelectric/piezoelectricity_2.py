# -*- coding: utf-8 -*-
"""
Units and models for piezoelectric strain coefficient in pm/V.
"""

from __future__ import absolute_import
from __future__ import division
from __future__ import print_function
from __future__ import unicode_literals

from chemdataextractor.model.units.dimension import Dimension
from chemdataextractor.model.units.electric_potential import ElectricPotential
from chemdataextractor.model.units.length import Length
from chemdataextractor.model.units.quantity_model import QuantityModel
from chemdataextractor.model.units.unit import Unit


class PiezoelectricConstant2(Dimension):
    constituent_dimensions = Length() / ElectricPotential()


class PiezoelectricConstantModel2(QuantityModel):
    dimensions = PiezoelectricConstant2()


class PiezoelectricConstantUnit2(Unit):
    def __init__(self, magnitude=0.0, powers=None):
        super(PiezoelectricConstantUnit2, self).__init__(
            PiezoelectricConstant2(), magnitude, powers
        )


class MPerVoltage(PiezoelectricConstantUnit2):
    def convert_value_to_standard(self, value):
        return value

    def convert_value_from_standard(self, value):
        return value

    def convert_error_to_standard(self, error):
        return error

    def convert_error_from_standard(self, error):
        return error


PiezoelectricConstant2.standard_units = MPerVoltage()

