import pytest
from pydantic import ValidationError

from schemas import AssessmentSubmission


@pytest.mark.parametrize("field", ["score", "date"])
@pytest.mark.parametrize("value", ["NaN", "Infinity", "-Infinity"])
def test_nonfinite_assessment_values_rejected_before_prediction(field, value):
    data = dict(date_submitted=-1, assessment_type="TMA", score=75, date=None)
    data[field] = value
    with pytest.raises(ValidationError):
        AssessmentSubmission(**data)


def test_optional_due_date_and_zero_score_remain_valid():
    item = AssessmentSubmission(date_submitted=-1, assessment_type="TMA", score=0)
    assert item.date is None and item.score == 0
