from .baselines import RandomTargeting, ResponseModel
from .class_transformation import ClassTransformation
from .s_learner import SLearner
from .t_learner import TLearner
from .x_learner import XLearner

MODELS = {m.name: m for m in
          [RandomTargeting, ResponseModel, SLearner, TLearner, XLearner, ClassTransformation]}
