from io import StringIO

from django.core.management import call_command
from django.db import models

import pytest

from dataservice.models import Dataservice
from dataset.models import Dataset, DatasetToContact, DatasetToUnit
from distribution.models import Distribution
from organization.models import Attribution, Contact, Organization, Unit

NATURAL = "natural"
TECHNICAL = "technical"
VARIANTS = (NATURAL, TECHNICAL)

# Fields that cannot (or should not) be set to their own name.
NOT_SELF_NAMED = {
    "id",
    "sgid",
    "polymorphic_ctype",
    "dataservice_ptr",
    "distribution_ptr",
    "data_source",
    "status",
    "created",
    "updated",
    "created_at",
    "updated_at",
    "geopolitical_entity",
    "vp_org_admin_policy_id",
    "vp_dataset_admin_policy_id",
    "vp_dataset_contributor_policy_id",
    "preferred_distribution_de",
    "preferred_distribution_fr",
    "preferred_distribution_en",
    "preferred_distribution_it",
    "preferred_distribution_rm",
    "attribution",
    "organization",
    "dataset",
    "dataservice",
    "legacy_contacts",
    "meta_information",
    "opacity",
    "gutter",
    "queryable",
    "renderable",
    "languages",
    "default_language",
    "variable_epsg_list",
    "style_url",
    "supported_languages",
    "address_country",
}

# In the natural fixture, localized texts contain descriptive content in the respective language
# prefixed with the model name (e.g. "Dataset: Deutscher Titel") instead of the name.
LOCALIZED_TEXT = (
    "title",
    "title_short",
    "description",
    "name",
    "abbreviation",
    "additional_search_text",
)
LANGUAGES = ("de", "fr", "en", "it", "rm")


@pytest.fixture(name="stac_dataservice")
def fixture_stac_dataservice(db):
    call_command("loaddata", "app/fixtures/dataservice.json", stdout=StringIO())


def _load(variant: str) -> None:
    call_command("loaddata", f"app/fixtures/attribute_names_{variant}.json", stdout=StringIO())


def _sgid(prefix: str, variant: str) -> str:
    return f"{prefix}-attribute-names-{variant}"


def _attribution_id(variant: str) -> str:
    return "attribution_id" if variant == NATURAL else "attribution.attribution_id"


def _unit_sgid(variant: str) -> str:
    return (
        "unt_sgid-attribute-names-natural-germa"
        if variant == NATURAL
        else "unt_sgid-attribute-names-technical-unit"
    )


def _assert_self_named(obj: models.Model, variant: str) -> None:
    model_name = obj._meta.model_name  # noqa: SLF001
    for field in obj._meta.concrete_fields:  # noqa: SLF001
        name = field.name
        if name in NOT_SELF_NAMED:
            continue
        label = f"{type(obj).__name__}.{name}"
        value = getattr(obj, name)
        expected = name if variant == NATURAL else f"{model_name}.{name}"
        base, _, lang = name.rpartition("_")
        if name == "external_ids":
            assert [entry["id"] for entry in value] == [expected], label
        elif name == "emails":
            assert value == [f"{expected}@example.com"], label
        elif variant == NATURAL and base in LOCALIZED_TEXT and lang in LANGUAGES:
            texts = value if isinstance(value, list) else [value]
            assert texts, label
            for text in texts:
                assert text.startswith(f"{type(obj).__name__}: "), label
                assert name not in text, label
        elif isinstance(value, list):
            assert value == [expected], label
        elif isinstance(field, models.URLField):
            assert value == f"https://example.com/{expected}", label
        else:
            assert value == expected, label


def _assert_legacy_contacts_technical(dataset: Dataset) -> None:
    prefix = "dataset.legacy_contacts"
    [contact] = dataset.legacy_contacts
    for key, value in contact.items():
        if key == "online_resources":
            [resource] = value
            for res_key, res_value in resource.items():
                expected = f"{prefix}.online_resources.{res_key}"
                if res_key.startswith("url"):
                    expected = f"https://example.com/{expected}"
                assert res_value == expected, res_key
        elif key == "contact_electronic_mail_addresses":
            assert value == [f"{prefix}.{key}@example.com"], key
        else:
            assert value == f"{prefix}.{key}", key


@pytest.mark.parametrize("variant", VARIANTS)
def test_fixture_loads(stac_dataservice, variant):
    _load(variant)

    organization = Organization.objects.get(sgid=_sgid("org_sgid", variant))
    unit = Unit.objects.get(organization=organization, sgid=_unit_sgid(variant))
    attribution = Attribution.objects.get(attribution_id=_attribution_id(variant))
    dataset = Dataset.objects.get(sgid=_sgid("dat_sgid", variant))
    owner = DatasetToUnit.objects.get(dataset=dataset, role=DatasetToUnit.Role.OWNER)
    contact = Contact.objects.get(organization=organization)
    dataset_contact = DatasetToContact.objects.get(dataset=dataset)
    dataservices = Dataservice.objects.filter(sgid__endswith=_sgid("", variant))
    distributions = Distribution.objects.filter(dataset=dataset)

    assert owner.unit == unit
    assert dataset_contact.contact == contact
    assert dataset_contact.role == DatasetToContact.Role.POINT_OF_CONTACT
    assert attribution.organization == organization
    assert dataset.attribution == attribution
    for lang in LANGUAGES:
        preferred = getattr(dataset, f"preferred_distribution_{lang}")
        assert preferred.sgid == _sgid("dst_sgid-wms", variant)
    assert dataservices.count() == 5
    assert distributions.count() == 5

    records = [organization, unit, contact, attribution, dataset, *dataservices, *distributions]
    for obj in records:
        _assert_self_named(obj, variant)

    if variant == TECHNICAL:
        _assert_legacy_contacts_technical(dataset)


@pytest.mark.parametrize("variant", VARIANTS)
def test_fixture_is_idempotent(stac_dataservice, variant):
    organization_count = Organization.objects.count()
    unit_count = Unit.objects.count()
    dataset_to_unit_count = DatasetToUnit.objects.count()
    contact_count = Contact.objects.count()
    dataset_to_contact_count = DatasetToContact.objects.count()
    distribution_count = Distribution.objects.count()

    _load(variant)
    dataset_pk = Dataset.objects.get(sgid=_sgid("dat_sgid", variant)).pk
    _load(variant)

    assert Organization.objects.count() == organization_count + 1
    assert Unit.objects.count() == unit_count + 1
    assert DatasetToUnit.objects.count() == dataset_to_unit_count + 1
    assert Contact.objects.count() == contact_count + 1
    assert DatasetToContact.objects.count() == dataset_to_contact_count + 1
    assert Distribution.objects.count() == distribution_count + 5
    assert Dataset.objects.get(sgid=_sgid("dat_sgid", variant)).pk == dataset_pk


def test_fixtures_can_be_loaded_together(stac_dataservice):
    organization_count = Organization.objects.count()
    attribution_count = Attribution.objects.count()
    dataset_count = Dataset.objects.count()
    distribution_count = Distribution.objects.count()

    for variant in VARIANTS:
        _load(variant)

    assert Organization.objects.count() == organization_count + 2
    assert Attribution.objects.count() == attribution_count + 2
    assert Dataset.objects.count() == dataset_count + 2
    assert Distribution.objects.count() == distribution_count + 10
    for variant in VARIANTS:
        dataset = Dataset.objects.get(sgid=_sgid("dat_sgid", variant))
        assert dataset.attribution.attribution_id == _attribution_id(variant)
        assert dataset.attribution.organization.sgid == _sgid("org_sgid", variant)
        owner = DatasetToUnit.objects.get(dataset=dataset, role=DatasetToUnit.Role.OWNER)
        assert owner.unit.sgid == _unit_sgid(variant)
        assert owner.unit.organization.sgid == _sgid("org_sgid", variant)
        dataset_contact = DatasetToContact.objects.get(dataset=dataset)
        assert dataset_contact.contact.organization.sgid == _sgid("org_sgid", variant)


@pytest.mark.parametrize("variant", VARIANTS)
def test_fixture_can_be_exported(stac_dataservice, tmp_path, variant):
    _load(variant)

    call_command("oar_opensearch_export", dump=str(tmp_path), verbosity=0)

    dataset = _sgid("dat_sgid", variant)
    dataservice = _sgid("srv_sgid-wms", variant)
    distribution = _sgid("dst_sgid-geojson", variant)
    dataset_file = tmp_path / "swissgeo-catalog" / f"{dataset}.json"
    assert dataset_file.is_file()
    assert _sgid("org_sgid", variant) in dataset_file.read_text()
    assert (tmp_path / "geoadmin-services" / f"{dataservice}.json").is_file()
    assert (tmp_path / "swissgeo-distributions" / f"{distribution}.json").is_file()
