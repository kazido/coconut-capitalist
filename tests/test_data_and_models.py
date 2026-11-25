import importlib
import os
import pkgutil

import pytest

from cococap.models.skills.farming import Farm, Farming


def test_nested_skill_defaults_are_independent():
    a, b = Farming(), Farming()
    a.farm.plot_1.crop_id = "wheat"
    assert b.farm.plot_1.crop_id is None
    assert Farm().plot_9.unlocked is False


