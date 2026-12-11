"""The image model client's pricing (ai/images.py): image tokens at the image rate, thinking at the text rate."""
from projectmodel.ai import images


def test_a_1k_image_costs_its_image_tokens_plus_its_thinking():
    assert images.cost(0, 1120, 0) == 0.0336
    assert images.cost(68, 1120, 2725) == round((68 * 1.5 + 1120 * 30 + 2725 * 7.5) / 1e6, 6)


def test_the_model_runs_on_the_global_endpoint():
    assert images.LOCATION == "global"
