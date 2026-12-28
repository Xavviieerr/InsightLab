import pytest

from insightlab.features.profiles.service import classify_age_group, make_name_key, normalize_name


@pytest.mark.parametrize(
    ("age", "expected"),
    [
        (0, "child"),
        (12, "child"),
        (13, "teenager"),
        (19, "teenager"),
        (20, "adult"),
        (59, "adult"),
        (60, "senior"),
        (100, "senior"),
    ],
)
def test_classify_age_group_boundaries(age: int, expected: str) -> None:
    assert classify_age_group(age) == expected


def test_name_normalization_is_trimmed_and_case_folded_for_keys() -> None:
    assert normalize_name("  Ella  ") == "Ella"
    assert make_name_key("  ELLA  ") == "ella"
    assert make_name_key("Ella") == make_name_key("ella")
