# -*- coding: utf-8 -*-
"""
Units and models for coercive electric field.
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


class CoericiveElectricField(Dimension):
    constituent_dimensions = ElectricPotential() / Length()


class CoericiveElectricFieldModel(QuantityModel):
    dimensions = CoericiveElectricField()


class CoericiveElectricFieldUnit(Unit):
    def __init__(self, magnitude=0.0, powers=None):
        super(CoericiveElectricFieldUnit, self).__init__(
            CoericiveElectricField(), magnitude, powers
        )


class kVperMeter(CoericiveElectricFieldUnit):
    def convert_value_to_standard(self, value):
        return value

    def convert_value_from_standard(self, value):
        return value

    def convert_error_to_standard(self, error):
        return error

    def convert_error_from_standard(self, error):
        return error


CoericiveElectricField.standard_units = kVperMeter()

