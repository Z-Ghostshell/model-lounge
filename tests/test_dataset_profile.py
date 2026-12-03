import math

import pandas as pd

from model_lounge_app.dataset_profile.label_stats import profile_label
from model_lounge_app.dataset_profile.stats import profile_dataframe


def test_profile_dataframe_numeric_and_categorical() -> None:
    frame = pd.DataFrame(
        {
            "chain": ["A", "B", "A", None],
            "rooms": [100, 200, 150, 120],
            "log_rate": [math.log(100), math.log(200), math.log(150), math.log(120)],
        }
    )

    stats = profile_dataframe(frame)
    assert "chain" in stats
    assert stats["chain"]["dtype"] == "string"
    assert stats["chain"]["count"] == 4
    assert stats["chain"]["null_rate"] == 0.25
    assert stats["rooms"]["dtype"] in ("int", "float")
    assert stats["rooms"]["min"] == 100
    assert stats["rooms"]["max"] == 200
    assert stats["log_rate"]["p50"] is not None


def test_profile_label_log_rate_derived() -> None:
    frame = pd.DataFrame({"log_rate": [math.log(100), math.log(200), math.log(150)]})
    label_stats = profile_label(frame["log_rate"], column_name="log_rate")
    assert label_stats is not None
    assert label_stats["column"] == "log_rate"
    assert label_stats["present"] == 3
    assert label_stats["derived"]["rate_p50"] == 150.0
    assert len(label_stats["histogram"]) >= 1
