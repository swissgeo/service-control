import pytest

from utils.identifier import (
    ALPHABET,
    dataset_sgid_from_dataset_id,
    distribution_sgid_from_dataset_sgid,
    nanoid,
    normalize,
    organization_sgid_from_abbreviation,
    thesaurus_sgid_from_geocat,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        # basics
        ("Hello World", "hello-world"),
        ("", ""),
        # German umlauts / eszett (handled by UMLAUTS, not NFKD)
        ("Müller", "mueller"),
        ("Straße", "strasse"),
        ("Äpfel und Öl", "aepfel-und-oel"),
        ("ÄÖÜ", "aeoeue"),
        ("Zürich, Luzern & Bern", "zuerich-luzern-bern"),
        # other accents (handled by NFKD)
        ("Crème brûlée", "creme-brulee"),
        ("São Paulo", "sao-paulo"),
        # compatibility characters
        ("ﬁnale²", "finale2"),
        ("ＡＢＣ", "abc"),  # noqa: RUF001
        # separator handling
        ("  spaced   out  ", "spaced-out"),
        ("foo---bar", "foo-bar"),
        ("!!!hello!!!", "hello"),
        ("a_b.c/d", "a-b-c-d"),
        # particulary nasty
        ("Ünïcödé ﬁnale² – test!", "uenicoede-finale2-test"),  # noqa: RUF001
        # nothing usable left
        ("!!!", ""),
        ("日本語", ""),
    ],
)
def test_normalize(raw, expected):
    normalized = normalize(raw)
    assert normalized == expected
    assert normalize(normalized) == normalized


def test_nanoid():
    id_ = nanoid(10)
    assert len(id_) == 10
    assert all(char in ALPHABET for char in id_)


@pytest.mark.parametrize(
    ("dataset_id", "expected"),
    [
        # strip ch.<provider>., normalise
        (
            "ch.bafu.neophyten-portulak_heusenkraut",
            "dat_neophyten-portulak-heusenkraut",
        ),
        ("ch.bafu.foo.bar", "dat_foo-bar"),  # dots in body
        ("ch.bafu.Wärme_Übersicht", "dat_waerme-uebersicht"),  # umlauts, case
        # other
        ("__missing__", "dat_missing"),
    ],
)
def test_dataset_sgid_from_dataset_id(dataset_id, expected):
    sgid = dataset_sgid_from_dataset_id(dataset_id)

    assert sgid == expected


def test_distribution_sgid_from_dataset_sgid():
    sgid = distribution_sgid_from_dataset_sgid("dat_neophyten-portulak-heusenkraut")
    first, second = sgid.rsplit("-", maxsplit=1)
    assert first == "dst_neophyten-portulak-heusenkraut"
    assert len(second) == 5
    assert all(char in ALPHABET for char in second)


def test_organization_sgid_from_abbreviation():
    assert organization_sgid_from_abbreviation("BAFU") == "org_bafu"


def test_thesaurus_sgid_from_geocat():
    assert thesaurus_sgid_from_geocat("geonetwork.thesaurus.external.theme.gemet") == "tsr_gemet"

    assert (
        thesaurus_sgid_from_geocat("foo.bar.someveryveryverylongword") == "tsr_unknown-f794a4ac654d"
    )
    assert thesaurus_sgid_from_geocat("foo.bar.@") == "tsr_unknown-cf8c5d64c612"
