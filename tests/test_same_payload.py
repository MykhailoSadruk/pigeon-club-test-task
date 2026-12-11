from pigeon.db import same_payload


def test_z_and_numeric_offset_are_the_same_body():
    left = {
        "type": "arrival",
        "clock": "2026-06-01T08:00:00Z",
        "seq": 1,
    }
    right = {
        "seq": 1.0,
        "clock": "2026-06-01T08:00:00+00:00",
        "type": "arrival",
    }
    assert same_payload(left, right)


def test_one_second_is_a_different_body():
    assert not same_payload(
        {"clock": "2026-06-01T08:00:00Z"},
        {"clock": "2026-06-01T08:00:01+00:00"},
    )


def test_fractional_second_difference_stays():
    assert not same_payload(
        {"true_time": "2026-06-01T08:00:00.100Z"},
        {"true_time": "2026-06-01T08:00:00.200+00:00"},
    )


def test_same_fractional_instant_matches():
    assert same_payload(
        {"true_time": "2026-06-01T08:00:00.100000Z"},
        {"true_time": "2026-06-01T08:00:00.100+00:00"},
    )


def test_comparison_does_not_rewrite_the_body():
    body = {"clock": "2026-06-01T08:00:00Z"}
    assert same_payload(body, {"clock": "2026-06-01T08:00:00+00:00"})
    assert body["clock"] == "2026-06-01T08:00:00Z"


def test_ring_text_is_left_as_text():
    assert not same_payload({"ring": "UA-26-0001"}, {"ring": "UA-26-0002"})
