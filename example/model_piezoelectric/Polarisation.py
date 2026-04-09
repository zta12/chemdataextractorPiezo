# -*- coding: utf-8 -*-
"""
Units and models for polarisation.
"""

from __future__ import absolute_import
from __future__ import division
from __future__ import print_function
from __future__ import unicode_literals

from chemdataextractor.model.units.charge import Charge
from chemdataextractor.model.units.dimension import Dimension
from chemdataextractor.model.units.length import Length
from chemdataextractor.model.units.quantity_model import QuantityModel
from chemdataextractor.model.units.unit import Unit


class Polarisation(Dimension):
    constituent_dimensions = Charge() / (Length() ** 2)


class PolarisationModel(QuantityModel):
    dimensions = Polarisation()


class PolarisationUnit(Unit):
    def __init__(self, magnitude=0.0, powers=None):
        super(PolarisationUnit, self).__init__(Polarisation(), magnitude, powers)


class COverMeterSquared(PolarisationUnit):
    def convert_value_to_standard(self, value):
        return value

    def convert_value_from_standard(self, value):
        return value

    def convert_error_to_standard(self, error):
        return error

    def convert_error_from_standard(self, error):
        return error


Polarisation.standard_units = COverMeterSquared()

