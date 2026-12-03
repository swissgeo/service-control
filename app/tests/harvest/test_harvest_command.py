from decimal import Decimal
from io import StringIO
from unittest.mock import MagicMock, patch

from django.core.management import call_command

import pytest

from dataset.models import Dataset, DatasetToContact, DatasetToUnit
from distribution.models import (
    Distribution,
    ExternalGeoadminFeaturesDistribution,
    ExternalGeoJSONDistribution,
    ExternalStacDistribution,
    ExternalWMSDistribution,
    ExternalWMTSDistribution,
)
from harvest.import_models import (
    AttributionImport,
    Contact,
    ContactList,
    DatasetImport,
    Keyword,
    KeywordList,
    LayersJSImport,
    OnlineResource,
    OrganizationImport,
)
from harvest.models import (
    DatasetMapping,
    DatasetToContactMapping,
    DatasetToUnitMapping,
    OrganizationMapping,
)
from legal.models import GeopoliticalEntity
from organization.models import Attribution, Organization, Unit
from organization.models import Contact as ContactModel
from thesaurus.models import ECH0166_THESAURUS_ID, Concept, Thesaurus


@pytest.fixture(name="dynamodb")
def fixture_dynamodb():
    """Mocks the boto3 session used for paginated DynamoDB access.

    Returns the client.

    Use it with pagination like this:

        def test_foo(dynamodb):
            dynamodb.get_paginator().paginate.return_value = [
                {"Items": [{"foo": 1}]},
                {"Items": [{"foo": 2}]},
            ]

    Use it with get item like this:

        def test_bar(dynamodb):
            dynamodb.get_item.return_value = {"Item": {"bar": 1}}

    """

    with patch("harvest.management.commands.import_harvest_tables.Session") as mock_session_cls:
        paginator = MagicMock()
        client = MagicMock()
        client.get_paginator.return_value = paginator
        session = MagicMock()
        session.client.return_value = client
        mock_session_cls.return_value = session
        yield client


# --------------------------------------------------------------------------------------------------
# Organizations
# --------------------------------------------------------------------------------------------------


@patch("organization.models.Client")
def test_command_creates_organizations(client, dynamodb, db):
    org_in = OrganizationImport(
        provider_id="ch.bafu",
        name_de="Bundesamt für Umwelt",
        name_fr="Office fédéral de l'environnement",
        name_en="Federal Office for the Environment",
        name_it="Ufficio federale dell'ambiente",
        name_rm="Uffizi federal per l'ambient",
        acronym_de="BAFU",
        acronym_fr="OFEV",
        acronym_en="FOEN",
        acronym_it="UFAM",
        acronym_rm="UFAM",
        attributions=[
            AttributionImport(
                attribution_id="ch.bafu.1",
                name_de="BAFU",
                name_fr="OFEV",
                name_en="FOEN",
                name_it="UFAM",
                name_rm="UFAM",
                description_de="Bundesamt für Umwelt",
                description_fr="Office fédéral de l'environnement",
                description_en="Federal Office for the Environment",
                description_it="Ufficio federale dell'ambiente",
                description_rm="Uffizi federal per l'ambient",
                url_de="https://bafu.admin.ch/de/home.html",
                url_fr="https://bafu.admin.ch/fr/home.html",
                url_en="https://bafu.admin.ch/en/home.html",
                url_it="https://bafu.admin.ch/it/home.html",
                url_rm="https://bafu.admin.ch/rm/home.html",
                created="2024-01-01T00:00:00Z",
                updated="2024-01-01T00:00:00Z",
            )
        ],
    )

    geopolitical_entity = GeopoliticalEntity.objects.create(
        geopolitical_entity_id="1",
        parent=None,
        type="federal",
        name_de="Bund",
        name_fr="Confédération",
        name_it="Confederazione",
        name_rm="Confederaziun",
        abbr="CH",
    )

    dynamodb.get_paginator().paginate.return_value = [{"Items": [org_in.as_dynamodb_item()]}]

    out = StringIO()
    call_command("import_harvest_tables", organizations=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Organization with provider_id ch.bafu does not exist yet, creating a new one" in out

    org_out = Organization.objects.get()
    assert org_out
    assert org_out.data_source == Organization.DataSource.BOD_CONTACT_ORGANIZATION
    assert org_out.external_ids == [
        {
            "source": Organization.DataSource.BOD_CONTACT_ORGANIZATION,
            "id": "ch.bafu",
        }
    ]
    assert org_out.sgid == "org_bafu"
    assert org_out.organization_id == "ch.bafu"
    assert org_out.name_de == "Bundesamt für Umwelt"
    assert org_out.name_fr == "Office fédéral de l'environnement"
    assert org_out.name_en == "Federal Office for the Environment"
    assert org_out.name_it == "Ufficio federale dell'ambiente"
    assert org_out.name_rm == "Uffizi federal per l'ambient"
    assert org_out.abbreviation_de == "BAFU"
    assert org_out.abbreviation_fr == "OFEV"
    assert org_out.abbreviation_en == "FOEN"
    assert org_out.abbreviation_it == "UFAM"
    assert org_out.abbreviation_rm == "UFAM"
    assert org_out.attribution_set.count() == 1

    attribution = org_out.attribution_set.get()
    assert org_out.data_source == Attribution.DataSource.BOD_CONTACT_ORGANIZATION
    assert org_out.external_ids == [
        {
            "source": Attribution.DataSource.BOD_CONTACT_ORGANIZATION,
            "id": "ch.bafu",
        }
    ]
    assert attribution.attribution_id == "ch.bafu.1"
    assert attribution.abbreviation_de == "BAFU"
    assert attribution.abbreviation_fr == "OFEV"
    assert attribution.abbreviation_en == "FOEN"
    assert attribution.abbreviation_it == "UFAM"
    assert attribution.abbreviation_rm == "UFAM"
    assert attribution.name_de == "Bundesamt für Umwelt"
    assert attribution.name_fr == "Office fédéral de l'environnement"
    assert attribution.name_en == "Federal Office for the Environment"
    assert attribution.name_it == "Ufficio federale dell'ambiente"
    assert attribution.name_rm == "Uffizi federal per l'ambient"
    assert attribution.url_de == "https://bafu.admin.ch/de/home.html"
    assert attribution.url_fr == "https://bafu.admin.ch/fr/home.html"
    assert attribution.url_en == "https://bafu.admin.ch/en/home.html"
    assert attribution.url_it == "https://bafu.admin.ch/it/home.html"
    assert attribution.url_rm == "https://bafu.admin.ch/rm/home.html"
    assert org_out.data_source == Organization.DataSource.BOD_CONTACT_ORGANIZATION
    assert org_out.external_ids == [
        {"source": Organization.DataSource.BOD_CONTACT_ORGANIZATION, "id": "ch.bafu"}
    ]
    assert org_out.geopolitical_entity == geopolitical_entity


@patch("organization.models.Client")
def test_command_federal_geopolitical_entity_not_existing(client, dynamodb, db):
    org_in = OrganizationImport(
        provider_id="ch.bafu",
        name_de="Bundesamt für Umwelt",
        name_fr="Office fédéral de l'environnement",
        name_en="Federal Office for the Environment",
        name_it="Ufficio federale dell'ambiente",
        name_rm="Uffizi federal per l'ambient",
        acronym_de="BAFU",
        acronym_fr="OFEV",
        acronym_en="FOEN",
        acronym_it="UFAM",
        acronym_rm="UFAM",
        attributions=[
            AttributionImport(
                attribution_id="ch.bafu.1",
                name_de="BAFU",
                name_fr="OFEV",
                name_en="FOEN",
                name_it="UFAM",
                name_rm="UFAM",
                description_de="Bundesamt für Umwelt",
                description_fr="Office fédéral de l'environnement",
                description_en="Federal Office for the Environment",
                description_it="Ufficio federale dell'ambiente",
                description_rm="Uffizi federal per l'ambient",
                url_de="https://bafu.admin.ch/de/home.html",
                url_fr="https://bafu.admin.ch/fr/home.html",
                url_en="https://bafu.admin.ch/en/home.html",
                url_it="https://bafu.admin.ch/it/home.html",
                url_rm="https://bafu.admin.ch/rm/home.html",
                created="2024-01-01T00:00:00Z",
                updated="2024-01-01T00:00:00Z",
            )
        ],
    )

    dynamodb.get_paginator().paginate.return_value = [{"Items": [org_in.as_dynamodb_item()]}]

    out = StringIO()
    call_command("import_harvest_tables", organizations=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Federal geopolitical entity is None! Import geopolitical entities first" in out

    assert Organization.objects.first()


@patch("organization.models.Client")
def test_command_updates_organizations(client, dynamodb, db):
    org = Organization(
        sgid="org_bafu",
        organization_id="ch.bafu",
        name_de="x",
        name_fr="x",
        name_en="x",
        name_it="x",
        name_rm="x",
        abbreviation_de="x",
        abbreviation_fr="x",
        abbreviation_en="x",
        abbreviation_it="x",
        abbreviation_rm="x",
        data_source=Organization.DataSource.BOD_CONTACT_ORGANIZATION,
        external_ids=[],
    )
    org.save()
    org.attribution_set.create(
        attribution_id="ch.bafu.1",
        abbreviation_de="x",
        abbreviation_fr="x",
        abbreviation_en="x",
        abbreviation_it="x",
        abbreviation_rm="x",
        name_de="x",
        name_fr="x",
        name_en="x",
        name_it="x",
        name_rm="x",
        url_de="https://some.valid.url",
        url_fr="https://some.valid.url",
        url_en="https://some.valid.url",
        url_it="https://some.valid.url",
        url_rm="https://some.valid.url",
        data_source=Attribution.DataSource.BOD_CONTACT_ORGANIZATION,
        external_ids=[],
    )

    org_in = OrganizationImport(
        provider_id="ch.bafu",
        name_de="Bundesamt für Umwelt",
        name_fr="Office fédéral de l'environnement",
        name_en="Federal Office for the Environment",
        name_it="Ufficio federale dell'ambiente",
        name_rm="Uffizi federal per l'ambient",
        acronym_de="BAFU",
        acronym_fr="OFEV",
        acronym_en="FOEN",
        acronym_it="UFAM",
        acronym_rm="UFAM",
        attributions=[
            AttributionImport(
                attribution_id="ch.bafu.1",
                name_de="BAFU",
                name_fr="OFEV",
                name_en="FOEN",
                name_it="UFAM",
                name_rm="UFAM",
                description_de="Bundesamt für Umwelt",
                description_fr="Office fédéral de l'environnement",
                description_en="Federal Office for the Environment",
                description_it="Ufficio federale dell'ambiente",
                description_rm="Uffizi federal per l'ambient",
                url_de="https://bafu.admin.ch/de/home.html",
                url_fr="https://bafu.admin.ch/fr/home.html",
                url_en="https://bafu.admin.ch/en/home.html",
                url_it="https://bafu.admin.ch/it/home.html",
                url_rm="https://bafu.admin.ch/rm/home.html",
                created="2024-01-01T00:00:00Z",
                updated="2024-01-01T00:00:00Z",
            )
        ],
    )

    geopolitical_entity = GeopoliticalEntity.objects.create(
        geopolitical_entity_id="1",
        parent=None,
        type="federal",
        name_de="Bund",
        name_fr="Confédération",
        name_it="Confederazione",
        name_rm="Confederaziun",
        abbr="CH",
    )

    dynamodb.get_paginator().paginate.return_value = [{"Items": [org_in.as_dynamodb_item()]}]

    out = StringIO()
    call_command("import_harvest_tables", organizations=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Organization with provider_id ch.bafu already exists" in out

    org_out = Organization.objects.get()
    assert org_out
    assert org_out.organization_id == "ch.bafu"
    assert org_out.name_de == "Bundesamt für Umwelt"
    assert org_out.name_fr == "Office fédéral de l'environnement"
    assert org_out.name_en == "Federal Office for the Environment"
    assert org_out.name_it == "Ufficio federale dell'ambiente"
    assert org_out.name_rm == "Uffizi federal per l'ambient"
    assert org_out.abbreviation_de == "BAFU"
    assert org_out.abbreviation_fr == "OFEV"
    assert org_out.abbreviation_en == "FOEN"
    assert org_out.abbreviation_it == "UFAM"
    assert org_out.abbreviation_rm == "UFAM"
    assert org_out.attribution_set.count() == 1

    attribution = org_out.attribution_set.get()
    assert attribution.attribution_id == "ch.bafu.1"
    assert attribution.abbreviation_de == "BAFU"
    assert attribution.abbreviation_fr == "OFEV"
    assert attribution.abbreviation_en == "FOEN"
    assert attribution.abbreviation_it == "UFAM"
    assert attribution.abbreviation_rm == "UFAM"
    assert attribution.name_de == "Bundesamt für Umwelt"
    assert attribution.name_fr == "Office fédéral de l'environnement"
    assert attribution.name_en == "Federal Office for the Environment"
    assert attribution.name_it == "Ufficio federale dell'ambiente"
    assert attribution.name_rm == "Uffizi federal per l'ambient"
    assert attribution.url_de == "https://bafu.admin.ch/de/home.html"
    assert attribution.url_fr == "https://bafu.admin.ch/fr/home.html"
    assert attribution.url_en == "https://bafu.admin.ch/en/home.html"
    assert attribution.url_it == "https://bafu.admin.ch/it/home.html"
    assert attribution.url_rm == "https://bafu.admin.ch/rm/home.html"
    assert org_out.data_source == Organization.DataSource.BOD_CONTACT_ORGANIZATION
    assert org_out.external_ids == [
        {"source": Organization.DataSource.BOD_CONTACT_ORGANIZATION, "id": "ch.bafu"}
    ]
    assert org_out.geopolitical_entity == geopolitical_entity


@patch("organization.models.Client")
def test_command_uses_one_to_one_organization_mapping(client, dynamodb, db):
    org_1 = Organization(
        sgid="org_bafu1",
        organization_id="ch.bafu1",
        name_de="x",
        name_fr="x",
        name_en="x",
        name_it="x",
        name_rm="x",
        abbreviation_de="x",
        abbreviation_fr="x",
        abbreviation_en="x",
        abbreviation_it="x",
        abbreviation_rm="x",
        data_source=Organization.DataSource.BOD_CONTACT_ORGANIZATION,
        external_ids=[
            {"source": Organization.DataSource.BOD_CONTACT_ORGANIZATION, "id": "ch.bafu"}
        ],
    )
    org_1.save()
    org_1.attribution_set.create(
        attribution_id="ch.bafu.1",
        abbreviation_de="x",
        abbreviation_fr="x",
        abbreviation_en="x",
        abbreviation_it="x",
        abbreviation_rm="x",
        name_de="x",
        name_fr="x",
        name_en="x",
        name_it="x",
        name_rm="x",
        url_de="https://some.valid.url",
        url_fr="https://some.valid.url",
        url_en="https://some.valid.url",
        url_it="https://some.valid.url",
        url_rm="https://some.valid.url",
        data_source=Attribution.DataSource.BOD_CONTACT_ORGANIZATION,
    )

    org_2 = Organization(
        sgid="org_bafu2",
        organization_id="ch.bafu2",
        name_de="x",
        name_fr="x",
        name_en="x",
        name_it="x",
        name_rm="x",
        abbreviation_de="x",
        abbreviation_fr="x",
        abbreviation_en="x",
        abbreviation_it="x",
        abbreviation_rm="x",
        data_source=Organization.DataSource.BOD_CONTACT_ORGANIZATION,
        external_ids=[
            {"source": Organization.DataSource.BOD_CONTACT_ORGANIZATION, "id": "ch.bafu"}
        ],
    )
    org_2.save()

    org_in = OrganizationImport(
        provider_id="ch.bafu",
        name_de="Bundesamt für Umwelt",
        name_fr="Office fédéral de l'environnement",
        name_en="Federal Office for the Environment",
        name_it="Ufficio federale dell'ambiente",
        name_rm="Uffizi federal per l'ambient",
        acronym_de="BAFU",
        acronym_fr="OFEV",
        acronym_en="FOEN",
        acronym_it="UFAM",
        acronym_rm="UFAM",
        attributions=[
            AttributionImport(
                attribution_id="ch.bafu.1",
                name_de="BAFU",
                name_fr="OFEV",
                name_en="FOEN",
                name_it="UFAM",
                name_rm="UFAM",
                description_de="Bundesamt für Umwelt",
                description_fr="Office fédéral de l'environnement",
                description_en="Federal Office for the Environment",
                description_it="Ufficio federale dell'ambiente",
                description_rm="Uffizi federal per l'ambient",
                url_de="https://bafu.admin.ch/de/home.html",
                url_fr="https://bafu.admin.ch/fr/home.html",
                url_en="https://bafu.admin.ch/en/home.html",
                url_it="https://bafu.admin.ch/it/home.html",
                url_rm="https://bafu.admin.ch/rm/home.html",
                created="2024-01-01T00:00:00Z",
                updated="2024-01-01T00:00:00Z",
            )
        ],
    )

    OrganizationMapping(
        provider_id_prefix="ch.bafu", organization_id="ch.bafu1", update=True
    ).save()

    dynamodb.get_paginator().paginate.return_value = [{"Items": [org_in.as_dynamodb_item()]}]

    out = StringIO()
    call_command("import_harvest_tables", organizations=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Mapping found for provider_id ch.bafu : ch.bafu1" in out
    assert "Obsolete organizations found: ch.bafu2" in out

    org_1.refresh_from_db()
    assert org_1.organization_id == "ch.bafu1"
    assert org_1.name_de == "Bundesamt für Umwelt"
    assert org_1.name_fr == "Office fédéral de l'environnement"
    assert org_1.name_en == "Federal Office for the Environment"
    assert org_1.name_it == "Ufficio federale dell'ambiente"
    assert org_1.name_rm == "Uffizi federal per l'ambient"
    assert org_1.abbreviation_de == "BAFU"
    assert org_1.abbreviation_fr == "OFEV"
    assert org_1.abbreviation_en == "FOEN"
    assert org_1.abbreviation_it == "UFAM"
    assert org_1.abbreviation_rm == "UFAM"
    assert org_1.attribution_set.count() == 1
    attribution = org_1.attribution_set.first()
    assert attribution.attribution_id == "ch.bafu.1"
    assert attribution.abbreviation_de == "BAFU"
    assert attribution.abbreviation_fr == "OFEV"
    assert attribution.abbreviation_en == "FOEN"
    assert attribution.abbreviation_it == "UFAM"
    assert attribution.abbreviation_rm == "UFAM"
    assert attribution.name_de == "Bundesamt für Umwelt"
    assert attribution.name_fr == "Office fédéral de l'environnement"
    assert attribution.name_en == "Federal Office for the Environment"
    assert attribution.name_it == "Ufficio federale dell'ambiente"
    assert attribution.name_rm == "Uffizi federal per l'ambient"
    assert attribution.url_de == "https://bafu.admin.ch/de/home.html"
    assert attribution.url_fr == "https://bafu.admin.ch/fr/home.html"
    assert attribution.url_en == "https://bafu.admin.ch/en/home.html"
    assert attribution.url_it == "https://bafu.admin.ch/it/home.html"
    assert attribution.url_rm == "https://bafu.admin.ch/rm/home.html"
    assert org_1.data_source == Organization.DataSource.BOD_CONTACT_ORGANIZATION
    assert org_1.external_ids == [
        {"source": Organization.DataSource.BOD_CONTACT_ORGANIZATION, "id": "ch.bafu"}
    ]

    org_2.refresh_from_db()
    assert org_2.external_ids == []


@patch("organization.models.Client")
def test_command_uses_one_to_many_organization_mapping(client, dynamodb, db):
    org = Organization(
        sgid="org_bafu",
        organization_id="ch.bafu",
        name_de="x",
        name_fr="x",
        name_en="x",
        name_it="x",
        name_rm="x",
        abbreviation_de="x",
        abbreviation_fr="x",
        abbreviation_en="x",
        abbreviation_it="x",
        abbreviation_rm="x",
        data_source=Organization.DataSource.BOD_CONTACT_ORGANIZATION,
        external_ids=[],
    )
    org.save()

    org_in_1 = OrganizationImport(
        provider_id="ch.bafu1",
        name_de="y",
        name_fr="y",
        name_en="y",
        name_it="y",
        name_rm="y",
        acronym_de="y",
        acronym_fr="y",
        acronym_en="y",
        acronym_it="y",
        acronym_rm="y",
        attributions=[
            AttributionImport(
                attribution_id="ch.bafu",
                name_de="x",
                name_fr="x",
                name_en="x",
                name_it="x",
                name_rm="x",
                description_de="x",
                description_fr="x",
                description_en="x",
                description_it="x",
                description_rm="x",
                url_de="https://some.valid.url",
                url_fr="https://some.valid.url",
                url_en="https://some.valid.url",
                url_it="https://some.valid.url",
                url_rm="https://some.valid.url",
                created="2024-01-01T00:00:00Z",
                updated="2024-01-01T00:00:00Z",
            )
        ],
    )
    org_in_2 = OrganizationImport(
        provider_id="ch.bafu2",
        name_de="Bundesamt für Umwelt",
        name_fr="Office fédéral de l'environnement",
        name_en="Federal Office for the Environment",
        name_it="Ufficio federale dell'ambiente",
        name_rm="Uffizi federal per l'ambient",
        acronym_de="BAFU",
        acronym_fr="OFEV",
        acronym_en="FOEN",
        acronym_it="UFAM",
        acronym_rm="UFAM",
        attributions=[
            AttributionImport(
                attribution_id="ch.bafu",
                name_de="BAFU",
                name_fr="OFEV",
                name_en="FOEN",
                name_it="UFAM",
                name_rm="UFAM",
                description_de="Bundesamt für Umwelt",
                description_fr="Office fédéral de l'environnement",
                description_en="Federal Office for the Environment",
                description_it="Ufficio federale dell'ambiente",
                description_rm="Uffizi federal per l'ambient",
                url_de="https://bafu.admin.ch/de/home.html",
                url_fr="https://bafu.admin.ch/fr/home.html",
                url_en="https://bafu.admin.ch/en/home.html",
                url_it="https://bafu.admin.ch/it/home.html",
                url_rm="https://bafu.admin.ch/rm/home.html",
                created="2024-01-01T00:00:00Z",
                updated="2024-01-01T00:00:00Z",
            )
        ],
    )

    OrganizationMapping(
        provider_id_prefix="ch.bafu1", organization_id="ch.bafu", update=False
    ).save()
    OrganizationMapping(
        provider_id_prefix="ch.bafu2", organization_id="ch.bafu", update=True
    ).save()

    dynamodb.get_paginator().paginate.return_value = [
        {"Items": [org_in_1.as_dynamodb_item(), org_in_2.as_dynamodb_item()]}
    ]

    out = StringIO()
    call_command("import_harvest_tables", organizations=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Mapping found for provider_id ch.bafu1 : ch.bafu" in out
    assert "Mapping found for provider_id ch.bafu2 : ch.bafu" in out

    org.refresh_from_db()
    assert org.organization_id == "ch.bafu"
    assert org.name_de == "Bundesamt für Umwelt"
    assert org.name_fr == "Office fédéral de l'environnement"
    assert org.name_en == "Federal Office for the Environment"
    assert org.name_it == "Ufficio federale dell'ambiente"
    assert org.name_rm == "Uffizi federal per l'ambient"
    assert org.abbreviation_de == "BAFU"
    assert org.abbreviation_fr == "OFEV"
    assert org.abbreviation_en == "FOEN"
    assert org.abbreviation_it == "UFAM"
    assert org.abbreviation_rm == "UFAM"
    assert org.attribution_set.count() == 1

    attribution = org.attribution_set.get()
    assert attribution.attribution_id == "ch.bafu"
    assert attribution.abbreviation_de == "BAFU"
    assert attribution.abbreviation_fr == "OFEV"
    assert attribution.abbreviation_en == "FOEN"
    assert attribution.abbreviation_it == "UFAM"
    assert attribution.abbreviation_rm == "UFAM"
    assert attribution.name_de == "Bundesamt für Umwelt"
    assert attribution.name_fr == "Office fédéral de l'environnement"
    assert attribution.name_en == "Federal Office for the Environment"
    assert attribution.name_it == "Ufficio federale dell'ambiente"
    assert attribution.name_rm == "Uffizi federal per l'ambient"
    assert attribution.url_de == "https://bafu.admin.ch/de/home.html"
    assert attribution.url_fr == "https://bafu.admin.ch/fr/home.html"
    assert attribution.url_en == "https://bafu.admin.ch/en/home.html"
    assert attribution.url_it == "https://bafu.admin.ch/it/home.html"
    assert attribution.url_rm == "https://bafu.admin.ch/rm/home.html"
    assert org.data_source == Organization.DataSource.BOD_CONTACT_ORGANIZATION
    assert org.external_ids == [
        {"source": Organization.DataSource.BOD_CONTACT_ORGANIZATION, "id": "ch.bafu1"},
        {"source": Organization.DataSource.BOD_CONTACT_ORGANIZATION, "id": "ch.bafu2"},
    ]


@patch("organization.models.Client")
def test_command_cleans_organizations(client, dynamodb, db):
    Organization(
        sgid="org_unused",
        organization_id="ch.unused",
        name_de="x",
        name_fr="x",
        name_en="x",
        name_it="x",
        name_rm="x",
        abbreviation_de="x",
        abbreviation_fr="x",
        abbreviation_en="x",
        abbreviation_it="x",
        abbreviation_rm="x",
        data_source=Organization.DataSource.BOD_CONTACT_ORGANIZATION,
        external_ids=[
            {"source": Organization.DataSource.BOD_CONTACT_ORGANIZATION, "id": "ch.unused"}
        ],
    ).save()
    Organization(
        sgid="org_bafu",
        organization_id="ch.bafu",
        name_de="x",
        name_fr="x",
        name_en="x",
        name_it="x",
        name_rm="x",
        abbreviation_de="x",
        abbreviation_fr="x",
        abbreviation_en="x",
        abbreviation_it="x",
        abbreviation_rm="x",
        data_source=Organization.DataSource.BOD_CONTACT_ORGANIZATION,
        external_ids=[
            {"source": Organization.DataSource.BOD_CONTACT_ORGANIZATION, "id": "ch.bafu"}
        ],
    ).save()
    Organization(
        sgid="org_bafu-copy",
        organization_id="ch.bafu-copy",
        name_de="x",
        name_fr="x",
        name_en="x",
        name_it="x",
        name_rm="x",
        abbreviation_de="x",
        abbreviation_fr="x",
        abbreviation_en="x",
        abbreviation_it="x",
        abbreviation_rm="x",
        data_source=Organization.DataSource.BOD_CONTACT_ORGANIZATION,
        external_ids=[
            {"source": Organization.DataSource.BOD_CONTACT_ORGANIZATION, "id": "ch.bafu"}
        ],
    ).save()

    org_in = OrganizationImport(
        provider_id="ch.bafu",
        name_de="Bundesamt für Umwelt",
        name_fr="Office fédéral de l'environnement",
        name_en="Federal Office for the Environment",
        name_it="Ufficio federale dell'ambiente",
        name_rm="Uffizi federal per l'ambient",
        acronym_de="BAFU",
        acronym_fr="OFEV",
        acronym_en="FOEN",
        acronym_it="UFAM",
        acronym_rm="UFAM",
        attributions=[],
    )

    dynamodb.get_paginator().paginate.return_value = [{"Items": [org_in.as_dynamodb_item()]}]

    # only report
    out = StringIO()
    call_command("import_harvest_tables", organizations=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Organizations with removed external IDs found: ch.unused" in out
    assert "Obsolete organizations found: ch.bafu-copy" in out

    assert Organization.objects.count() == 3

    # clean
    out = StringIO()
    call_command("import_harvest_tables", organizations=True, clean=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Removing obsolete external ID ch.unused from organizations" in out
    assert "Removing obsolete organization ch.bafu-copy" in out
    assert "Removing obsolete organization ch.unused" in out

    assert Organization.objects.count() == 1
    assert Organization.objects.filter(organization_id="ch.bafu").first()


@patch("organization.models.Client")
def test_command_cleans_attributions(client, dynamodb, db):
    organization = Organization(
        sgid="org_bafu",
        organization_id="ch.bafu",
        name_de="Bundesamt für Umwelt",
        name_fr="Office fédéral de l'environnement",
        name_en="Federal Office for the Environment",
        abbreviation_de="BAFU",
        abbreviation_fr="OFEV",
        abbreviation_en="FOEN",
        data_source=Organization.DataSource.BOD_CONTACT_ORGANIZATION,
        external_ids=[
            {"source": Organization.DataSource.BOD_CONTACT_ORGANIZATION, "id": "ch.bafu"}
        ],
    )
    organization.save()
    Attribution(
        organization=organization,
        attribution_id="ch.bafu",
        name_de="Bundesamt für Umwelt",
        name_fr="Office fédéral de l'environnement",
        name_en="Federal Office for the Environment",
        abbreviation_de="BAFU",
        abbreviation_fr="OFEV",
        abbreviation_en="FOEN",
        data_source=Attribution.DataSource.BOD_CONTACT_ORGANIZATION,
        external_ids=[{"source": Attribution.DataSource.BOD_CONTACT_ORGANIZATION, "id": "ch.bafu"}],
    ).save()
    Attribution(
        organization=organization,
        attribution_id="ch.removed",
        name_de="Bundesamt für Umwelt",
        name_fr="Office fédéral de l'environnement",
        name_en="Federal Office for the Environment",
        abbreviation_de="BAFU",
        abbreviation_fr="OFEV",
        abbreviation_en="FOEN",
        data_source=Attribution.DataSource.BOD_CONTACT_ORGANIZATION,
        external_ids=[
            {"source": Attribution.DataSource.BOD_CONTACT_ORGANIZATION, "id": "ch.removed"}
        ],
    ).save()
    Attribution(
        organization=organization,
        attribution_id="ch.obsolete",
        name_de="Bundesamt für Umwelt",
        name_fr="Office fédéral de l'environnement",
        name_en="Federal Office for the Environment",
        abbreviation_de="BAFU",
        abbreviation_fr="OFEV",
        abbreviation_en="FOEN",
        data_source=Attribution.DataSource.BOD_CONTACT_ORGANIZATION,
        external_ids=[],
    ).save()

    org_in = OrganizationImport(
        provider_id="ch.bafu",
        name_de="Bundesamt für Umwelt",
        name_fr="Office fédéral de l'environnement",
        name_en="Federal Office for the Environment",
        name_it="Ufficio federale dell'ambiente",
        name_rm="Uffizi federal per l'ambient",
        acronym_de="BAFU",
        acronym_fr="OFEV",
        acronym_en="FOEN",
        acronym_it="UFAM",
        acronym_rm="UFAM",
        attributions=[
            AttributionImport(
                attribution_id="ch.bafu",
                name_de="x",
                name_fr="x",
                name_en="x",
                name_it="x",
                name_rm="x",
                description_de="x",
                description_fr="x",
                description_en="x",
                description_it="x",
                description_rm="x",
                url_de="https://some.valid.url",
                url_fr="https://some.valid.url",
                url_en="https://some.valid.url",
                url_it="https://some.valid.url",
                url_rm="https://some.valid.url",
                created="2024-01-01T00:00:00Z",
                updated="2024-01-01T00:00:00Z",
            )
        ],
    )

    dynamodb.get_paginator().paginate.return_value = [{"Items": [org_in.as_dynamodb_item()]}]

    # only report
    out = StringIO()
    call_command("import_harvest_tables", organizations=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Attributions with removed external IDs found: ch.removed" in out
    assert "Obsolete attributions found: ch.obsolete" in out

    assert Attribution.objects.count() == 3

    # clean
    out = StringIO()
    call_command("import_harvest_tables", organizations=True, clean=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Removing obsolete external ID ch.removed from attributions" in out
    assert "Removing obsolete attribution ch.obsolete" in out
    assert "Removing obsolete attribution ch.removed" in out

    assert Attribution.objects.count() == 1
    assert Attribution.objects.filter(attribution_id="ch.bafu").first()


# --------------------------------------------------------------------------------------------------
# Datasets
# --------------------------------------------------------------------------------------------------


def test_command_creates_dataset(dynamodb, db):
    ds_in = DatasetImport(
        dataset_id="ch.bafu.moose",
        title_de="Rote Liste Moose (Gefährdung der Moose in der Schweiz)",
        title_fr="Liste rouge mousses (Menaces pesant sur les mousses en Suisse)",
        title_en="Red list bryophytes (Threats to Mosses in Switzerland)",
        title_it="Lista rossa delle biofite minacciate (Minaccia per i muschi in Svizzera)",
        title_rm="Glista cotschna dals mistgels (mistgels periclitads en Svizra)",
        title_short_de="Rote Liste Moose",
        title_short_fr="Liste rouge mousses",
        title_short_en="Red list bryophytes",
        title_short_it="Lista rossa delle biofite minacciate",
        title_short_rm="Glista cotschna dals mistgels",
        description_de="Description (DE)",
        description_fr="Description (FR)",
        description_en="Description (EN)",
        description_it="Description (IT)",
        description_rm="Description (RM)",
        attribution=["ch.bafu"],
        provider=["ch.bafu"],
        geocat_id="abcd",
    )

    dynamodb.get_paginator().paginate.return_value = [{"Items": [ds_in.as_dynamodb_item()]}]

    out = StringIO()
    call_command("import_harvest_tables", datasets=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Dataset with dataset_id ch.bafu.moose does not exist yet, creating a new one." in out

    ds_out = Dataset.objects.first()
    assert ds_out
    assert ds_out.sgid == "dat_moose"
    assert ds_out.dataset_id == "ch.bafu.moose"
    assert ds_out.title_de == "Rote Liste Moose (Gefährdung der Moose in der Schweiz)"
    assert ds_out.title_fr == "Liste rouge mousses (Menaces pesant sur les mousses en Suisse)"
    assert ds_out.title_en == "Red list bryophytes (Threats to Mosses in Switzerland)"
    assert (
        ds_out.title_it
        == "Lista rossa delle biofite minacciate (Minaccia per i muschi in Svizzera)"
    )
    assert ds_out.title_rm == "Glista cotschna dals mistgels (mistgels periclitads en Svizra)"
    assert ds_out.title_short_de == "Rote Liste Moose"
    assert ds_out.title_short_fr == "Liste rouge mousses"
    assert ds_out.title_short_en == "Red list bryophytes"
    assert ds_out.title_short_it == "Lista rossa delle biofite minacciate"
    assert ds_out.title_short_rm == "Glista cotschna dals mistgels"
    assert ds_out.description_de == "Description (DE)"
    assert ds_out.description_fr == "Description (FR)"
    assert ds_out.description_en == "Description (EN)"
    assert ds_out.description_it == "Description (IT)"
    assert ds_out.description_rm == "Description (RM)"
    assert ds_out.geocat_id == "abcd"
    assert ds_out.data_source == Dataset.DataSource.BOD_DATASET
    assert ds_out.external_ids == [
        {"source": Dataset.DataSource.BOD_DATASET, "id": "ch.bafu.moose"}
    ]
    assert ds_out.status == Dataset.Status.PUBLISHED


def test_command_updates_dataset(dynamodb, db):
    Dataset(
        sgid="dat_moose",
        dataset_id="ch.bafu.moose",
        title_de="x",
        title_fr="x",
        title_en="x",
        title_it="x",
        title_rm="x",
        title_short_de="x",
        title_short_fr="x",
        title_short_en="x",
        title_short_it="x",
        title_short_rm="x",
        description_de="x",
        description_fr="x",
        description_en="x",
        description_it="x",
        description_rm="x",
        geocat_id="x",
        data_source=Dataset.DataSource.BOD_DATASET,
        external_ids=[],
        status=Dataset.Status.DRAFT,
    ).save()

    ds_in = DatasetImport(
        dataset_id="ch.bafu.moose",
        title_de="Rote Liste Moose (Gefährdung der Moose in der Schweiz)",
        title_fr="Liste rouge mousses (Menaces pesant sur les mousses en Suisse)",
        title_en="Red list bryophytes (Threats to Mosses in Switzerland)",
        title_it="Lista rossa delle biofite minacciate (Minaccia per i muschi in Svizzera)",
        title_rm="Glista cotschna dals mistgels (mistgels periclitads en Svizra)",
        title_short_de="Rote Liste Moose",
        title_short_fr="Liste rouge mousses",
        title_short_en="Red list bryophytes",
        title_short_it="Lista rossa delle biofite minacciate",
        title_short_rm="Glista cotschna dals mistgels",
        description_de="Description (DE)",
        description_fr="Description (FR)",
        description_en="Description (EN)",
        description_it="Description (IT)",
        description_rm="Description (RM)",
        attribution=["ch.bafu"],
        provider=["ch.bafu"],
        geocat_id="abcd",
    )

    dynamodb.get_paginator().paginate.return_value = [{"Items": [ds_in.as_dynamodb_item()]}]

    out = StringIO()
    call_command("import_harvest_tables", datasets=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Dataset with dataset_id ch.bafu.moose already exists" in out

    ds_out = Dataset.objects.first()
    assert ds_out
    assert ds_out.dataset_id == "ch.bafu.moose"
    assert ds_out.dataset_id == "ch.bafu.moose"
    assert ds_out.title_de == "Rote Liste Moose (Gefährdung der Moose in der Schweiz)"
    assert ds_out.title_fr == "Liste rouge mousses (Menaces pesant sur les mousses en Suisse)"
    assert ds_out.title_en == "Red list bryophytes (Threats to Mosses in Switzerland)"
    assert (
        ds_out.title_it
        == "Lista rossa delle biofite minacciate (Minaccia per i muschi in Svizzera)"
    )
    assert ds_out.title_rm == "Glista cotschna dals mistgels (mistgels periclitads en Svizra)"
    assert ds_out.title_short_de == "Rote Liste Moose"
    assert ds_out.title_short_fr == "Liste rouge mousses"
    assert ds_out.title_short_en == "Red list bryophytes"
    assert ds_out.title_short_it == "Lista rossa delle biofite minacciate"
    assert ds_out.title_short_rm == "Glista cotschna dals mistgels"
    assert ds_out.description_de == "Description (DE)"
    assert ds_out.description_fr == "Description (FR)"
    assert ds_out.description_en == "Description (EN)"
    assert ds_out.description_it == "Description (IT)"
    assert ds_out.description_rm == "Description (RM)"
    assert ds_out.geocat_id == "abcd"
    assert ds_out.data_source == Dataset.DataSource.BOD_DATASET
    assert ds_out.external_ids == [
        {"source": Dataset.DataSource.BOD_DATASET, "id": "ch.bafu.moose"}
    ]
    assert ds_out.status == Dataset.Status.DRAFT


def test_command_uses_one_to_one_dataset_mapping(dynamodb, db):
    ds_1 = Dataset(
        sgid="dat_moose1",
        dataset_id="ch.bafu.moose1",
        title_de="x",
        title_fr="x",
        title_en="x",
        title_it="x",
        title_rm="x",
        description_de="x",
        description_fr="x",
        description_en="x",
        description_it="x",
        description_rm="x",
        geocat_id="x1",
        data_source=Dataset.DataSource.BOD_DATASET,
        external_ids=[{"source": Dataset.DataSource.BOD_DATASET, "id": "ch.bafu.moose"}],
    )
    ds_1.save()
    ds_2 = Dataset(
        sgid="dat_moose2",
        dataset_id="ch.bafu.moose2",
        title_de="x",
        title_fr="x",
        title_en="x",
        title_it="x",
        title_rm="x",
        description_de="x",
        description_fr="x",
        description_en="x",
        description_it="x",
        description_rm="x",
        geocat_id="x2",
        data_source=Dataset.DataSource.BOD_DATASET,
        external_ids=[{"source": Dataset.DataSource.BOD_DATASET, "id": "ch.bafu.moose"}],
    )
    ds_2.save()

    ds_in = DatasetImport(
        dataset_id="ch.bafu.moose",
        title_de="Rote Liste Moose",
        title_fr="Liste rouge mousses",
        title_en="Red list bryophytes",
        title_it="Lista rossa delle biofite minacciate",
        title_rm="Glista cotschna dals mistgels",
        title_short_de=None,
        title_short_fr=None,
        title_short_en=None,
        title_short_it=None,
        title_short_rm=None,
        description_de="Description (DE)",
        description_fr="Description (FR)",
        description_en="Description (EN)",
        description_it="Description (IT)",
        description_rm="Description (RM)",
        attribution=["ch.bafu"],
        provider=["ch.bafu"],
        geocat_id="abcd",
    )

    mapping = DatasetMapping(
        dataset_id_prefix="ch.bafu.moose",
        dataset_id="ch.bafu.moose1",
        enabled_for_bod_dataset=False,
        update=False,
    )
    mapping.save()

    dynamodb.get_paginator().paginate.return_value = [{"Items": [ds_in.as_dynamodb_item()]}]

    # -------------------------------
    # Mapping not used if not enabled
    # -------------------------------
    out = StringIO()
    call_command("import_harvest_tables", datasets=True, verbosity=2, stdout=out)
    out = out.getvalue()

    ds_1.refresh_from_db()
    assert ds_1.external_ids == []

    # -------------------------------
    # Update flag not yet set
    # -------------------------------
    mapping.enabled_for_bod_dataset = True
    mapping.save()

    out = StringIO()
    call_command("import_harvest_tables", datasets=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Mapping found for dataset_id ch.bafu.moose : ch.bafu.moose1" in out
    assert "Obsolete datasets found: ch.bafu.moose, ch.bafu.moose2" in out

    ds_1.refresh_from_db()
    assert ds_1.external_ids == [{"source": Dataset.DataSource.BOD_DATASET, "id": "ch.bafu.moose"}]
    assert ds_1.title_de == "x"

    # -------------------------------
    # Mapping used
    # -------------------------------
    mapping.update = True
    mapping.save()

    ds_3 = Dataset.objects.filter(dataset_id="ch.bafu.moose").first()
    ds_3.geocat_id = "_obosolete_"
    ds_3.save()

    out = StringIO()
    call_command("import_harvest_tables", datasets=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Mapping found for dataset_id ch.bafu.moose : ch.bafu.moose1" in out
    assert "Obsolete datasets found: ch.bafu.moose, ch.bafu.moose2" in out

    ds_1.refresh_from_db()
    assert ds_1.dataset_id == "ch.bafu.moose1"
    assert ds_1.title_de == "Rote Liste Moose"
    assert ds_1.title_fr == "Liste rouge mousses"
    assert ds_1.title_en == "Red list bryophytes"
    assert ds_1.title_it == "Lista rossa delle biofite minacciate"
    assert ds_1.title_rm == "Glista cotschna dals mistgels"
    assert ds_1.description_de == "Description (DE)"
    assert ds_1.description_fr == "Description (FR)"
    assert ds_1.description_en == "Description (EN)"
    assert ds_1.description_it == "Description (IT)"
    assert ds_1.description_rm == "Description (RM)"
    assert ds_1.geocat_id == "abcd"
    assert ds_1.data_source == Dataset.DataSource.BOD_DATASET
    assert ds_1.external_ids == [{"source": Dataset.DataSource.BOD_DATASET, "id": "ch.bafu.moose"}]

    ds_2.refresh_from_db()
    assert ds_2.external_ids == []


def test_command_uses_one_to_many_dataset_mapping(dynamodb, db):
    ds = Dataset(
        sgid="dat_moose",
        dataset_id="ch.bafu.moose",
        title_de="x",
        title_fr="x",
        title_en="x",
        title_it="x",
        title_rm="x",
        description_de="x",
        description_fr="x",
        description_en="x",
        description_it="x",
        description_rm="x",
        geocat_id="x",
        data_source=Dataset.DataSource.BOD_DATASET,
        external_ids=[],
    )
    ds.save()

    ds_in_1 = DatasetImport(
        dataset_id="ch.bafu.moose1",
        title_de="y",
        title_fr="y",
        title_en="y",
        title_it="y",
        title_rm="y",
        title_short_de=None,
        title_short_fr=None,
        title_short_en=None,
        title_short_it=None,
        title_short_rm=None,
        description_de="y",
        description_fr="y",
        description_en="y",
        description_it="y",
        description_rm="y",
        attribution=["ch.bafu"],
        provider=["ch.bafu"],
        geocat_id="y",
    )
    ds_in_2 = DatasetImport(
        dataset_id="ch.bafu.moose2",
        title_de="Rote Liste Moose",
        title_fr="Liste rouge mousses",
        title_en="Red list bryophytes",
        title_it="Lista rossa delle biofite minacciate",
        title_rm="Glista cotschna dals mistgels",
        title_short_de=None,
        title_short_fr=None,
        title_short_en=None,
        title_short_it=None,
        title_short_rm=None,
        description_de="Description (DE)",
        description_fr="Description (FR)",
        description_en="Description (EN)",
        description_it="Description (IT)",
        description_rm="Description (RM)",
        attribution=["ch.bafu"],
        provider=["ch.bafu"],
        geocat_id="abcd",
    )

    DatasetMapping(
        dataset_id_prefix="ch.bafu.moose1", dataset_id="ch.bafu.moose", update=False
    ).save()
    DatasetMapping(
        dataset_id_prefix="ch.bafu.moose2", dataset_id="ch.bafu.moose", update=True
    ).save()

    dynamodb.get_paginator().paginate.return_value = [
        {"Items": [ds_in_1.as_dynamodb_item(), ds_in_2.as_dynamodb_item()]}
    ]

    out = StringIO()
    call_command("import_harvest_tables", datasets=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Mapping found for dataset_id ch.bafu.moose1 : ch.bafu.moose" in out
    assert "Mapping found for dataset_id ch.bafu.moose2 : ch.bafu.moose" in out

    ds.refresh_from_db()
    assert ds.dataset_id == "ch.bafu.moose"
    assert ds.title_de == "Rote Liste Moose"
    assert ds.title_fr == "Liste rouge mousses"
    assert ds.title_en == "Red list bryophytes"
    assert ds.title_it == "Lista rossa delle biofite minacciate"
    assert ds.title_rm == "Glista cotschna dals mistgels"
    assert ds.description_de == "Description (DE)"
    assert ds.description_fr == "Description (FR)"
    assert ds.description_en == "Description (EN)"
    assert ds.description_it == "Description (IT)"
    assert ds.description_rm == "Description (RM)"
    assert ds.geocat_id == "abcd"
    assert ds.data_source == Dataset.DataSource.BOD_DATASET
    assert ds.external_ids == [
        {"source": Dataset.DataSource.BOD_DATASET, "id": "ch.bafu.moose1"},
        {"source": Dataset.DataSource.BOD_DATASET, "id": "ch.bafu.moose2"},
    ]


def test_command_cleans_datasets(dynamodb, db):
    Dataset(
        sgid="dat_unused",
        dataset_id="ch.bafu.unused",
        title_de="x",
        title_fr="x",
        title_en="x",
        title_it="x",
        title_rm="x",
        description_de="x",
        description_fr="x",
        description_en="x",
        description_it="x",
        description_rm="x",
        geocat_id="x",
        data_source=Dataset.DataSource.BOD_DATASET,
        external_ids=[{"source": Dataset.DataSource.BOD_DATASET, "id": "ch.bafu.unused"}],
    ).save()
    Dataset(
        sgid="dat_moose",
        dataset_id="ch.bafu.moose",
        title_de="x",
        title_fr="x",
        title_en="x",
        title_it="x",
        title_rm="x",
        description_de="x",
        description_fr="x",
        description_en="x",
        description_it="x",
        description_rm="x",
        geocat_id="y",
        data_source=Dataset.DataSource.BOD_DATASET,
        external_ids=[{"source": Dataset.DataSource.BOD_DATASET, "id": "ch.bafu.moose"}],
    ).save()
    Dataset(
        sgid="dat_moose-copy",
        dataset_id="ch.bafu.moose-copy",
        title_de="x",
        title_fr="x",
        title_en="x",
        title_it="x",
        title_rm="x",
        description_de="x",
        description_fr="x",
        description_en="x",
        description_it="x",
        description_rm="x",
        geocat_id="z",
        data_source=Dataset.DataSource.BOD_DATASET,
        external_ids=[{"source": Dataset.DataSource.BOD_DATASET, "id": "ch.bafu.moose"}],
    ).save()

    ds_in = DatasetImport(
        dataset_id="ch.bafu.moose",
        title_de="Rote Liste Moose",
        title_fr="Liste rouge mousses",
        title_en="Red list bryophytes",
        title_it="Lista rossa delle biofite minacciate",
        title_rm="Glista cotschna dals mistgels",
        title_short_de=None,
        title_short_fr=None,
        title_short_en=None,
        title_short_it=None,
        title_short_rm=None,
        description_de="Description (DE)",
        description_fr="Description (FR)",
        description_en="Description (EN)",
        description_it="Description (IT)",
        description_rm="Description (RM)",
        attribution=["ch.bafu"],
        provider=["ch.bafu"],
        geocat_id="abcd",
    )

    dynamodb.get_paginator().paginate.return_value = [{"Items": [ds_in.as_dynamodb_item()]}]

    # only report
    out = StringIO()
    call_command("import_harvest_tables", datasets=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Datasets with removed external IDs found: ch.bafu.unused" in out
    assert "Obsolete datasets found: ch.bafu.moose-copy" in out

    assert Dataset.objects.count() == 3

    # clean
    out = StringIO()
    call_command("import_harvest_tables", datasets=True, clean=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Removing obsolete external ID ch.bafu.unused from datasets" in out
    assert "Removing obsolete dataset ch.bafu.moose-copy" in out
    assert "Removing obsolete dataset ch.bafu.unused" in out

    assert Dataset.objects.count() == 1
    assert Dataset.objects.filter(dataset_id="ch.bafu.moose").first()


@patch("organization.models.Client")
def test_command_matches_existing_dataset_provider(client, dynamodb, db):
    org = Organization(
        sgid="org_bafu",
        organization_id="ch.bafu",
        name_de="Bundesamt für Umwelt",
        name_fr="Office fédéral de l'environnement",
        name_en="Federal Office for the Environment",
        name_it="Ufficio federale dell'ambiente",
        name_rm="Uffizi federal per l'ambient",
        abbreviation_de="BAFU",
        abbreviation_fr="OFEV",
        abbreviation_en="FOEN",
        abbreviation_it="UFAM",
        abbreviation_rm="UFAM",
    )
    org.save()

    unit = Unit(organization=org, unit_id="ch.bafu.unit", name_de="x", name_fr="x", name_en="x")
    unit.save()

    ds = Dataset(
        sgid="dat_moose",
        dataset_id="ch.bafu.moose",
        title_de="x",
        title_fr="x",
        title_en="x",
        title_it="x",
        title_rm="x",
        description_de="x",
        description_fr="x",
        description_en="x",
        description_it="x",
        description_rm="x",
        geocat_id="y",
        data_source=Dataset.DataSource.BOD_DATASET,
        external_ids=[{"source": Dataset.DataSource.BOD_DATASET, "id": "ch.bafu.moose"}],
    )
    ds.save()

    DatasetToUnit(dataset=ds, unit=unit, role=DatasetToUnit.Role.OWNER).save()
    DatasetToUnit(dataset=ds, unit=unit, role=DatasetToUnit.Role.MAINTAINER).save()

    ds_in = DatasetImport(
        dataset_id="ch.bafu.moose",
        title_de="Rote Liste Moose",
        title_fr="Liste rouge mousses",
        title_en="Red list bryophytes",
        title_it="Lista rossa delle biofite minacciate",
        title_rm="Glista cotschna dals mistgels",
        title_short_de=None,
        title_short_fr=None,
        title_short_en=None,
        title_short_it=None,
        title_short_rm=None,
        description_de="Description (DE)",
        description_fr="Description (FR)",
        description_en="Description (EN)",
        description_it="Description (IT)",
        description_rm="Description (RM)",
        attribution=["ch.bafu"],
        provider=["ch.bafu"],
        geocat_id="abcd",
    )

    dynamodb.get_paginator().paginate.return_value = [{"Items": [ds_in.as_dynamodb_item()]}]

    out = StringIO()
    call_command("import_harvest_tables", datasets=True, verbosity=2, stdout=out)
    out = out.getvalue()

    ds.refresh_from_db()
    assert ds.dataset_id == "ch.bafu.moose"
    assert ds.data_source == Dataset.DataSource.BOD_DATASET
    assert ds.external_ids == [{"source": Dataset.DataSource.BOD_DATASET, "id": "ch.bafu.moose"}]
    assert {
        ds_unit.role: (ds_unit.unit.organization.organization_id, ds_unit.unit.unit_id)
        for ds_unit in ds.dataset_units.all()
    } == {
        "maintainer": ("ch.bafu", "ch.bafu.unit"),
        DatasetToUnit.Role.OWNER: ("ch.bafu", Unit.DEFAULT_UNIT_ID),
    }


@patch("organization.models.Client")
def test_command_uses_dataset_unit_mapping(client, dynamodb, db):
    org = Organization(
        sgid="org_bafu",
        organization_id="ch.bafu",
        name_de="Bundesamt für Umwelt",
        name_fr="Office fédéral de l'environnement",
        name_en="Federal Office for the Environment",
        name_it="Ufficio federale dell'ambiente",
        name_rm="Uffizi federal per l'ambient",
        abbreviation_de="BAFU",
        abbreviation_fr="OFEV",
        abbreviation_en="FOEN",
        abbreviation_it="UFAM",
        abbreviation_rm="UFAM",
    )
    org.save()

    unit = Unit(organization=org, unit_id="ch.bafu.unit", name_de="x", name_fr="x", name_en="x")
    unit.save()

    ds = Dataset(
        sgid="dat_moose",
        dataset_id="ch.bafu.moose",
        title_de="x",
        title_fr="x",
        title_en="x",
        title_it="x",
        title_rm="x",
        description_de="x",
        description_fr="x",
        description_en="x",
        description_it="x",
        description_rm="x",
        geocat_id="y",
        data_source=Dataset.DataSource.BOD_DATASET,
        external_ids=[{"source": Dataset.DataSource.BOD_DATASET, "id": "ch.bafu.moose"}],
    )
    ds.save()

    DatasetToUnitMapping(
        dataset_id_prefix="ch.bafu",
        organization_id="ch.bafu",
        unit_id="ch.bafu.unit",
        role=DatasetToUnit.Role.OWNER,
    ).save()

    ds_in = DatasetImport(
        dataset_id="ch.bafu.moose",
        title_de="Rote Liste Moose",
        title_fr="Liste rouge mousses",
        title_en="Red list bryophytes",
        title_it="Lista rossa delle biofite minacciate",
        title_rm="Glista cotschna dals mistgels",
        title_short_de=None,
        title_short_fr=None,
        title_short_en=None,
        title_short_it=None,
        title_short_rm=None,
        description_de="Description (DE)",
        description_fr="Description (FR)",
        description_en="Description (EN)",
        description_it="Description (IT)",
        description_rm="Description (RM)",
        attribution=["ch.bafu"],
        provider=["ch.bafu"],
        geocat_id="abcd",
    )

    dynamodb.get_paginator().paginate.return_value = [{"Items": [ds_in.as_dynamodb_item()]}]

    out = StringIO()
    call_command("import_harvest_tables", datasets=True, verbosity=2, stdout=out)
    out = out.getvalue()

    ds.refresh_from_db()
    assert ds.dataset_id == "ch.bafu.moose"
    assert ds.data_source == Dataset.DataSource.BOD_DATASET
    assert ds.external_ids == [{"source": Dataset.DataSource.BOD_DATASET, "id": "ch.bafu.moose"}]
    assert {
        ds_unit.role: (ds_unit.unit.organization.organization_id, ds_unit.unit.unit_id)
        for ds_unit in ds.dataset_units.all()
    } == {DatasetToUnit.Role.OWNER: ("ch.bafu", "ch.bafu.unit")}


# --------------------------------------------------------------------------------------------------
# Distributions
# --------------------------------------------------------------------------------------------------
def test_command_creates_and_updates_distributions(dynamodb, db):  # noqa:PLR0915

    out = StringIO()
    call_command("loaddata", "app/fixtures/dataservice.json", stdout=out)
    out = out.getvalue()
    assert "Installed" in out

    attributes = {
        "title_de": "T DE",
        "title_fr": "T FR",
        "title_en": "T EN",
        "title_it": "T IT",
        "title_rm": "T RM",
        "description_de": "D DE",
        "description_fr": "D FR",
        "description_en": "D EN",
        "description_it": "D IT",
        "description_rm": "D RM",
    }

    ds_wmts = Dataset(
        sgid="dat_moose",
        dataset_id="ch.bafu.moose",
        geocat_id="a",
        data_source=Dataset.DataSource.BOD_DATASET,
        external_ids=[{"source": Dataset.DataSource.BOD_DATASET, "id": "ch.bafu.moose"}],
        **attributes,
    )
    ds_wmts.save()

    ds_wms = Dataset(
        sgid="dat_luftfahrthindernis",
        dataset_id="ch.bazl.luftfahrthindernis",
        geocat_id="b",
        data_source=Dataset.DataSource.BOD_DATASET,
        external_ids=[
            {"source": Dataset.DataSource.BOD_DATASET, "id": "ch.bazl.luftfahrthindernis"}
        ],
        **attributes,
    )
    ds_wms.save()

    ds_geojson = Dataset(
        sgid="dat_shared-mobility",
        dataset_id="ch.bfe.shared-mobility",
        geocat_id="c",
        data_source=Dataset.DataSource.BOD_DATASET,
        external_ids=[{"source": Dataset.DataSource.BOD_DATASET, "id": "ch.bfe.shared-mobility"}],
        **attributes,
    )
    ds_geojson.save()

    layer_wmts = LayersJSImport(
        layer_id="ch.bafu.moose",
        layertype="wmts",
        opacity=Decimal("0.5"),
        tooltip=True,
        searchable=False,
    )
    layer_wms = LayersJSImport(
        layer_id="ch.bazl.luftfahrthindernis",
        layertype="wms",
        opacity=Decimal("0.6"),
        wms_gutter=1,
        tooltip=False,
        searchable=True,
    )
    layer_geojson = LayersJSImport(
        layer_id="ch.bfe.shared-mobility",
        layertype="geojson",
        geojson_url_de="https://data.geo.admin.ch/ch.bafu.moose/ch.bafu.moose_de.json",
        geojson_url_fr="https://data.geo.admin.ch/ch.bafu.moose/ch.bafu.moose_fr.json",
        geojson_url_it="https://data.geo.admin.ch/ch.bafu.moose/ch.bafu.moose_it.json",
        geojson_url_en="https://data.geo.admin.ch/ch.bafu.moose/ch.bafu.moose_en.json",
        geojson_url_rm="https://data.geo.admin.ch/ch.bafu.moose/ch.bafu.moose_rm.json",
    )

    dynamodb.get_paginator().paginate.return_value = [
        {
            "Items": [
                layer_wmts.as_dynamodb_item(),
                layer_wms.as_dynamodb_item(),
                layer_geojson.as_dynamodb_item(),
            ]
        }
    ]

    # =========================
    # Create
    # =========================
    out = StringIO()
    call_command("import_harvest_tables", distributions=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Importing WMTS Distribution for layer_id ch.bafu.moose" in out
    assert "Importing WMS Distribution for layer_id ch.bafu.moose" in out
    assert "Importing Geoadmin Features Distribution for layer_id ch.bafu.moose" in out
    assert "Importing WMS Distribution for layer_id ch.bazl.luftfahrthindernis" in out
    assert "Importing Geoadmin Features Distribution for layer_id ch.bazl.luftfahrthindernis" in out
    assert "Importing GeoJSON Distribution for layer_id ch.bfe.shared-mobility" in out

    assert Distribution.objects.count() == 6

    ds_wmts.refresh_from_db()
    assert ds_wmts.distribution_set.count() == 3
    assert ds_wmts.preferred_distribution_de.protocol == "ogc:wmts"
    assert ds_wmts.preferred_distribution_fr.protocol == "ogc:wmts"
    assert ds_wmts.preferred_distribution_en.protocol == "ogc:wmts"
    assert ds_wmts.preferred_distribution_it.protocol == "ogc:wmts"
    assert ds_wmts.preferred_distribution_rm.protocol == "ogc:wmts"

    dist_1 = ExternalWMTSDistribution.objects.filter(dataset=ds_wmts).get()
    assert dist_1.supported_languages == ["de", "fr", "en", "it", "rm"]
    assert dist_1.dataservice.service_type == "ogc:wmts"
    assert dist_1.data_source == Distribution.DataSource.BOD_LAYERS_JS
    assert dist_1.title_de == "T DE"
    assert dist_1.title_fr == "T FR"
    assert dist_1.title_en == "T EN"
    assert dist_1.title_it == "T IT"
    assert dist_1.title_rm == "T RM"
    assert dist_1.description_de == "D DE"
    assert dist_1.description_fr == "D FR"
    assert dist_1.description_en == "D EN"
    assert dist_1.description_it == "D IT"
    assert dist_1.description_rm == "D RM"
    assert dist_1.meta_information is False
    assert dist_1.opacity == Decimal("0.5")
    assert dist_1.sgid.startswith("dst_moose-")
    assert dist_1.external_ids == [
        {"source": Distribution.DataSource.BOD_LAYERS_JS, "id": "ch.bafu.moose"}
    ]
    assert dist_1.wmts_layer_name == "ch.bafu.moose"

    dist_2 = ExternalWMSDistribution.objects.filter(dataset=ds_wmts).get()
    assert dist_2.supported_languages == ["de", "fr", "en", "it", "rm"]
    assert dist_2.dataservice.service_type == "ogc:wms"
    assert dist_2.data_source == Distribution.DataSource.BOD_LAYERS_JS
    assert dist_2.title_de == "T DE"
    assert dist_2.title_fr == "T FR"
    assert dist_2.title_en == "T EN"
    assert dist_2.title_it == "T IT"
    assert dist_2.title_rm == "T RM"
    assert dist_2.description_de == "D DE"
    assert dist_2.description_fr == "D FR"
    assert dist_2.description_en == "D EN"
    assert dist_2.description_it == "D IT"
    assert dist_2.description_rm == "D RM"
    assert dist_2.meta_information is False
    assert dist_2.opacity == Decimal("0.5")
    assert dist_2.gutter == 0
    assert dist_2.sgid.startswith("dst_moose-")
    assert dist_2.external_ids == [
        {"source": Distribution.DataSource.BOD_LAYERS_JS, "id": "ch.bafu.moose"}
    ]
    assert dist_2.wms_layer_name == "ch.bafu.moose"

    dist_3 = ExternalGeoadminFeaturesDistribution.objects.filter(dataset=ds_wmts).get()
    assert dist_3.supported_languages == ["de", "fr", "en", "it", "rm"]
    assert dist_3.dataservice.service_type == "geoadmin:features"
    assert dist_3.data_source == Distribution.DataSource.BOD_LAYERS_JS
    assert dist_3.title_de == "Geoadmin Features"
    assert dist_3.title_fr == "Geoadmin Features"
    assert dist_3.title_en == "Geoadmin Features"
    assert dist_3.title_it == "Geoadmin Features"
    assert dist_3.title_rm == "Geoadmin Features"
    assert dist_3.meta_information is True
    assert dist_3.renderable is True
    assert dist_3.queryable is False
    assert dist_3.sgid.startswith("dst_moose-")
    assert dist_3.external_ids == [
        {"source": Distribution.DataSource.BOD_LAYERS_JS, "id": "ch.bafu.moose"}
    ]
    assert dist_3.layer_id == "ch.bafu.moose"

    ds_wms.refresh_from_db()
    assert ds_wms.distribution_set.count() == 2
    assert ds_wms.preferred_distribution_de.protocol == "ogc:wms"
    assert ds_wms.preferred_distribution_fr.protocol == "ogc:wms"
    assert ds_wms.preferred_distribution_en.protocol == "ogc:wms"
    assert ds_wms.preferred_distribution_it.protocol == "ogc:wms"
    assert ds_wms.preferred_distribution_rm.protocol == "ogc:wms"

    dist_4 = ExternalWMSDistribution.objects.filter(dataset=ds_wms).get()
    assert dist_4.supported_languages == ["de", "fr", "en", "it", "rm"]
    assert dist_4.dataservice.service_type == "ogc:wms"
    assert dist_4.data_source == Distribution.DataSource.BOD_LAYERS_JS
    assert dist_4.title_de == "T DE"
    assert dist_4.title_fr == "T FR"
    assert dist_4.title_en == "T EN"
    assert dist_4.title_it == "T IT"
    assert dist_4.title_rm == "T RM"
    assert dist_4.description_de == "D DE"
    assert dist_4.description_fr == "D FR"
    assert dist_4.description_en == "D EN"
    assert dist_4.description_it == "D IT"
    assert dist_4.description_rm == "D RM"
    assert dist_4.meta_information is False
    assert dist_4.opacity == Decimal("0.6")
    assert dist_4.gutter == 1
    assert dist_4.sgid.startswith("dst_luftfahrthindernis-")
    assert dist_4.external_ids == [
        {"source": Distribution.DataSource.BOD_LAYERS_JS, "id": "ch.bazl.luftfahrthindernis"}
    ]
    assert dist_4.wms_layer_name == "ch.bazl.luftfahrthindernis"

    dist_5 = ExternalGeoadminFeaturesDistribution.objects.filter(dataset=ds_wms).get()
    assert dist_5.supported_languages == ["de", "fr", "en", "it", "rm"]
    assert dist_5.dataservice.service_type == "geoadmin:features"
    assert dist_5.data_source == Distribution.DataSource.BOD_LAYERS_JS
    assert dist_5.title_de == "Geoadmin Features"
    assert dist_5.title_fr == "Geoadmin Features"
    assert dist_5.title_en == "Geoadmin Features"
    assert dist_5.title_it == "Geoadmin Features"
    assert dist_5.title_rm == "Geoadmin Features"
    assert dist_5.meta_information is True
    assert dist_5.renderable is False
    assert dist_5.queryable is True
    assert dist_5.sgid.startswith("dst_luftfahrthindernis-")
    assert dist_5.external_ids == [
        {"source": Distribution.DataSource.BOD_LAYERS_JS, "id": "ch.bazl.luftfahrthindernis"}
    ]
    assert dist_5.layer_id == "ch.bazl.luftfahrthindernis"

    ds_geojson.refresh_from_db()
    assert ds_geojson.distribution_set.count() == 1
    assert ds_geojson.preferred_distribution_de.protocol == "geojson"
    assert ds_geojson.preferred_distribution_fr.protocol == "geojson"
    assert ds_geojson.preferred_distribution_en.protocol == "geojson"
    assert ds_geojson.preferred_distribution_it.protocol == "geojson"
    assert ds_geojson.preferred_distribution_rm.protocol == "geojson"

    dist_6 = ExternalGeoJSONDistribution.objects.filter(dataset=ds_geojson).get()
    assert dist_6.supported_languages == ["de", "fr", "en", "it", "rm"]
    assert dist_6.data_source == Distribution.DataSource.BOD_LAYERS_JS
    assert dist_6.title_de == "T DE"
    assert dist_6.title_fr == "T FR"
    assert dist_6.title_en == "T EN"
    assert dist_6.title_it == "T IT"
    assert dist_6.title_rm == "T RM"
    assert dist_6.description_de == "D DE"
    assert dist_6.description_fr == "D FR"
    assert dist_6.description_en == "D EN"
    assert dist_6.description_it == "D IT"
    assert dist_6.description_rm == "D RM"
    assert dist_6.meta_information is False
    assert dist_6.geojson_url_de == "https://data.geo.admin.ch/ch.bafu.moose/ch.bafu.moose_de.json"
    assert dist_6.geojson_url_fr == "https://data.geo.admin.ch/ch.bafu.moose/ch.bafu.moose_fr.json"
    assert dist_6.geojson_url_it == "https://data.geo.admin.ch/ch.bafu.moose/ch.bafu.moose_it.json"
    assert dist_6.geojson_url_en == "https://data.geo.admin.ch/ch.bafu.moose/ch.bafu.moose_en.json"
    assert dist_6.geojson_url_rm == "https://data.geo.admin.ch/ch.bafu.moose/ch.bafu.moose_rm.json"
    assert dist_6.style_url == "/api/oas/v0/styles/ch.bfe.shared-mobility.maplibre.json"
    assert dist_6.sgid.startswith("dst_shared-mobility-")
    assert dist_6.external_ids == [
        {"source": Distribution.DataSource.BOD_LAYERS_JS, "id": "ch.bfe.shared-mobility"}
    ]
    assert dist_6.layer_id == "ch.bfe.shared-mobility"

    # =========================
    # Update
    # =========================
    layer_wmts.opacity = Decimal("0.7")
    layer_wmts.searchable = True
    layer_wms.wms_gutter = 2
    layer_wms.searchable = False
    layer_geojson.geojson_url_rm = None

    dynamodb.get_paginator().paginate.return_value = [
        {
            "Items": [
                layer_wmts.as_dynamodb_item(),
                layer_wms.as_dynamodb_item(),
                layer_geojson.as_dynamodb_item(),
            ]
        }
    ]

    out = StringIO()
    call_command("import_harvest_tables", distributions=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert f"Obsolete distribution found: {dist_5}" in out

    assert Distribution.objects.count() == 6

    dist_1.refresh_from_db()
    assert dist_1.opacity == Decimal("0.7")

    dist_2.refresh_from_db()
    assert dist_2.gutter == 0

    dist_3.refresh_from_db()
    assert dist_3.queryable is True

    dist_4.refresh_from_db()
    assert dist_4.gutter == 2

    # Note: dist_5 was not updated but became obsolete

    dist_6.refresh_from_db()
    assert dist_6.geojson_url_rm is None


def test_command_imports_geojson_legends(dynamodb, db):
    legend_url = "https://api3.geo.admin.ch/static/images/legends/ch.bfe.shared-mobility_{}.png"

    call_command("loaddata", "app/fixtures/dataservice.json", stdout=StringIO())

    dataset = Dataset(
        sgid="dat_shared-mobility",
        dataset_id="ch.bfe.shared-mobility",
        title_de="T DE",
        geocat_id="c",
        data_source=Dataset.DataSource.BOD_DATASET,
        external_ids=[{"source": Dataset.DataSource.BOD_DATASET, "id": "ch.bfe.shared-mobility"}],
    )
    dataset.save()

    layer = LayersJSImport(
        layer_id="ch.bfe.shared-mobility",
        layertype="geojson",
        geojson_url_de="https://data.geo.admin.ch/ch.bfe.shared-mobility/shared-mobility_de.json",
    )
    dynamodb.get_paginator().paginate.return_value = [{"Items": [layer.as_dynamodb_item()]}]

    # =========================
    # Create: only DE and FR legends exist
    # =========================
    out = StringIO()
    call_command("import_harvest_tables", distributions=True, verbosity=2, stdout=out)
    out = out.getvalue()

    dist = ExternalGeoJSONDistribution.objects.get()
    assert dist.geojson_legend_de == legend_url.format("de")
    assert dist.geojson_legend_fr == legend_url.format("fr")
    assert dist.geojson_legend_it == legend_url.format("it")
    assert dist.geojson_legend_en == legend_url.format("en")
    assert dist.geojson_legend_rm == legend_url.format("rm")


def test_command_cleans_distributions(dynamodb, db):
    out = StringIO()
    call_command("loaddata", "app/fixtures/dataservice.json", stdout=out)
    out = out.getvalue()
    assert "Installed" in out

    dataset = Dataset(
        sgid="dat_luftfahrthindernis",
        dataset_id="ch.bazl.luftfahrthindernis",
        geocat_id="c",
        data_source=Dataset.DataSource.BOD_DATASET,
        external_ids=[
            {"source": Dataset.DataSource.BOD_DATASET, "id": "ch.bazl.luftfahrthindernis"}
        ],
        title_de="x",
        title_fr="x",
        title_en="x",
        title_it="x",
        title_rm="x",
        description_de="x",
        description_fr="x",
        description_en="x",
        description_it="x",
        description_rm="x",
    )
    dataset.save()

    ExternalGeoJSONDistribution(
        sgid="dst_luftfahrthindernis-123",
        dataset=dataset,
        data_source=Distribution.DataSource.BOD_LAYERS_JS,
    ).save()

    ExternalStacDistribution(
        sgid="dst_luftfahrthindernis-234",
        dataset=dataset,
        data_source=Distribution.DataSource.USER_INPUT,
    ).save()

    layer = LayersJSImport(
        layer_id="ch.bazl.luftfahrthindernis",
        layertype="wmts",
    )

    dynamodb.get_paginator().paginate.return_value = [{"Items": [layer.as_dynamodb_item()]}]

    out = StringIO()
    call_command("import_harvest_tables", distributions=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Importing WMTS Distribution for layer_id ch.bazl.luftfahrthindernis" in out
    assert "Importing WMS Distribution for layer_id ch.bazl.luftfahrthindernis" in out
    assert "Obsolete distribution found: dst_luftfahrthindernis-123" in out
    assert Distribution.objects.count() == 4

    out = StringIO()
    call_command("import_harvest_tables", distributions=True, clean=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Removing obsolete distribution dst_luftfahrthindernis-123" in out
    assert Distribution.objects.count() == 3


def test_command_cleans_obsolete_distributions_of_same_type(dynamodb, db):
    """A removed WMS layer must be cleaned up even if another WMS layer of the same dataset
    is still present (cleanup must not match by distribution type)."""
    out = StringIO()
    call_command("loaddata", "app/fixtures/dataservice.json", stdout=out)
    assert "Installed" in out.getvalue()

    dataset = Dataset(
        sgid="dat_luftfahrthindernis",
        dataset_id="ch.bazl.luftfahrthindernis",
        geocat_id="c",
        data_source=Dataset.DataSource.BOD_DATASET,
        external_ids=[
            {"source": Dataset.DataSource.BOD_DATASET, "id": "ch.bazl.luftfahrthindernis"}
        ],
        title_de="x",
        title_fr="x",
        title_en="x",
        title_it="x",
        title_rm="x",
        description_de="x",
        description_fr="x",
        description_en="x",
        description_it="x",
        description_rm="x",
    )
    dataset.save()

    for prefix in ("ch.bazl.luftfahrthindernis-a", "ch.bazl.luftfahrthindernis-b"):
        DatasetMapping(
            dataset_id_prefix=prefix,
            dataset_id="ch.bazl.luftfahrthindernis",
            enabled_for_bod_distribution=True,
            update=True,
        ).save()

    layer_a = LayersJSImport(layer_id="ch.bazl.luftfahrthindernis-a", layertype="wms")
    layer_b = LayersJSImport(layer_id="ch.bazl.luftfahrthindernis-b", layertype="wms")

    # First run: both WMS layers are present
    dynamodb.get_paginator().paginate.return_value = [
        {"Items": [layer_a.as_dynamodb_item(), layer_b.as_dynamodb_item()]}
    ]
    call_command("import_harvest_tables", distributions=True, stdout=StringIO())
    assert ExternalWMSDistribution.objects.filter(dataset=dataset).count() == 2

    # Second run: layer b was removed upstream, layer a is still present
    dynamodb.get_paginator().paginate.return_value = [{"Items": [layer_a.as_dynamodb_item()]}]
    out = StringIO()
    call_command("import_harvest_tables", distributions=True, clean=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Removing obsolete distribution" in out
    assert ExternalWMSDistribution.objects.filter(dataset=dataset).count() == 1
    assert ExternalWMSDistribution.objects.filter(
        dataset=dataset, wms_layer_name="ch.bazl.luftfahrthindernis-a"
    ).exists()


def test_command_uses_distribution_mapping(dynamodb, db):

    out = StringIO()
    call_command("loaddata", "app/fixtures/dataservice.json", stdout=out)
    out = out.getvalue()
    assert "Installed" in out

    dataset = Dataset(
        sgid="dat_luftfahrthindernis",
        dataset_id="ch.bazl.luftfahrthindernis",
        geocat_id="c",
        data_source=Dataset.DataSource.BOD_DATASET,
        external_ids=[
            {"source": Dataset.DataSource.BOD_DATASET, "id": "ch.bazl.luftfahrthindernis"}
        ],
        title_de="x",
        title_fr="x",
        title_en="x",
        title_it="x",
        title_rm="x",
        description_de="x",
        description_fr="x",
        description_en="x",
        description_it="x",
        description_rm="x",
    )
    dataset.save()

    mapping = DatasetMapping(
        dataset_id_prefix="ch.bazl.luftfahrthindernis-1",
        dataset_id="ch.bazl.luftfahrthindernis",
        enabled_for_bod_distribution=False,
        update=True,
    )
    mapping.save()
    DatasetMapping(
        dataset_id_prefix="ch.bazl.luftfahrthindernis-2",
        dataset_id="ch.bazl.luftfahrthindernis",
        enabled_for_bod_distribution=True,
        update=False,
    ).save()

    layer_1 = LayersJSImport(
        layer_id="ch.bazl.luftfahrthindernis-1",
        layertype="wms",
    )
    layer_2 = LayersJSImport(
        layer_id="ch.bazl.luftfahrthindernis-2", layertype="wms", searchable=True
    )

    dynamodb.get_paginator().paginate.return_value = [
        {"Items": [layer_1.as_dynamodb_item(), layer_2.as_dynamodb_item()]}
    ]

    # -------------------------------
    # Mapping not used if not enabled
    # -------------------------------
    out = StringIO()
    call_command("import_harvest_tables", distributions=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert (
        "Mapping found for layer_id ch.bazl.luftfahrthindernis-2 : ch.bazl.luftfahrthindernis"
        in out
    )
    # assert "Importing WMS Distribution ch.bazl.luftfahrthindernis-1:wms" in out
    assert "Importing WMS Distribution ch.bazl.luftfahrthindernis-2:wms" not in out

    assert Distribution.objects.count() == 0

    # -------------------------------
    # Mapping used if enabled
    # -------------------------------
    mapping.enabled_for_bod_distribution = True
    mapping.save()

    out = StringIO()
    call_command("import_harvest_tables", distributions=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert (
        "Mapping found for layer_id ch.bazl.luftfahrthindernis-1 : ch.bazl.luftfahrthindernis"
        in out
    )
    assert (
        "Mapping found for layer_id ch.bazl.luftfahrthindernis-2 : ch.bazl.luftfahrthindernis"
        in out
    )
    assert "Importing WMS Distribution for layer_id ch.bazl.luftfahrthindernis-1" in out
    assert "Importing WMS Distribution for layer_id ch.bazl.luftfahrthindernis-2" not in out

    assert Distribution.objects.count() == 1

    dataset.refresh_from_db()
    assert dataset.distribution_set.count() == 1
    assert dataset.preferred_distribution_de.protocol == "ogc:wms"
    assert dataset.preferred_distribution_fr.protocol == "ogc:wms"
    assert dataset.preferred_distribution_en.protocol == "ogc:wms"
    assert dataset.preferred_distribution_it.protocol == "ogc:wms"
    assert dataset.preferred_distribution_rm.protocol == "ogc:wms"


# --------------------------------------------------------------------------------------------------
# Concepts
# --------------------------------------------------------------------------------------------------
def test_command_creates_and_updates_concepts(dynamodb, db):
    out = StringIO()
    call_command("loaddata", "app/fixtures/ech0166.json", stdout=out)
    out = out.getvalue()
    assert "Installed" in out

    concept = Concept.objects.filter(
        thesaurus__thesaurus_id=ECH0166_THESAURUS_ID, concept_id="imageryBaseMapsEarthCover_Imagery"
    ).first()

    ds = Dataset(
        sgid="dat_moose",
        dataset_id="ch.bafu.moose",
        title_de="x",
        title_fr="x",
        title_en="x",
        title_it="x",
        title_rm="x",
        description_de="x",
        description_fr="x",
        description_en="x",
        description_it="x",
        description_rm="x",
        geocat_id="abcd",
        data_source=Dataset.DataSource.BOD_DATASET,
    )
    ds.save()
    ds.concepts.add(concept)

    kw_1 = Keyword(
        type="theme",
        thesaurus_id="geonetwork.thesaurus.external.theme.gemet",
        thesaurus_url="https://example.com/theme.gemet",
        thesaurus_date=None,
        concept="http://www.eionet.europa.eu/gemet/concept/25",
        translation_de="Unfall",
        translation_fr="accident",
        translation_en="accident",
        translation_it="incidente",
        translation_rm=None,
    )
    kw_2 = Keyword(
        type="theme",
        thesaurus_id="geonetwork.thesaurus.external.theme.gemet",
        thesaurus_url="https://example.com/theme.gemet",
        thesaurus_date=None,
        concept="http://www.eionet.europa.eu/gemet/concept/245",
        translation_de="Luft",
        translation_fr="air",
        translation_en="air",
        translation_it="aria",
        translation_rm=None,
    )
    kw_3 = Keyword(
        type="theme",
        thesaurus_id="geonetwork.thesaurus.external.theme.gemet",
        thesaurus_url="https://example.com/theme.gemet",
        thesaurus_date=None,
        concept="http://www.eionet.europa.eu/gemet/concept/253",
        translation_de="Luftfahrzeug",
        translation_fr="appareil volant",
        translation_en="aircraft",
        translation_it="velivolo",
        translation_rm=None,
    )

    # Create
    keywords = KeywordList(dataset_id="ch.bafu.moose", geocat_id="abcd", keywords=[kw_1, kw_2])
    dynamodb.get_item.return_value = {"Item": keywords.as_dynamodb_item()}

    out = StringIO()
    call_command("import_harvest_tables", concepts=True, verbosity=2, stdout=out)
    out = out.getvalue()

    thesaurus = Thesaurus.objects.exclude(thesaurus_id=ECH0166_THESAURUS_ID).first()
    assert thesaurus
    assert thesaurus.thesaurus_id == "geonetwork.thesaurus.external.theme.gemet"
    assert {concept.concept_id for concept in thesaurus.concept_set.all()} == {
        "http://www.eionet.europa.eu/gemet/concept/25",
        "http://www.eionet.europa.eu/gemet/concept/245",
    }

    concept = Concept.objects.filter(
        concept_id="http://www.eionet.europa.eu/gemet/concept/25"
    ).first()
    assert concept
    assert concept.label_de == "Unfall"
    assert concept.label_fr == "accident"
    assert concept.label_en == "accident"
    assert concept.label_it == "incidente"
    assert concept.label_rm is None

    ds.refresh_from_db()
    assert {concept.concept_id for concept in ds.concepts.all()} == {
        "imageryBaseMapsEarthCover_Imagery",
        "http://www.eionet.europa.eu/gemet/concept/25",
        "http://www.eionet.europa.eu/gemet/concept/245",
    }

    # Update
    keywords = KeywordList(dataset_id="ch.bafu.moose", geocat_id="abcd", keywords=[kw_3, kw_2])
    dynamodb.get_item.return_value = {"Item": keywords.as_dynamodb_item()}

    out = StringIO()
    call_command("import_harvest_tables", concepts=True, verbosity=2, stdout=out)
    out = out.getvalue()

    thesaurus.refresh_from_db()
    assert thesaurus.concept_set.count() == 3

    ds.refresh_from_db()
    assert {concept.concept_id for concept in ds.concepts.all()} == {
        "imageryBaseMapsEarthCover_Imagery",
        "http://www.eionet.europa.eu/gemet/concept/245",
        "http://www.eionet.europa.eu/gemet/concept/253",
    }


# --------------------------------------------------------------------------------------------------
# Contacts
# --------------------------------------------------------------------------------------------------
@patch("organization.models.Client")
def test_command_creates_and_updates_contact(client, dynamodb, db):
    ds = Dataset(
        sgid="dat_moose",
        dataset_id="ch.bafu.moose",
        title_de="x",
        title_fr="x",
        title_en="x",
        title_it="x",
        title_rm="x",
        description_de="x",
        description_fr="x",
        description_en="x",
        description_it="x",
        description_rm="x",
        geocat_id="abcd",
        data_source=Dataset.DataSource.BOD_DATASET,
    )
    ds.save()

    org = Organization(
        sgid="org_bafu",
        organization_id="ch.bafu",
        name_de="Bundesamt für Umwelt",
        name_fr="Office fédéral de l'environnement",
        name_en="Federal Office for the Environment",
        name_it="Ufficio federale dell'ambiente",
        name_rm="Uffizi federal per l'ambient",
        abbreviation_de="BAFU",
        abbreviation_fr="OFEV",
        abbreviation_en="FOEN",
        abbreviation_it="UFAM",
        abbreviation_rm="UFAM",
    )
    org.save()

    contact = Contact(
        role=DatasetToContact.Role.POINT_OF_CONTACT,
        org_name="Bundesamt für Umwelt",
        org_name_de="Bundesamt für Umwelt",
        org_name_fr="Office fédéral de l'environnement",
        org_name_en="Federal Office for the Environment",
        org_name_it="Ufficio federale dell'ambiente",
        org_name_rm="Uffizi federal per l'ambient",
        org_acronym="BAFU",
        org_acronym_de="BAFU",
        org_acronym_fr="OFEV",
        org_acronym_en="FOEN",
        org_acronym_it="UFAM",
        org_acronym_rm="UFAM",
        position_name="Abteilung Luftreinhaltung und Chemikalien",
        position_name_de="Abteilung Luftreinhaltung und Chemikalien",
        position_name_fr="Division Protection de l'air et produits chimiques",
        position_name_en="Air Pollution Control and Chemicals Division",
        position_name_it="Divisione Protezione dell'aria e prodotti chimici",
        position_name_rm="-Missing-",
        contact_voice="123",
        contact_facsimile="456",
        contact_sms="789",
        contact_city="Bern",
        contact_administrative_area="",
        contact_postal_code="3003",
        contact_country="CH",
        contact_electronic_mail_addresses=["chemicals@bafu.admin.ch", "another@test.ch"],
        contact_delivery_point="",
        online_resources=[
            OnlineResource(
                url="https://www.bafu.admin.ch/",
                url_de="https://www.bafu.admin.ch/de/",
                url_fr="https://www.bafu.admin.ch/fr/",
                url_en="https://www.bafu.admin.ch/en/",
                url_it="https://www.bafu.admin.ch/i/",
                url_rm="https://www.bafu.admin.ch/rm/",
                protocol="WWW:LINK",
                name_de=None,
                name_fr=None,
                name_en=None,
                name_it=None,
                name_rm=None,
                description_de=None,
                description_fr=None,
                description_en=None,
                description_it=None,
                description_rm=None,
                function=None,
            )
        ],
    )

    # Create
    contacts = ContactList(dataset_id="ch.bafu.moose", geocat_id="abcd", contacts=[contact])
    dynamodb.get_item.return_value = {"Item": contacts.as_dynamodb_item()}

    out = StringIO()
    call_command("import_harvest_tables", contacts=True, verbosity=2, stdout=out)
    out = out.getvalue()

    ds.refresh_from_db()
    assert ds.legacy_contacts == [
        {
            "role": DatasetToContact.Role.POINT_OF_CONTACT,
            "org_name": "Bundesamt für Umwelt",
            "contact_sms": "789",
            "org_acronym": "BAFU",
            "org_name_de": "Bundesamt für Umwelt",
            "org_name_en": "Federal Office for the Environment",
            "org_name_fr": "Office fédéral de l'environnement",
            "org_name_it": "Ufficio federale dell'ambiente",
            "org_name_rm": "Uffizi federal per l'ambient",
            "contact_city": "Bern",
            "contact_voice": "123",
            "org_acronym_de": "BAFU",
            "org_acronym_en": "FOEN",
            "org_acronym_fr": "OFEV",
            "org_acronym_it": "UFAM",
            "org_acronym_rm": "UFAM",
            "contact_country": "CH",
            "online_resources": [
                {
                    "url": "https://www.bafu.admin.ch/",
                    "url_de": "https://www.bafu.admin.ch/de/",
                    "url_en": "https://www.bafu.admin.ch/en/",
                    "url_fr": "https://www.bafu.admin.ch/fr/",
                    "url_it": "https://www.bafu.admin.ch/i/",
                    "url_rm": "https://www.bafu.admin.ch/rm/",
                    "name_de": None,
                    "name_en": None,
                    "name_fr": None,
                    "name_it": None,
                    "name_rm": None,
                    "function": None,
                    "protocol": "WWW:LINK",
                    "description_de": None,
                    "description_en": None,
                    "description_fr": None,
                    "description_it": None,
                    "description_rm": None,
                }
            ],
            "position_name_de": "Abteilung Luftreinhaltung und Chemikalien",
            "position_name_en": "Air Pollution Control and Chemicals Division",
            "position_name_fr": "Division Protection de l'air et produits chimiques",
            "position_name_it": "Divisione Protezione dell'aria e prodotti chimici",
            "position_name_rm": "-Missing-",
            "contact_facsimile": "456",
            "contact_postal_code": "3003",
            "contact_delivery_point": "",
            "contact_administrative_area": "",
            "contact_electronic_mail_addresses": ["chemicals@bafu.admin.ch", "another@test.ch"],
        }
    ]

    ds_contact = ds.dataset_contacts.first()
    assert ds_contact
    assert ds_contact.role == DatasetToContact.Role.POINT_OF_CONTACT
    assert ds_contact.contact.data_source == ContactModel.DataSource.GEOCAT
    assert ds_contact.contact.organization == org
    assert ds_contact.contact.name_de == "Abteilung Luftreinhaltung und Chemikalien"
    assert ds_contact.contact.name_fr == "Division Protection de l'air et produits chimiques"
    assert ds_contact.contact.name_en == "Air Pollution Control and Chemicals Division"
    assert ds_contact.contact.name_it == "Divisione Protezione dell'aria e prodotti chimici"
    assert ds_contact.contact.name_rm == "-Missing-"
    assert ds_contact.contact.emails == ["chemicals@bafu.admin.ch", "another@test.ch"]
    assert ds_contact.contact.phone == "123"
    assert ds_contact.contact.address_administrative_area == ""
    assert ds_contact.contact.address_delivery_point == ""
    assert ds_contact.contact.address_postal_code == "3003"
    assert ds_contact.contact.address_city == "Bern"
    assert ds_contact.contact.address_country == "CH"
    assert ds_contact.contact.url_de == "https://www.bafu.admin.ch/de/"
    assert ds_contact.contact.url_fr == "https://www.bafu.admin.ch/fr/"
    assert ds_contact.contact.url_en == "https://www.bafu.admin.ch/en/"
    assert ds_contact.contact.url_it == "https://www.bafu.admin.ch/i/"
    assert ds_contact.contact.url_rm == "https://www.bafu.admin.ch/rm/"

    # Update
    contact.role = DatasetToContact.Role.OWNER
    contact.position_name_rm = None
    contacts = ContactList(dataset_id="ch.bafu.moose", geocat_id="abcd", contacts=[contact])
    dynamodb.get_item.return_value = {"Item": contacts.as_dynamodb_item()}

    out = StringIO()
    call_command("import_harvest_tables", contacts=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert (
        "Existing contact ch.bafu (Air Pollution Control and Chemicals Division) for owner differs"
        in out
    )

    ds.refresh_from_db()
    assert ds.legacy_contacts[0]["role"] == DatasetToContact.Role.OWNER
    assert ds.legacy_contacts[0]["position_name_rm"] is None

    assert DatasetToContact.objects.count() == 1

    ds_contact = ds.dataset_contacts.first()
    assert ds_contact
    assert ds_contact.role == DatasetToContact.Role.OWNER
    assert ds_contact.contact.name_rm == "-Missing-"


@patch("organization.models.Client")
def test_command_uses_contact_mapping(client, dynamodb, db):
    ds = Dataset(
        sgid="dat_moose",
        dataset_id="ch.bafu.moose",
        title_de="x",
        title_fr="x",
        title_en="x",
        title_it="x",
        title_rm="x",
        description_de="x",
        description_fr="x",
        description_en="x",
        description_it="x",
        description_rm="x",
        geocat_id="abcd",
        data_source=Dataset.DataSource.BOD_DATASET,
    )
    ds.save()

    org = Organization(
        sgid="org_bafu",
        organization_id="ch.bafu",
        name_de="Bundesamt für Umwelt",
        name_fr="Office fédéral de l'environnement",
        name_en="Federal Office for the Environment",
        name_it="Ufficio federale dell'ambiente",
        name_rm="Uffizi federal per l'ambient",
        abbreviation_de="BAFU",
        abbreviation_fr="OFEV",
        abbreviation_en="FOEN",
        abbreviation_it="UFAM",
        abbreviation_rm="UFAM",
    )
    org.save()

    ContactModel(organization=org, name_en="contact").save()

    DatasetToContactMapping(
        dataset_id_prefix="ch.bafu.moo",
        role=DatasetToContact.Role.POINT_OF_CONTACT,
        organization_id="ch.bafu",
        contact_name_en="contact",
    ).save()

    contact = Contact(
        role=DatasetToContact.Role.POINT_OF_CONTACT,
        org_name="Bundesamt für Umwelt",
        org_name_de="Bundesamt für Umwelt",
        org_name_fr="Office fédéral de l'environnement",
        org_name_en="Federal Office for the Environment",
        org_name_it="Ufficio federale dell'ambiente",
        org_name_rm="Uffizi federal per l'ambient",
        org_acronym="BAFU",
        org_acronym_de="BAFU",
        org_acronym_fr="OFEV",
        org_acronym_en="FOEN",
        org_acronym_it="UFAM",
        org_acronym_rm="UFAM",
        position_name="Abteilung Luftreinhaltung und Chemikalien",
        position_name_de="Abteilung Luftreinhaltung und Chemikalien",
        position_name_fr="Division Protection de l'air et produits chimiques",
        position_name_en="Air Pollution Control and Chemicals Division",
        position_name_it="Divisione Protezione dell'aria e prodotti chimici",
        position_name_rm="-Missing-",
        contact_voice="123",
        contact_facsimile="456",
        contact_sms="789",
        contact_city="Bern",
        contact_administrative_area="",
        contact_postal_code="3003",
        contact_country="CH",
        contact_electronic_mail_addresses=["chemicals@bafu.admin.ch"],
        contact_delivery_point="",
        online_resources=[
            OnlineResource(
                url="https://www.bafu.admin.ch/",
                url_de="https://www.bafu.admin.ch/de/",
                url_fr="https://www.bafu.admin.ch/fr/",
                url_en="https://www.bafu.admin.ch/en/",
                url_it="https://www.bafu.admin.ch/i/",
                url_rm="https://www.bafu.admin.ch/rm/",
                protocol="WWW:LINK",
                name_de=None,
                name_fr=None,
                name_en=None,
                name_it=None,
                name_rm=None,
                description_de=None,
                description_fr=None,
                description_en=None,
                description_it=None,
                description_rm=None,
                function=None,
            )
        ],
    )

    contacts = ContactList(dataset_id="ch.bafu.moose", geocat_id="abcd", contacts=[contact])
    dynamodb.get_item.return_value = {"Item": contacts.as_dynamodb_item()}

    out = StringIO()
    call_command("import_harvest_tables", contacts=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Existing contact ch.bafu (contact) for pointOfContact differs" in out

    ds.refresh_from_db()
    assert ds.legacy_contacts == [
        {
            "role": DatasetToContact.Role.POINT_OF_CONTACT,
            "org_name": "Bundesamt für Umwelt",
            "contact_sms": "789",
            "org_acronym": "BAFU",
            "org_name_de": "Bundesamt für Umwelt",
            "org_name_en": "Federal Office for the Environment",
            "org_name_fr": "Office fédéral de l'environnement",
            "org_name_it": "Ufficio federale dell'ambiente",
            "org_name_rm": "Uffizi federal per l'ambient",
            "contact_city": "Bern",
            "contact_voice": "123",
            "org_acronym_de": "BAFU",
            "org_acronym_en": "FOEN",
            "org_acronym_fr": "OFEV",
            "org_acronym_it": "UFAM",
            "org_acronym_rm": "UFAM",
            "contact_country": "CH",
            "online_resources": [
                {
                    "url": "https://www.bafu.admin.ch/",
                    "url_de": "https://www.bafu.admin.ch/de/",
                    "url_en": "https://www.bafu.admin.ch/en/",
                    "url_fr": "https://www.bafu.admin.ch/fr/",
                    "url_it": "https://www.bafu.admin.ch/i/",
                    "url_rm": "https://www.bafu.admin.ch/rm/",
                    "name_de": None,
                    "name_en": None,
                    "name_fr": None,
                    "name_it": None,
                    "name_rm": None,
                    "function": None,
                    "protocol": "WWW:LINK",
                    "description_de": None,
                    "description_en": None,
                    "description_fr": None,
                    "description_it": None,
                    "description_rm": None,
                }
            ],
            "position_name_de": "Abteilung Luftreinhaltung und Chemikalien",
            "position_name_en": "Air Pollution Control and Chemicals Division",
            "position_name_fr": "Division Protection de l'air et produits chimiques",
            "position_name_it": "Divisione Protezione dell'aria e prodotti chimici",
            "position_name_rm": "-Missing-",
            "contact_facsimile": "456",
            "contact_postal_code": "3003",
            "contact_delivery_point": "",
            "contact_administrative_area": "",
            "contact_electronic_mail_addresses": ["chemicals@bafu.admin.ch"],
        }
    ]

    ds_contact = ds.dataset_contacts.first()
    assert ds_contact
    assert ds_contact.role == DatasetToContact.Role.POINT_OF_CONTACT
    assert ds_contact.contact.data_source == ContactModel.DataSource.USER_INPUT
    assert ds_contact.contact.organization == org
    assert ds_contact.contact.name_de is None
    assert ds_contact.contact.name_fr is None
    assert ds_contact.contact.name_en == "contact"
    assert ds_contact.contact.name_it is None
    assert ds_contact.contact.name_rm is None
    assert ds_contact.contact.emails == []
    assert ds_contact.contact.phone is None
    assert ds_contact.contact.address_administrative_area is None
    assert ds_contact.contact.address_delivery_point is None
    assert ds_contact.contact.address_postal_code is None
    assert ds_contact.contact.address_city is None
    assert ds_contact.contact.address_country is None
    assert ds_contact.contact.url_de is None
    assert ds_contact.contact.url_fr is None
    assert ds_contact.contact.url_en is None
    assert ds_contact.contact.url_it is None
    assert ds_contact.contact.url_rm is None
