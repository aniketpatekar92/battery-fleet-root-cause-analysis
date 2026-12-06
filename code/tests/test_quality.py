import numpy as np
from fleetrca import quality as Q


def test_sentinel_temperatures_are_masked_not_deleted():
    t, n = Q.mask_temperature(np.array([25.0, -4094.1, 30.0, 150.0]))
    assert n == 2
    assert np.isnan(t[1]) and np.isnan(t[3]) and t[0] == 25.0 and len(t) == 4


def test_current_sign_is_converted_to_charge_positive():
    # NASA: discharge positive -> pipeline: discharge negative
    assert Q.normalize_current(np.array([1.0]))[0] == -1.0
    assert Q.measured_kind(-1.0) == "D" and Q.measured_kind(0.5) == "C" and Q.measured_kind(0.0) == "R"


def test_comment_kind_handles_tricky_labels():
    assert Q.comment_kind("charge (after random walk discharge)") == "C"
    assert Q.comment_kind("pulsed load (discharge)") == "D"
    assert Q.comment_kind("rest post reference discharge") == "R"
