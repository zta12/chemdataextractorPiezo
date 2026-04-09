# -*- coding: utf-8 -*-
"""
Custom piezoelectric property models used in the paper workflow.
"""

from __future__ import absolute_import
from __future__ import division
from __future__ import print_function
from __future__ import unicode_literals

from chemdataextractor.model import Compound, CurieTemperature, DimensionlessModel
from chemdataextractor.model.base import ModelType, StringType
from chemdataextractor.model.units import RatioModel
from chemdataextractor.parse import AutoSentenceParser, AutoTableParser, I, Optional, R
from chemdataextractor.parse.actions import join
from chemdataextractor.parse.template import (
    MultiQuantityModelTemplateParser,
    QuantityModelTemplateParser,
)

from .CoericiveElectricField import CoericiveElectricFieldModel
from .Polarisation import PolarisationModel
from .piezoelectricity import PiezoelectricConstantModel
from .piezoelectricity_2 import PiezoelectricConstantModel2
from .piezovoltage import PiezoVoltageConstantModel


g_ij_specifier = (
    R(r"^g[1-3][1-6]$")
    | (Optional(R(r"[Pp]iezoelectric")) + Optional(R(r"[Vv]oltage")) + R(r"[Cc]oefficient(?:s)?")).add_action(join)
    | (R(r"[Pp]iezoelectric") + Optional(R(r"[Vv]oltage")) + R(r"[Cc]onstant(?:s)?")).add_action(join)
)
d_ij_specifier = (
    R(r"^d[1-3][1-6]$")
    | (Optional(R(r"[Pp]iezoelectric")) + Optional(R(r"[Ss]train")) + R(r"[Cc]oefficient(?:s)?")).add_action(join)
    | (R(r"[Pp]iezoelectric") + Optional(R(r"[Ss]train")) + R(r"[Cc]onstant(?:s)?")).add_action(join)
)
d_ij_specifier_2 = (
    R(r"^d[1-3][1-6]\*?$")
    | (Optional(R(r"[Pp]iezoelectric")) + Optional(R(r"[Ss]train")) + R(r"[Cc]oefficient(?:s)?")).add_action(join)
    | (R(r"[Pp]iezoelectric") + Optional(R(r"[Ss]train")) + R(r"[Cc]onstant(?:s)?")).add_action(join)
)
k_ij_specifier = (
    R(r"^k[1-3][1-6]$")
    | R(r"^k[tp]$")
    | (Optional(R(r"[Pp]iezoelectric")) + Optional(R(r"[Ee]lectromechanical")) + Optional(R(r"[Cc]oupling")) + R(r"[Cc]oefficient(?:s)?")).add_action(join)
    | (Optional(R(r"[Pp]iezoelectric")) + Optional(R(r"[Ee]lectromechanical")) + Optional(R(r"[Cc]oupling")) + R(r"[Cc]onstant(?:s)?")).add_action(join)
)
remanent_saturation_polarization = (
    I("Pr")
    | I("Ps")
    | I("2Pr")
    | I("2Ps")
    | I("Pmax")
    | I("P_max")
    | I("P_r")
    | I("P_s")
    | (R(r"[Rr]emanent") + I("polarization")).add_action(join)
    | (R(r"[Rr]emanent") + I("ferroelectric") + I("polarization")).add_action(join)
    | (R(r"[Mm]aximum") + I("polarization")).add_action(join)
    | (R(r"[Ss]aturation") + I("polarization")).add_action(join)
    | (R(r"[Ss]aturation") + I("ferroelectric") + I("polarization")).add_action(join)
)
relative_permittivity = (
    R(r"^ε[1-3][1-6]\*?$")
    | I("εr")
    | I("ε'")
    | I("ε")
    | I("ε'r")
    | (I("relative") + I("permittivity")).add_action(join)
    | (Optional(I("static")) + I("dielectric") + I("constants")).add_action(join)
    | (Optional(I("static")) + I("dielectric") + I("constant")).add_action(join)
    | (Optional(I("static")) + I("relative") + I("permittivity")).add_action(join)
    | (Optional(I("static")) + I("dielectric") + I("permittivity")).add_action(join)
)
dielectric_loss_specifier = (
    (Optional(I("dielectric")) + I("loss")).add_action(join)
    | (I("loss") + I("tangent")).add_action(join)
    | (I("dielectric") + I("loss") + I("tangent")).add_action(join)
    | (I("dissipation") + I("factor")).add_action(join)
    | I("tanδ")
    | (I("tan") + I("δ")).add_action(join)
    | I("tand")
    | I("tgδ")
    | (I("tg") + I("δ")).add_action(join)
    | I("Df")
    | I("DF")
    | I("D_f")
    | I("d_f")
    | I('ε"')
    | I("ε″")
    | I("ε''")
).add_action(join)
mechanical_quality = (
    R(r"^Qm$")
    | (I("mechanical") + I("quality") + I("factor")).add_action(join)
    | (I("mechanical") + I("quality")).add_action(join)
)
coericive_electric_field_specifier = (
    (I("coercive") + I("electric") + I("field")).add_action(join)
    | I("Ec")
    | I("E_c")
    | I("coercive field")
    | I("EC")
    | I("E_C")
)


COMMON_PARSERS = [
    QuantityModelTemplateParser(),
    MultiQuantityModelTemplateParser(),
    AutoSentenceParser(),
    AutoTableParser(),
]


class PiezoStrainCoeff(PiezoelectricConstantModel):
    specifier = StringType(parse_expression=d_ij_specifier, contextual=True)
    compound = ModelType(Compound, required=True, contextual=True)
    compound.model_class.fields["names"].required = True
    parsers = COMMON_PARSERS


class PiezoStrainCoeff2(PiezoelectricConstantModel2):
    specifier = StringType(parse_expression=d_ij_specifier_2, contextual=True)
    compound = ModelType(Compound, required=True, contextual=True)
    parsers = COMMON_PARSERS


class PiezoVoltageCoeff(PiezoVoltageConstantModel):
    specifier = StringType(parse_expression=g_ij_specifier)
    compound = ModelType(Compound, required=True, contextual=True)
    parsers = COMMON_PARSERS


class PiezoCoupling(DimensionlessModel):
    specifier = StringType(parse_expression=k_ij_specifier)
    compound = ModelType(Compound, required=True, contextual=True)
    parsers = COMMON_PARSERS


class PiezoCouplingPercent(RatioModel):
    specifier = StringType(parse_expression=k_ij_specifier)
    compound = ModelType(Compound, required=True, contextual=True)
    parsers = COMMON_PARSERS


class Polarisation(PolarisationModel):
    specifier = StringType(parse_expression=remanent_saturation_polarization)
    compound = ModelType(Compound, required=True, contextual=True)
    parsers = COMMON_PARSERS


class RelativePermmittivity(DimensionlessModel):
    specifier = StringType(parse_expression=relative_permittivity)
    compound = ModelType(Compound, required=True, contextual=True)
    parsers = COMMON_PARSERS


class MechanicalQualityFactor(DimensionlessModel):
    specifier = StringType(parse_expression=mechanical_quality)
    compound = ModelType(Compound, required=True, contextual=True)
    parsers = COMMON_PARSERS


class CoericiveElectricField(CoericiveElectricFieldModel):
    specifier = StringType(parse_expression=coericive_electric_field_specifier)
    compound = ModelType(Compound, required=True, contextual=True)
    parsers = COMMON_PARSERS


class DielectricConstant(DimensionlessModel):
    specifier = StringType(parse_expression=relative_permittivity)
    compound = ModelType(Compound, required=True, contextual=True)
    parsers = COMMON_PARSERS


class DielectricLoss(DimensionlessModel):
    specifier = StringType(parse_expression=dielectric_loss_specifier)
    compound = ModelType(Compound, required=True, contextual=True)
    parsers = COMMON_PARSERS


class DielectricLossPercent(RatioModel):
    specifier = StringType(parse_expression=dielectric_loss_specifier)
    compound = ModelType(Compound, required=True, contextual=True)
    parsers = COMMON_PARSERS


ALL_PIEZO_MODELS = [
    PiezoStrainCoeff,
    PiezoStrainCoeff2,
    PiezoVoltageCoeff,
    PiezoCoupling,
    PiezoCouplingPercent,
    Polarisation,
    RelativePermmittivity,
    MechanicalQualityFactor,
    CoericiveElectricField,
    DielectricConstant,
    DielectricLoss,
    DielectricLossPercent,
    CurieTemperature,
]

