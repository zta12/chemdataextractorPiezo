# -*- coding: utf-8 -*-
"""
Units and models for piezoelectric voltage coefficient.
"""

from __future__ import absolute_import
from __future__ import division
from __future__ import print_function
from __future__ import unicode_literals

from chemdataextractor.model.units.dimension import Dimension
from chemdataextractor.model.units.electric_potential import ElectricPotential
from chemdataextractor.model.units.quantity_model import QuantityModel
from chemdataextractor.model.units.unit import Unit
from .force import Force


class PiezoVoltageConstant(Dimension):
    constituent_dimensions = ElectricPotential() / Force()


class PiezoVoltageConstantModel(QuantityModel):
    dimensions = PiezoVoltageConstant()


class PiezoVoltageConstantUnit(Unit):
    def __init__(self, magnitude=0.0, powers=None):
        super(PiezoVoltageConstantUnit, self).__init__(
            PiezoVoltageConstant(), magnitude, powers
        )


class VoltPerNewton(PiezoVoltageConstantUnit):
    def convert_value_to_standard(self, value):
        return value

    def convert_value_from_standard(self, value):
        return value

    def convert_error_to_standard(self, error):
        return error

    def convert_error_from_standard(self, error):
        return error


PiezoVoltageConstant.standard_units = VoltPerNewton()

