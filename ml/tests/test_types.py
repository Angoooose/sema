from sema.catalogue.types import short_label, years


def test_years_read_like_a_catalogue():
    assert years("-0044", "-0044") == "44 BC"
    assert years("0014", "0037") == "AD 14–37"
    assert years("-0032", "-0031") == "32–31 BC"
    assert years("-0027", "0014") == "27 BC–AD 14"
    assert years(None, "0068") == "AD 68"
    assert years(None, None) is None


def test_second_editions_are_written_short():
    assert short_label("RIC I (second edition) Nero 377") == "RIC I² Nero 377"
