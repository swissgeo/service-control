from unittest.mock import patch

from dataset.models import Dataset, DatasetToUnit
from harvest.models import (
    DatasetMapping,
    DatasetToContactMapping,
    DatasetToUnitMapping,
    OrganizationMapping,
    PrefixLookupTable,
)
from organization.models import Contact, Organization, Unit


def test_prefix_lookup_table():
    table: PrefixLookupTable[str] = PrefixLookupTable(
        {"abc": ("abc", 1), "a": ("a", 2), "ab": ("ab", 3)}
    )

    assert table.table == {"a": ("a", 2), "ab": ("ab", 3), "abc": ("abc", 1)}

    assert table.match("-") == (None, None)
    assert table.match("a") == ("a", 2)
    assert table.match("ab") == ("ab", 3)
    assert table.match("abc") == ("abc", 1)
    assert table.match("abcd") == ("abc", 1)


@patch("organization.models.Client")
def test_organization_mapping(client, db):
    attributes = {
        "name_de": "name_de",
        "name_fr": "name_fr",
        "name_en": "name_en",
        "abbreviation_de": "abbreviation_de",
        "abbreviation_fr": "abbreviation_fr",
        "abbreviation_en": "abbreviation_en",
    }
    Organization(sgid="org_a", **attributes).save()
    Organization(sgid="org_b", **attributes).save()

    OrganizationMapping(provider_id_prefix="ch.a.b", organization_sgid="org_b").save()
    OrganizationMapping(provider_id_prefix="ch.a.c", organization_sgid="org_c").save()
    OrganizationMapping(provider_id_prefix="ch.d", organization_sgid="org_a").save()
    OrganizationMapping(provider_id_prefix="ch.e", organization_sgid="org_c").save()

    assert OrganizationMapping.objects.get_by_natural_key(
        provider_id_prefix="ch.a.b", organization_sgid="org_b"
    )
    assert OrganizationMapping.objects.get_by_natural_key(
        provider_id_prefix="ch.a.c", organization_sgid="org_c"
    )
    assert OrganizationMapping.objects.get_by_natural_key(
        provider_id_prefix="ch.d", organization_sgid="org_a"
    )
    assert OrganizationMapping.objects.get_by_natural_key(
        provider_id_prefix="ch.e", organization_sgid="org_c"
    )

    table = OrganizationMapping.table()

    assert table.match("ch.a.b")[0].sgid == "org_b"
    assert table.match("ch.a.c")[0] is None
    assert table.match("ch.d.e")[0].sgid == "org_a"
    assert table.match("ch.e.f")[0] is None


def test_dataset_mapping(db):
    attributes = {
        "title_de": "title__de",
        "title_fr": "title_fr",
        "title_en": "title_en",
        "description_de": "description_de",
        "description_fr": "description_fr",
        "description_en": "description_en",
    }
    Dataset(sgid="dat_a", **attributes).save()
    Dataset(sgid="dat_b", **attributes).save()

    DatasetMapping(prefix="ch.a.b", sgid="dat_b").save()
    DatasetMapping(prefix="ch.a.c", sgid="dat_c").save()
    DatasetMapping(prefix="ch.d", sgid="dat_a").save()
    DatasetMapping(prefix="ch.e", sgid="dat_c").save()

    assert DatasetMapping.objects.get_by_natural_key(prefix="ch.a.b", sgid="dat_b")
    assert DatasetMapping.objects.get_by_natural_key(prefix="ch.a.c", sgid="dat_c")
    assert DatasetMapping.objects.get_by_natural_key(prefix="ch.d", sgid="dat_a")
    assert DatasetMapping.objects.get_by_natural_key(prefix="ch.e", sgid="dat_c")

    table = DatasetMapping.table()

    assert table.match("ch.a.b")[0].sgid == "dat_b"
    assert table.match("ch.a.c")[0] is None
    assert table.match("ch.d.e")[0].sgid == "dat_a"
    assert table.match("ch.e.f")[0] is None


@patch("organization.models.Client")
def test_dataset_to_unit_mapping(client, db):
    names = {"name_de": "name_de", "name_fr": "name_fr", "name_en": "name_en"}
    abbreviations = {
        "abbreviation_de": "abbreviation_de",
        "abbreviation_fr": "abbreviation_fr",
        "abbreviation_en": "abbreviation_en",
    }

    org_a = Organization(sgid="org_a", **names, **abbreviations)
    org_a.save()
    org_b = Organization(sgid="org_b", **names, **abbreviations)
    org_b.save()

    Unit(sgid="unt_a-x", organization=org_a, **names).save()
    Unit(sgid="unt_b-x", organization=org_b, **names).save()
    Unit(sgid="unt_b-y", organization=org_b, **names).save()

    role = DatasetToUnit.Role.OWNER

    DatasetToUnitMapping(
        prefix="d.1", organization_sgid="org_a", unit_sgid="unt_a-default", role=role
    ).save()
    DatasetToUnitMapping(
        prefix="d.1.1",
        organization_sgid="org_a",
        unit_sgid="unt_a-x",
        role=role,
    ).save()
    DatasetToUnitMapping(
        prefix="d.2", organization_sgid="org_a", unit_sgid="unt_a-z", role=role
    ).save()
    DatasetToUnitMapping(
        prefix="d.2.1",
        organization_sgid="org_b",
        unit_sgid="unt_b-y",
        role=role,
    ).save()

    assert DatasetToUnitMapping.objects.get_by_natural_key(
        prefix="d.1", organization_sgid="org_a", unit_sgid="unt_a-default", role=role
    )
    assert DatasetToUnitMapping.objects.get_by_natural_key(
        prefix="d.1.1",
        organization_sgid="org_a",
        unit_sgid="unt_a-x",
        role=role,
    )
    assert DatasetToUnitMapping.objects.get_by_natural_key(
        prefix="d.2", organization_sgid="org_a", unit_sgid="unt_a-z", role=role
    )
    assert DatasetToUnitMapping.objects.get_by_natural_key(
        prefix="d.2.1",
        organization_sgid="org_b",
        unit_sgid="unt_b-y",
        role=role,
    )

    table = DatasetToUnitMapping.table()

    assert table[role].match("d.1")[0].sgid == "unt_a-default"
    assert table[role].match("d.1")[0].organization.sgid == "org_a"

    assert table[role].match("d.1.1")[0].sgid == "unt_a-x"
    assert table[role].match("d.1.1")[0].organization.sgid == "org_a"

    assert table[role].match("d.1.2")[0].sgid == "unt_a-default"
    assert table[role].match("d.1.2")[0].organization.sgid == "org_a"

    assert table[role].match("d.2") == (None, None)

    assert table[role].match("d.2.1")[0].sgid == "unt_b-y"
    assert table[role].match("d.2.1")[0].organization.sgid == "org_b"

    assert table[role].match("d.3") == (None, None)


@patch("organization.models.Client")
def test_dataset_to_contact_mapping(client, db):
    attributes = {
        "name_de": "name_de",
        "name_fr": "name_fr",
        "name_en": "name_en",
        "abbreviation_de": "abbreviation_de",
        "abbreviation_fr": "abbreviation_fr",
        "abbreviation_en": "abbreviation_en",
    }
    org_a = Organization(sgid="org_a", **attributes)
    org_a.save()
    org_b = Organization(sgid="org_b", **attributes)
    org_b.save()

    Contact(name_en="x", organization=org_a).save()
    Contact(name_en="x", organization=org_b).save()
    Contact(name_en="y", organization=org_b).save()

    DatasetToContactMapping(
        prefix="d.1", role="owner", organization_sgid="org_a", contact_name_en="x"
    ).save()
    DatasetToContactMapping(
        prefix="d.1.1",
        role="pointOfContact",
        organization_sgid="org_b",
        contact_name_en="y",
    ).save()
    DatasetToContactMapping(
        prefix="d.2", role="pointOfContact", organization_sgid="org_b", contact_name_en="z"
    ).save()

    assert DatasetToContactMapping.objects.get_by_natural_key(
        prefix="d.1", role="owner", organization_sgid="org_a", contact_name_en="x"
    )
    assert DatasetToContactMapping.objects.get_by_natural_key(
        prefix="d.1.1",
        role="pointOfContact",
        organization_sgid="org_b",
        contact_name_en="y",
    )
    assert DatasetToContactMapping.objects.get_by_natural_key(
        prefix="d.2", role="pointOfContact", organization_sgid="org_b", contact_name_en="z"
    )

    table = DatasetToContactMapping.table()

    assert set(table.keys()) == {"owner", "pointOfContact"}

    assert table["owner"].match("d.1")[0].name_en == "x"
    assert table["owner"].match("d.1")[0].organization.sgid == "org_a"
    assert table["pointOfContact"].match("d.1") == (None, None)

    assert table["owner"].match("d.1.1")[0].name_en == "x"
    assert table["owner"].match("d.1.1")[0].organization.sgid == "org_a"
    assert table["pointOfContact"].match("d.1.1")[0].name_en == "y"
    assert table["pointOfContact"].match("d.1.1")[0].organization.sgid == "org_b"

    assert table["owner"].match("d.1.2")[0].name_en == "x"
    assert table["owner"].match("d.1.2")[0].organization.sgid == "org_a"
    assert table["pointOfContact"].match("d.1.2") == (None, None)

    assert table["owner"].match("d.2") == (None, None)
    assert table["pointOfContact"].match("d.2") == (None, None)

    assert table["owner"].match("d.3") == (None, None)
    assert table["pointOfContact"].match("d.3") == (None, None)
