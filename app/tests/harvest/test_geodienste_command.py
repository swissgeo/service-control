import re
from decimal import Decimal
from io import StringIO
from json import dumps
from unittest.mock import Mock, patch

from iso639 import Lang

from django.conf import settings
from django.core.management import call_command

from dataservice.models import Dataservice, WMSDataservice
from dataset.models import Dataset, DatasetToContact, DatasetToDataset, DatasetToUnit
from distribution.models import Distribution, ExternalStacDistribution, ExternalWMSDistribution
from harvest.models import (
    DatasetMapping,
    DatasetToContactMapping,
    DatasetToUnitMapping,
    OrganizationMapping,
)
from legal.models import GeopoliticalEntity
from organization.models import Attribution, Contact, Organization, Unit
from thesaurus.models import ECH0166_THESAURUS_ID, Concept, Thesaurus


def api_response(services, config=None, capabilities=None):
    """Creates an API mock with the given responses.

    The arguments can either be a dictionary with the responses per language, or a dictionary with
    on response taken for all languages.

    Use it like this:

        with patch("harvest.management.commands.import_geodienste.get"):
            mock.side_effect = api_response(...)

    """

    def side_effect(url, timeout) -> dict:
        mock = Mock()

        if "services" in url:
            response = services
            language = url[-2:]
            mock.json.return_value = response.get(language, response)
        elif "viewer_config" in url:
            response = config or {}
            language = url[-2:]
            mock.json.return_value = response.get(language, response)
        elif "GetCapabilities" in url:
            response = capabilities or {}
            match = re.match(r".*/(deu|fra|eng|ita)\?.*", url)
            language = Lang(pt3=match.groups()[0]).pt1
            mock.status_code = 200
            mock.content = response.get(language, b"" if isinstance(response, dict) else response)
        else:
            raise NotImplementedError(f"Don't know how to handle request to {url}")

        return mock

    return side_effect


# --------------------------------------------------------------------------------------------------
# Organizations
# --------------------------------------------------------------------------------------------------
@patch("organization.models.Client")
@patch("harvest.management.commands.import_geodienste.get", name="get")
def test_command_creates_aggregate_organization(mock, client, db):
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

    mock.side_effect = api_response(
        {"services": [{"base_topic": "av", "canton": "LU", "broker": None}]}
    )

    out = StringIO()
    call_command("import_geodienste", organizations=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Organization with organization_id ch.kgk does not exist yet, creating a new one" in out
    assert "Attribution with attribution_id ch.kgk does not exist yet, creating a new one" in out

    org = Organization.objects.get(organization_id="ch.kgk")
    assert org.sgid == "org_kgk"
    assert org.name_de == "Konferenz der kantonalen Geoinformations- und Katasterstellen"
    assert org.name_fr == "Conférence des services cantonaux de la Géoinformation et du Cadastre"
    assert org.name_en == "Conference of Cantonal Geoinformation and Surveying Offices"
    assert org.name_it == "Conferenza dei servizi cantonali per la Geoinformazione e del Catasto"
    assert org.name_rm == "Conferenza dals posts chantunals da Geoinfurmaziun e Cataster"
    assert org.abbreviation_de == "KGK"
    assert org.abbreviation_fr == "CGC"
    assert org.abbreviation_en == "CGC"
    assert org.abbreviation_it == "CGC"
    assert org.abbreviation_rm == "CGC"
    assert org.data_source == Organization.DataSource.GEODIENSTE
    assert org.external_ids == [{"source": Organization.DataSource.GEODIENSTE, "id": "KGK"}]
    assert org.geopolitical_entity == geopolitical_entity

    att = org.attribution_set.get()
    assert att.name_de == "Konferenz der kantonalen Geoinformations- und Katasterstellen"
    assert att.name_fr == "Conférence des services cantonaux de la Géoinformation et du Cadastre"
    assert att.name_en == "Conference of Cantonal Geoinformation and Surveying Offices"
    assert att.name_it == "Conferenza dei servizi cantonali per la Geoinformazione e del Catasto"
    assert att.name_rm == "Conferenza dals posts chantunals da Geoinfurmaziun e Cataster"
    assert att.abbreviation_de == "KGK"
    assert att.abbreviation_fr == "CGC"
    assert att.abbreviation_en == "CGC"
    assert att.abbreviation_it == "CGC"
    assert att.abbreviation_rm == "CGC"
    assert att.url_de == "https://geodienste.ch/terms-of-use?locale=de"
    assert att.url_fr == "https://geodienste.ch/terms-of-use?locale=fr"
    assert att.url_en == "https://geodienste.ch/terms-of-use?locale=de"
    assert att.url_it == "https://geodienste.ch/terms-of-use?locale=it"
    assert att.url_rm == "https://geodienste.ch/terms-of-use?locale=de"

    out = StringIO()
    call_command("import_geodienste", organizations=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Organization with organization_id ch.kgk already exists" in out
    assert "Attribution with attribution_id ch.kgk already exists" in out


@patch("organization.models.Client")
@patch("harvest.management.commands.import_geodienste.get", name="get")
def test_command_aggregate_organization_federal_political_entity_not_existing(mock, client, db):
    mock.side_effect = api_response(
        {"services": [{"base_topic": "av", "canton": "LU", "broker": None}]}
    )

    out = StringIO()
    call_command("import_geodienste", organizations=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Organization with organization_id ch.kgk does not exist yet, creating a new one" in out
    assert "Federal geopolitical entity is None! Import geopolitical entities first" in out

    org = Organization.objects.get(organization_id="ch.kgk")
    assert org.name_de == "Konferenz der kantonalen Geoinformations- und Katasterstellen"
    assert org.name_fr == "Conférence des services cantonaux de la Géoinformation et du Cadastre"
    assert org.name_en == "Conference of Cantonal Geoinformation and Surveying Offices"
    assert org.name_it == "Conferenza dei servizi cantonali per la Geoinformazione e del Catasto"
    assert org.name_rm == "Conferenza dals posts chantunals da Geoinfurmaziun e Cataster"
    assert org.abbreviation_de == "KGK"
    assert org.abbreviation_fr == "CGC"
    assert org.abbreviation_en == "CGC"
    assert org.abbreviation_it == "CGC"
    assert org.abbreviation_rm == "CGC"
    assert org.data_source == Organization.DataSource.GEODIENSTE
    assert org.external_ids == [{"source": Organization.DataSource.GEODIENSTE, "id": "KGK"}]
    assert org.geopolitical_entity is None


@patch("organization.models.Client")
@patch("harvest.management.commands.import_geodienste.get", name="get")
def test_command_updates_aggregate_organization(mock, client, db):
    org = Organization(
        sgid="org_kgk",
        organization_id="ch.kgk",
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
        data_source=Organization.DataSource.GEODIENSTE,
        external_ids=[{"source": Organization.DataSource.GEODIENSTE, "id": "KGK"}],
    )
    org.save()

    att = Attribution(
        organization=org,
        attribution_id="ch.kgk",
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
        url_de="x",
        url_fr="x",
        url_en="x",
        url_it="x",
        url_rm="x",
        data_source=Attribution.DataSource.GEODIENSTE,
        external_ids=[{"source": Attribution.DataSource.GEODIENSTE, "id": "KGK"}],
    )
    att.save()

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

    mock.side_effect = api_response(
        {"services": [{"base_topic": "av", "canton": "LU", "broker": None}]}
    )

    out = StringIO()
    call_command("import_geodienste", organizations=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Organization with organization_id ch.kgk already exists" in out
    assert "Organization ch.kgk updated" in out
    assert "Attribution with attribution_id ch.kgk already exists" in out
    assert "Attribution ch.kgk updated" in out

    org.refresh_from_db()
    assert org.name_de == "Konferenz der kantonalen Geoinformations- und Katasterstellen"
    assert org.name_fr == "Conférence des services cantonaux de la Géoinformation et du Cadastre"
    assert org.name_en == "Conference of Cantonal Geoinformation and Surveying Offices"
    assert org.name_it == "Conferenza dei servizi cantonali per la Geoinformazione e del Catasto"
    assert org.name_rm == "Conferenza dals posts chantunals da Geoinfurmaziun e Cataster"
    assert org.abbreviation_de == "KGK"
    assert org.abbreviation_fr == "CGC"
    assert org.abbreviation_en == "CGC"
    assert org.abbreviation_it == "CGC"
    assert org.abbreviation_rm == "CGC"
    assert org.data_source == Organization.DataSource.GEODIENSTE
    assert org.external_ids == [{"source": Organization.DataSource.GEODIENSTE, "id": "KGK"}]
    assert org.geopolitical_entity == geopolitical_entity

    att.refresh_from_db()
    assert att.name_de == "Konferenz der kantonalen Geoinformations- und Katasterstellen"
    assert att.name_fr == "Conférence des services cantonaux de la Géoinformation et du Cadastre"
    assert att.name_en == "Conference of Cantonal Geoinformation and Surveying Offices"
    assert att.name_it == "Conferenza dei servizi cantonali per la Geoinformazione e del Catasto"
    assert att.name_rm == "Conferenza dals posts chantunals da Geoinfurmaziun e Cataster"
    assert att.abbreviation_de == "KGK"
    assert att.abbreviation_fr == "CGC"
    assert att.abbreviation_en == "CGC"
    assert att.abbreviation_it == "CGC"
    assert att.abbreviation_rm == "CGC"
    assert att.url_de == "https://geodienste.ch/terms-of-use?locale=de"
    assert att.url_fr == "https://geodienste.ch/terms-of-use?locale=fr"
    assert att.url_en == "https://geodienste.ch/terms-of-use?locale=de"
    assert att.url_it == "https://geodienste.ch/terms-of-use?locale=it"
    assert att.url_rm == "https://geodienste.ch/terms-of-use?locale=de"

    out = StringIO()
    call_command("import_geodienste", organizations=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Organization with organization_id ch.kgk already exists" in out
    assert "Organization ch.kgk updated" not in out


@patch("organization.models.Client")
@patch("harvest.management.commands.import_geodienste.get", name="get")
def test_command_uses_aggregate_organization_mapping(mock, client, db):
    org = Organization(
        sgid="org_kgk-cgc",
        organization_id="ch.kgk-cgc",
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
        data_source=Organization.DataSource.USER_INPUT,
        external_ids=[],
    )
    org.save()

    mapping = OrganizationMapping(
        provider_id_prefix="KGK", organization_id="ch.kgk-cgc", update=False
    )
    mapping.save()

    mock.side_effect = api_response(
        {"services": [{"base_topic": "av", "canton": "LU", "broker": None}]}
    )

    # ---------
    # No update
    # ---------
    out = StringIO()
    call_command("import_geodienste", organizations=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Mapping found for provider_id KGK: ch.kgk-cgc" in out
    assert "Organization ch.kgk-cgc updated" not in out

    org.refresh_from_db()
    assert org.name_de == "x"

    # ---------
    # Update
    # ---------
    mapping.update = True
    mapping.save()

    out = StringIO()
    call_command("import_geodienste", organizations=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Mapping found for provider_id KGK: ch.kgk-cgc" in out
    assert "Organization ch.kgk-cgc updated" in out

    org.refresh_from_db()
    assert org.name_de == "Konferenz der kantonalen Geoinformations- und Katasterstellen"
    assert org.name_fr == "Conférence des services cantonaux de la Géoinformation et du Cadastre"
    assert org.name_en == "Conference of Cantonal Geoinformation and Surveying Offices"
    assert org.name_it == "Conferenza dei servizi cantonali per la Geoinformazione e del Catasto"
    assert org.name_rm == "Conferenza dals posts chantunals da Geoinfurmaziun e Cataster"
    assert org.abbreviation_de == "KGK"
    assert org.abbreviation_fr == "CGC"
    assert org.abbreviation_en == "CGC"
    assert org.abbreviation_it == "CGC"
    assert org.abbreviation_rm == "CGC"

    out = StringIO()
    call_command("import_geodienste", organizations=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Mapping found for provider_id KGK: ch.kgk-cgc" in out
    assert "Organization with organization_id ch.kgk updated" not in out


@patch("organization.models.Client")
@patch("harvest.management.commands.import_geodienste.get", name="get")
def test_command_creates_cantonal_organization(mock, client, db):
    geopolitical_entity = GeopoliticalEntity.objects.create(
        geopolitical_entity_id="1",
        parent=None,
        type="cantonal",
        name_de="Luzern",
        name_fr="Lucerne",
        name_it="Lucerna",
        name_rm="Lucerna",
        abbr="LU",
    )

    mock.side_effect = api_response(
        {"services": [{"base_topic": "av", "canton": "LU", "broker": None}]}
    )

    out = StringIO()
    call_command("import_geodienste", organizations=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert (
        "Organization with organization_id ch.geodienste-lu does not exist yet, creating a new one"
        in out
    )

    org = Organization.objects.filter(organization_id="ch.geodienste-lu").first()
    assert org.sgid == "org_geodienste-lu"
    assert org.name_de == "geodienste Luzern"
    assert org.name_en == "geodienste Lucerne"
    assert org.name_fr == "geodienste Lucerne"
    assert org.name_it == "geodienste Lucerna"
    assert org.name_rm == "geodienste Lucerna"
    assert org.abbreviation_de == "LU"
    assert org.abbreviation_fr == "LU"
    assert org.abbreviation_en == "LU"
    assert org.abbreviation_it == "LU"
    assert org.abbreviation_rm == "LU"
    assert org.data_source == Organization.DataSource.GEODIENSTE
    assert org.external_ids == [{"source": Organization.DataSource.GEODIENSTE, "id": "LU"}]
    assert org.geopolitical_entity == geopolitical_entity

    out = StringIO()
    call_command("import_geodienste", organizations=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Organization with organization_id ch.geodienste-lu already exists" in out


@patch("organization.models.Client")
@patch("harvest.management.commands.import_geodienste.get", name="get")
def test_command_updates_cantonal_organization(mock, client, db):
    org = Organization(
        sgid="org_geodienste-lu",
        organization_id="ch.geodienste-lu",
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
        data_source=Organization.DataSource.GEODIENSTE,
        external_ids=[{"source": Organization.DataSource.GEODIENSTE, "id": "LU"}],
    )
    org.save()

    geopolitical_entity = GeopoliticalEntity.objects.create(
        geopolitical_entity_id="1",
        parent=None,
        type="cantonal",
        name_de="Luzern",
        name_fr="Lucerne",
        name_it="Lucerna",
        name_rm="Lucerna",
        abbr="LU",
    )

    mock.side_effect = api_response(
        {"services": [{"base_topic": "av", "canton": "LU", "broker": None}]}
    )

    out = StringIO()
    call_command("import_geodienste", organizations=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Organization with organization_id ch.geodienste-lu already exists" in out
    assert "Organization ch.geodienste-lu updated" in out

    org.refresh_from_db()
    assert org.name_de == "geodienste Luzern"
    assert org.name_en == "geodienste Lucerne"
    assert org.name_fr == "geodienste Lucerne"
    assert org.name_it == "geodienste Lucerna"
    assert org.name_rm == "geodienste Lucerna"
    assert org.abbreviation_de == "LU"
    assert org.abbreviation_fr == "LU"
    assert org.abbreviation_en == "LU"
    assert org.abbreviation_it == "LU"
    assert org.abbreviation_rm == "LU"
    assert org.data_source == Organization.DataSource.GEODIENSTE
    assert org.external_ids == [{"source": Organization.DataSource.GEODIENSTE, "id": "LU"}]
    assert org.geopolitical_entity == geopolitical_entity

    out = StringIO()
    call_command("import_geodienste", organizations=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Organization with organization_id ch.geodienste-lu already exists" in out


@patch("organization.models.Client")
@patch("harvest.management.commands.import_geodienste.get", name="get")
def test_command_creates_broker_organization(mock, client, db):
    mock.side_effect = api_response(
        {"services": [{"canton": "Broker", "broker": "BFE", "base_topic": "av"}]}
    )

    out = StringIO()
    call_command("import_geodienste", organizations=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Organization with organization_id ch.bfe does not exist yet, creating a new one" in out

    org = Organization.objects.filter(organization_id="ch.bfe").first()
    assert org.name_de == "BFE"
    assert org.name_en == "BFE"
    assert org.name_fr == "BFE"
    assert org.name_it == "BFE"
    assert org.name_rm == "BFE"
    assert org.abbreviation_de == "BFE"
    assert org.abbreviation_fr == "BFE"
    assert org.abbreviation_en == "BFE"
    assert org.abbreviation_it == "BFE"
    assert org.abbreviation_rm == "BFE"
    assert org.data_source == Organization.DataSource.GEODIENSTE
    assert org.external_ids == [{"source": Organization.DataSource.GEODIENSTE, "id": "BFE"}]
    assert org.geopolitical_entity is None


@patch("organization.models.Client")
@patch("harvest.management.commands.import_geodienste.get", name="get")
def test_command_updates_broker_organization(mock, client, db):
    org = Organization(
        sgid="org_bfe",
        organization_id="ch.bfe",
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
        data_source=Organization.DataSource.GEODIENSTE,
        external_ids=[{"source": Organization.DataSource.GEODIENSTE, "id": "BFE"}],
    )
    org.save()

    mock.side_effect = api_response(
        {"services": [{"base_topic": "av", "canton": None, "broker": "BFE"}]}
    )

    out = StringIO()
    call_command("import_geodienste", organizations=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Organization with organization_id ch.bfe already exists" in out
    assert "Organization ch.bfe updated" in out

    org.refresh_from_db()
    assert org.name_de == "BFE"
    assert org.name_en == "BFE"
    assert org.name_fr == "BFE"
    assert org.name_it == "BFE"
    assert org.name_rm == "BFE"
    assert org.abbreviation_de == "BFE"
    assert org.abbreviation_fr == "BFE"
    assert org.abbreviation_en == "BFE"
    assert org.abbreviation_it == "BFE"
    assert org.abbreviation_rm == "BFE"
    assert org.data_source == Organization.DataSource.GEODIENSTE
    assert org.external_ids == [{"source": Organization.DataSource.GEODIENSTE, "id": "BFE"}]
    assert org.geopolitical_entity is None

    out = StringIO()
    call_command("import_geodienste", organizations=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Organization with organization_id ch.bfe already exists" in out


@patch("organization.models.Client")
def test_command_creates_organization_from_file(client, db, tmp_path):
    for language in ("de", "fr", "it"):
        file = tmp_path / f"services_{language}.json"
        file.write_text(
            dumps({"services": [{"base_topic": "av", "canton": "Broker", "broker": "BFE"}]})
        )

    for language in ("de", "fr", "it", "en"):
        file = tmp_path / f"viewer_config_{language}.json"
        file.write_text(dumps({}))

    out = StringIO()
    call_command(
        "import_geodienste",
        organizations=True,
        directory=tmp_path,
        verbosity=2,
        stdout=out,
    )
    out = out.getvalue()

    assert "Organization with organization_id ch.bfe does not exist yet, creating a new one" in out


@patch("organization.models.Client")
@patch("harvest.management.commands.import_geodienste.get", name="get")
def test_command_uses_organization_mapping(mock, client, db):
    org_1 = Organization(
        sgid="org_geodienste-lu-new",
        organization_id="ch.geodienste-lu-new",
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
        data_source=Organization.DataSource.GEODIENSTE,
        external_ids=[{"source": Organization.DataSource.GEODIENSTE, "id": "LU"}],
    )
    org_1.save()
    org_2 = Organization(
        sgid="org_geodienste-lu",
        organization_id="ch.geodienste-lu",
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
        data_source=Organization.DataSource.GEODIENSTE,
        external_ids=[{"source": Organization.DataSource.GEODIENSTE, "id": "LU"}],
    )
    org_2.save()

    mock.side_effect = api_response(
        {"services": [{"base_topic": "av", "canton": "LU", "broker": None}]}
    )

    # ---------
    # No update
    # ---------
    mapping = OrganizationMapping(
        provider_id_prefix="LU", organization_id="ch.geodienste-lu-new", update=False
    )
    mapping.save()

    out = StringIO()
    call_command("import_geodienste", organizations=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Mapping found for provider_id LU: ch.geodienste-lu-new" in out
    assert "Organization ch.geodienste-lu-new updated" not in out

    org_1.refresh_from_db()
    assert org_1.organization_id == "ch.geodienste-lu-new"
    assert org_1.name_de == "x"
    assert org_1.external_ids == [{"source": Organization.DataSource.GEODIENSTE, "id": "LU"}]

    org_2.refresh_from_db()
    assert org_2.external_ids == []

    # ---------
    # Update
    # ---------
    mapping.update = True
    mapping.save()

    out = StringIO()
    call_command("import_geodienste", organizations=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Mapping found for provider_id LU: ch.geodienste-lu-new" in out
    assert "Organization ch.geodienste-lu-new updated" in out

    org_1.refresh_from_db()
    assert org_1.organization_id == "ch.geodienste-lu-new"
    assert org_1.name_de == "geodienste Luzern"
    assert org_1.name_en == "geodienste Lucerne"
    assert org_1.name_fr == "geodienste Lucerne"
    assert org_1.name_it == "geodienste Lucerna"
    assert org_1.name_rm == "geodienste Lucerna"
    assert org_1.abbreviation_de == "LU"
    assert org_1.abbreviation_fr == "LU"
    assert org_1.abbreviation_en == "LU"
    assert org_1.abbreviation_it == "LU"
    assert org_1.abbreviation_rm == "LU"
    assert org_1.data_source == Organization.DataSource.GEODIENSTE
    assert org_1.external_ids == [{"source": Organization.DataSource.GEODIENSTE, "id": "LU"}]


@patch("organization.models.Client")
@patch("harvest.management.commands.import_geodienste.get", name="get")
def test_command_cleans_organizations(mock, client, db):
    Organization(
        sgid="org_obsolete",
        organization_id="obsolete",
        name_de="obsolete",
        name_en="obsolete",
        name_fr="obsolete",
        abbreviation_de="obsolete",
        abbreviation_fr="obsolete",
        abbreviation_en="obsolete",
        data_source=Organization.DataSource.GEODIENSTE,
        external_ids=[],
    ).save()
    Organization(
        sgid="org_removed",
        organization_id="removed",
        name_de="removed",
        name_en="removed",
        name_fr="removed",
        abbreviation_de="removed",
        abbreviation_fr="removed",
        abbreviation_en="removed",
        data_source=Organization.DataSource.GEODIENSTE,
        external_ids=[{"source": Organization.DataSource.GEODIENSTE, "id": "removed"}],
    ).save()

    mock.side_effect = api_response(
        {"services": [{"canton": "LU", "broker": None, "base_topic": "av"}]}
    )

    # --------
    # No clean
    # --------
    out = StringIO()
    call_command("import_geodienste", organizations=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Organizations with removed external IDs found: removed" in out
    assert "Obsolete organizations found: obsolete" in out

    assert Organization.objects.filter(organization_id="obsolete").first()
    assert Organization.objects.filter(organization_id="removed").first()

    # --------
    # Clean
    # --------
    out = StringIO()
    call_command("import_geodienste", organizations=True, clean=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Removing obsolete external ID removed from organizations" in out
    assert "Removing obsolete organization obsolete" in out
    assert "Removing obsolete organization removed" in out

    assert not Organization.objects.filter(organization_id="obsolete").first()
    assert not Organization.objects.filter(organization_id="removed").first()


# --------------------------------------------------------------------------------------------------
# Contacts
# --------------------------------------------------------------------------------------------------
@patch("organization.models.Client")
@patch("harvest.management.commands.import_geodienste.get", name="get")
def test_command_skips_aggregate_contact_if_no_org(mock, client, db):
    mock.side_effect = api_response(
        {
            "services": [
                {
                    "canton": "LU",
                    "broker": None,
                    "base_topic": "av",
                    "contact_geo": None,
                    "contact_specialist_department": None,
                },
            ]
        }
    )

    out = StringIO()
    call_command("import_geodienste", contacts=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Organization with organization_id ch.kgk does not exist, skipping" in out


@patch("organization.models.Client")
@patch("harvest.management.commands.import_geodienste.get", name="get")
def test_command_creates_aggregate_contact(mock, client, db):
    mock.side_effect = api_response(
        {
            "services": [
                {
                    "canton": "LU",
                    "broker": None,
                    "base_topic": "av",
                    "contact_geo": None,
                    "contact_specialist_department": None,
                },
            ]
        }
    )

    org = Organization(
        sgid="org_kgk",
        organization_id="ch.kgk",
        name_de="Konferenz der kantonalen Geoinformations- und Katasterstellen",
        name_fr="Conférence des services cantonaux de la Géoinformation et du Cadastre",
        name_en="Konferenz der kantonalen Geoinformations- und Katasterstellen",
        name_it="Conferenza dei servizi cantonali per la Geoinformazione e del Catasto",
        name_rm="Conferenza dals posts chantunals da Geoinfurmaziun e Cataster",
        abbreviation_de="KGK",
        abbreviation_fr="CGC",
        abbreviation_en="KGK",
        abbreviation_it="CGC",
        abbreviation_rm="CGC",
        data_source=Organization.DataSource.GEODIENSTE,
        external_ids=[{"source": Organization.DataSource.GEODIENSTE, "id": "KGK"}],
    )
    org.save()

    out = StringIO()
    call_command("import_geodienste", contacts=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Contact KGK for organization ch.kgk does not exist yet, creating a new one" in out

    contact = org.contact_set.get()
    assert contact.data_source == Contact.DataSource.GEODIENSTE
    assert contact.external_ids == [{"source": Contact.DataSource.GEODIENSTE, "id": "KGK"}]
    assert contact.name_de == "Geschäftsstelle KGK-CGC"
    assert contact.name_fr == "Centre opérationnel KGK-CGC"
    assert contact.name_en == ""
    assert contact.name_it == "Direzione operativa KGK-CGC"
    assert contact.name_rm == ""
    assert contact.emails == ["support@geodienste.kgk-cgc.ch"]
    assert contact.phone is None
    assert contact.address_delivery_point == "Haus der Kantone, Speichergasse 6, Postfach"
    assert contact.address_postal_code == "3001"
    assert contact.address_city == "Bern"
    assert contact.address_country == "CH"
    assert contact.url_de == "https://kgk-cgc.ch/"
    assert contact.url_fr == "https://kgk-cgc.ch/fr"
    assert contact.url_en == "https://kgk-cgc.ch/"
    assert contact.url_it == "https://kgk-cgc.ch/it"
    assert contact.url_rm == "https://kgk-cgc.ch/"
    assert contact.legacy_contact == (
        "Geschäftsstelle KGK-CGC\n"
        "Haus der Kantone\n"
        "Speichergasse 6\n"
        "Postfach\n"
        "CH-3001 Bern\n"
        "support@geodienste.kgk-cgc.ch\n"
    )

    out = StringIO()
    call_command("import_geodienste", contacts=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Contact KGK for organization ch.kgk already exists" in out


@patch("organization.models.Client")
@patch("harvest.management.commands.import_geodienste.get", name="get")
def test_command_updates_aggregate_contact(mock, client, db):
    mock.side_effect = api_response(
        {
            "services": [
                {
                    "canton": "LU",
                    "broker": None,
                    "base_topic": "av",
                    "contact_geo": None,
                    "contact_specialist_department": None,
                },
            ]
        }
    )

    org = Organization(
        sgid="org_kgk",
        organization_id="ch.kgk",
        name_de="Konferenz der kantonalen Geoinformations- und Katasterstellen",
        name_fr="Conférence des services cantonaux de la Géoinformation et du Cadastre",
        name_en="Konferenz der kantonalen Geoinformations- und Katasterstellen",
        name_it="Conferenza dei servizi cantonali per la Geoinformazione e del Catasto",
        name_rm="Conferenza dals posts chantunals da Geoinfurmaziun e Cataster",
        abbreviation_de="KGK",
        abbreviation_fr="CGC",
        abbreviation_en="KGK",
        abbreviation_it="CGC",
        abbreviation_rm="CGC",
        data_source=Organization.DataSource.GEODIENSTE,
        external_ids=[{"source": Organization.DataSource.GEODIENSTE, "id": "KGK"}],
    )
    org.save()

    contact = Contact(
        organization=org,
        data_source=Organization.DataSource.GEODIENSTE,
        external_ids=[{"source": Organization.DataSource.GEODIENSTE, "id": "KGK"}],
    )
    contact.save()

    out = StringIO()
    call_command("import_geodienste", contacts=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Contact KGK for organization ch.kgk already exists" in out
    assert "Contact KGK for organization ch.kgk updated" in out

    contact.refresh_from_db()
    assert contact.data_source == Contact.DataSource.GEODIENSTE
    assert contact.external_ids == [{"source": Contact.DataSource.GEODIENSTE, "id": "KGK"}]
    assert contact.name_de == "Geschäftsstelle KGK-CGC"
    assert contact.name_fr == "Centre opérationnel KGK-CGC"
    assert contact.name_en == ""
    assert contact.name_it == "Direzione operativa KGK-CGC"
    assert contact.name_rm == ""
    assert contact.emails == ["support@geodienste.kgk-cgc.ch"]
    assert contact.phone is None
    assert contact.address_delivery_point == "Haus der Kantone, Speichergasse 6, Postfach"
    assert contact.address_postal_code == "3001"
    assert contact.address_city == "Bern"
    assert contact.address_country == "CH"
    assert contact.url_de == "https://kgk-cgc.ch/"
    assert contact.url_fr == "https://kgk-cgc.ch/fr"
    assert contact.url_en == "https://kgk-cgc.ch/"
    assert contact.url_it == "https://kgk-cgc.ch/it"
    assert contact.url_rm == "https://kgk-cgc.ch/"
    assert contact.legacy_contact == (
        "Geschäftsstelle KGK-CGC\n"
        "Haus der Kantone\n"
        "Speichergasse 6\n"
        "Postfach\n"
        "CH-3001 Bern\n"
        "support@geodienste.kgk-cgc.ch\n"
    )

    out = StringIO()
    call_command("import_geodienste", contacts=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Contact KGK for organization ch.kgk updated" not in out


@patch("organization.models.Client")
@patch("harvest.management.commands.import_geodienste.get", name="get")
def test_command_uses_aggregate_contact_mapping(mock, client, db):
    mock.side_effect = api_response(
        {
            "services": [
                {
                    "canton": "LU",
                    "broker": None,
                    "base_topic": "av",
                    "contact_geo": None,
                    "contact_specialist_department": None,
                },
            ]
        }
    )

    org = Organization(
        sgid="org_kgk-cgc",
        organization_id="ch.kgk-cgc",
        name_de="Konferenz der kantonalen Geoinformations- und Katasterstellen",
        name_fr="Conférence des services cantonaux de la Géoinformation et du Cadastre",
        name_en="Konferenz der kantonalen Geoinformations- und Katasterstellen",
        name_it="Conferenza dei servizi cantonali per la Geoinformazione e del Catasto",
        name_rm="Conferenza dals posts chantunals da Geoinfurmaziun e Cataster",
        abbreviation_de="KGK",
        abbreviation_fr="CGC",
        abbreviation_en="KGK",
        abbreviation_it="CGC",
        abbreviation_rm="CGC",
        data_source=Organization.DataSource.USER_INPUT,
        external_ids=[],
    )
    org.save()

    mapping = OrganizationMapping(
        provider_id_prefix="KGK", organization_id="ch.kgk-cgc", update=False
    )
    mapping.save()

    # ---------
    # Create
    # ---------
    out = StringIO()
    call_command("import_geodienste", contacts=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Mapping found for provider_id KGK: ch.kgk-cgc" in out
    assert "Contact KGK for organization ch.kgk-cgc does not exist yet, creating a new one" in out

    contact = org.contact_set.get()
    assert contact.data_source == Contact.DataSource.GEODIENSTE
    assert contact.external_ids == [{"source": Contact.DataSource.GEODIENSTE, "id": "KGK"}]
    assert contact.name_de == "Geschäftsstelle KGK-CGC"
    assert contact.name_fr == "Centre opérationnel KGK-CGC"
    assert contact.name_en == ""
    assert contact.name_it == "Direzione operativa KGK-CGC"
    assert contact.name_rm == ""
    assert contact.emails == ["support@geodienste.kgk-cgc.ch"]
    assert contact.phone is None
    assert contact.address_delivery_point == "Haus der Kantone, Speichergasse 6, Postfach"
    assert contact.address_postal_code == "3001"
    assert contact.address_city == "Bern"
    assert contact.address_country == "CH"
    assert contact.url_de == "https://kgk-cgc.ch/"
    assert contact.url_fr == "https://kgk-cgc.ch/fr"
    assert contact.url_en == "https://kgk-cgc.ch/"
    assert contact.url_it == "https://kgk-cgc.ch/it"
    assert contact.url_rm == "https://kgk-cgc.ch/"
    assert contact.legacy_contact == (
        "Geschäftsstelle KGK-CGC\n"
        "Haus der Kantone\n"
        "Speichergasse 6\n"
        "Postfach\n"
        "CH-3001 Bern\n"
        "support@geodienste.kgk-cgc.ch\n"
    )

    # ---------
    # No update
    # ---------
    contact.name_de = "X"
    contact.save()

    out = StringIO()
    call_command("import_geodienste", contacts=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Mapping found for provider_id KGK: ch.kgk-cgc" in out
    assert "Contact KGK for organization ch.kgk-cgc already exists" in out
    assert "Contact KGK for organization ch.kgk-cgc updated" not in out

    contact.refresh_from_db()
    assert contact.name_de == "X"

    # ---------
    # Update
    # ---------
    mapping.update = True
    mapping.save()

    out = StringIO()
    call_command("import_geodienste", contacts=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Mapping found for provider_id KGK: ch.kgk-cgc" in out
    assert "Contact KGK for organization ch.kgk-cgc already exists" in out
    assert "Contact KGK for organization ch.kgk-cgc updated" in out

    contact.refresh_from_db()
    assert contact.name_de == "Geschäftsstelle KGK-CGC"


@patch("organization.models.Client")
@patch("harvest.management.commands.import_geodienste.get", name="get")
def test_command_creates_updates_cleans_contact(mock, client, db):
    org = Organization(
        sgid="org_geodienste-lu",
        organization_id="ch.geodienste-lu",
        name_de="geodienste Luzern",
        name_en="geodienste Lucerne",
        name_fr="geodienste Lucerne",
        name_it="geodienste Lucerna",
        name_rm="geodienste Lucerna",
        abbreviation_de="LU",
        abbreviation_fr="LU",
        abbreviation_en="LU",
        abbreviation_it="LU",
        abbreviation_rm="LU",
        data_source=Organization.DataSource.GEODIENSTE,
    )
    org.save()
    Contact(
        organization=org,
        data_source=Contact.DataSource.GEODIENSTE,
        external_ids=[],
        legacy_contact="obsolete",
        name_en="obsolete",
    ).save()
    Contact(
        organization=org,
        data_source=Contact.DataSource.GEODIENSTE,
        external_ids=[{"source": Contact.DataSource.GEODIENSTE, "id": "removed"}],
        legacy_contact="removed",
        name_en="removed",
    ).save()
    Contact(organization=org, data_source=Contact.DataSource.GEOCAT, legacy_contact="geocat").save()

    # --------------
    # Create
    # --------------
    mock.side_effect = api_response(
        {
            "services": [
                {
                    "canton": "LU",
                    "broker": None,
                    "base_topic": "av",
                    "contact_geo": "Foo",
                    "contact_specialist_department": "Bar",
                },
                {
                    "canton": "LU",
                    "broker": None,
                    "base_topic": "gefahrenkarten",
                    "contact_geo": "Foo",
                    "contact_specialist_department": "Baz",
                },
                {
                    "canton": None,
                    "broker": "missing",
                    "base_topic": "missing",
                    "contact_geo": "Qux",
                    "contact_specialist_department": "Quz",
                },
            ]
        }
    )

    out = StringIO()
    call_command("import_geodienste", contacts=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Contact LU for organization ch.geodienste-lu does not exist yet, creating" in out
    assert "Contact LU.av for organization ch.geodienste-lu does not exist yet, creating" in out
    assert (
        "Contact LU.gefahrenkarten for organization ch.geodienste-lu does not exist yet, creating"
        in out
    )
    assert "Contact LU for organization ch.geodienste-lu already exists" in out
    assert "Organization with organization_id ch.missing does not exist, skipping" in out

    assert "Contacts with removed external IDs found: removed" in out
    assert "Obsolete contacts found: ch.geodienste-lu (obsolete)" in out

    assert Contact.objects.count() == 6
    assert {
        (
            tuple((ext["source"], ext["id"]) for ext in contact.external_ids),
            contact.legacy_contact,
        )
        for contact in org.contact_set.all()
    } == {
        ((), "obsolete"),
        (((Contact.DataSource.GEODIENSTE, "removed"),), "removed"),
        ((), "geocat"),
        (((Contact.DataSource.GEODIENSTE, "LU"),), "Foo"),
        (((Contact.DataSource.GEODIENSTE, "LU.av"),), "Bar"),
        (((Contact.DataSource.GEODIENSTE, "LU.gefahrenkarten"),), "Baz"),
    }

    # --------------
    # Update
    # --------------
    mock.side_effect = api_response(
        {
            "services": [
                {
                    "canton": "LU",
                    "broker": None,
                    "base_topic": "av",
                    "contact_geo": "Foobar",
                    "contact_specialist_department": "Quux",
                }
            ]
        }
    )

    out = StringIO()
    call_command("import_geodienste", contacts=True, clean=False, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Contact LU for organization ch.geodienste-lu already exists" in out
    assert "Contact LU for organization ch.geodienste-lu updated" in out
    assert "Contact LU.av for organization ch.geodienste-lu already exists" in out
    assert "Contact LU.av for organization ch.geodienste-lu updated" in out
    assert "Contacts with removed external IDs found: LU.gefahrenkarten, removed" in out
    assert "Obsolete contacts found: ch.geodienste-lu (obsolete)" in out

    assert Contact.objects.count() == 6
    assert {
        (
            tuple((ext["source"], ext["id"]) for ext in contact.external_ids),
            contact.legacy_contact,
        )
        for contact in org.contact_set.all()
    } == {
        ((), "obsolete"),
        (((Contact.DataSource.GEODIENSTE, "removed"),), "removed"),
        ((), "geocat"),
        (((Contact.DataSource.GEODIENSTE, "LU"),), "Foobar"),
        (((Contact.DataSource.GEODIENSTE, "LU.av"),), "Quux"),
        (((Contact.DataSource.GEODIENSTE, "LU.gefahrenkarten"),), "Baz"),
    }

    # --------------
    # Clean
    # --------------

    out = StringIO()
    call_command("import_geodienste", contacts=True, clean=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Contact LU for organization ch.geodienste-lu already exists" in out
    assert "Contact LU.av for organization ch.geodienste-lu already exists" in out
    assert "Removing obsolete external ID removed from contacts " in out
    assert "Removing obsolete external ID LU.gefahrenkarten from contacts" in out
    assert "Removing obsolete contact ch.geodienste-lu (obsolete)" in out
    assert "Removing obsolete contact ch.geodienste-lu (removed)" in out
    assert "Removing obsolete contact ch.geodienste-lu (None)" in out

    assert {
        (
            tuple((ext["source"], ext["id"]) for ext in contact.external_ids),
            contact.legacy_contact,
        )
        for contact in org.contact_set.all()
    } == {
        ((), "geocat"),
        (((Contact.DataSource.GEODIENSTE, "LU"),), "Foobar"),
        (((Contact.DataSource.GEODIENSTE, "LU.av"),), "Quux"),
    }


@patch("organization.models.Client")
@patch("harvest.management.commands.import_geodienste.get", name="get")
def test_command_organization_mapping_for_contact(mock, client, db):
    org = Organization(
        sgid="org_geodienste-lu",
        organization_id="ch.geodienste-lu",
        name_de="geodienste Luzern",
        name_en="geodienste Lucerne",
        name_fr="geodienste Lucerne",
        name_it="geodienste Lucerna",
        name_rm="geodienste Lucerna",
        abbreviation_de="LU",
        abbreviation_fr="LU",
        abbreviation_en="LU",
        abbreviation_it="LU",
        abbreviation_rm="LU",
        data_source=Organization.DataSource.GEODIENSTE,
    )
    org.save()

    OrganizationMapping(
        provider_id_prefix="LU", organization_id="ch.geodienste-lu", update=True
    ).save()

    mock.side_effect = api_response(
        {
            "services": [
                {
                    "canton": "LU",
                    "broker": None,
                    "base_topic": "av",
                    "contact_geo": "Foo",
                    "contact_specialist_department": None,
                }
            ]
        }
    )

    out = StringIO()
    call_command("import_geodienste", contacts=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Mapping found for provider_id LU: ch.geodienste-lu" in out
    assert "Contact LU for organization ch.geodienste-lu does not exist yet" in out

    assert Contact.objects.count() == 1
    assert {
        (
            tuple((ext["source"], ext["id"]) for ext in contact.external_ids),
            contact.legacy_contact,
        )
        for contact in org.contact_set.all()
    } == {
        (((Contact.DataSource.GEODIENSTE, "LU"),), "Foo"),
    }


# --------------------------------------------------------------------------------------------------
# Datasets
# --------------------------------------------------------------------------------------------------
@patch("organization.models.Client")
@patch("harvest.management.commands.import_geodienste.get", name="get")
def test_command_creates_datasets(mock, client, db):  # noqa: PLR0915
    org = Organization(
        sgid="org_kgk",
        organization_id="ch.kgk",
        name_de="Konferenz der kantonalen Geoinformations- und Katasterstellen",
        name_fr="Conférence des services cantonaux de la Géoinformation et du Cadastre",
        name_en="Konferenz der kantonalen Geoinformations- und Katasterstellen",
        name_it="Conferenza dei servizi cantonali per la Geoinformazione e del Catasto",
        name_rm="Conferenza dals posts chantunals da Geoinfurmaziun e Cataster",
        abbreviation_de="KGK",
        abbreviation_fr="CGC",
        abbreviation_en="KGK",
        abbreviation_it="CGC",
        abbreviation_rm="CGC",
    )
    org.save()

    attribution = Attribution(
        attribution_id="ch.kgk",
        organization=org,
        name_de="Konferenz der kantonalen Geoinformations- und Katasterstellen",
        name_fr="Conférence des services cantonaux de la Géoinformation et du Cadastre",
        name_en="Conference of Cantonal Geoinformation and Surveying Offices",
        abbreviation_de="KGK",
        abbreviation_fr="CGC",
        abbreviation_en="CGC",
    )
    attribution.save()

    contact = Contact(
        organization=org,
        emails=["support@geodienste.kgk-cgc.ch"],
        address_delivery_point="Haus der Kantone, Speichergasse 6, Postfach",
        address_postal_code="3001",
        address_city="Bern",
        address_country="CH",
        url_de="https://kgk-cgc.ch/",
        url_fr="https://kgk-cgc.ch/fr",
        url_it="https://kgk-cgc.ch/it",
    )
    contact.save()

    meta_data = {
        "dataset_url": "https://www.geocat.ch/geonetwork/srv/ita/catalog.search#/metadata/d929eef4-791d-4728-9d56-226b6952cf1f"
    }
    mock.side_effect = api_response(
        {
            "de": {
                "services": [
                    {
                        "canton": "LU",
                        "broker": None,
                        "base_topic": "av",
                        "topic_title": "Title DE",
                        "abstract": "Abstract DE",
                        "meta_data": meta_data,
                        "website": "https://geodienste.ch/services/av",
                        "keywords": "Keyword 1 DE, Keyword 2 DE",
                    }
                ]
            },
            "fr": {
                "services": [
                    {
                        "canton": "LU",
                        "broker": None,
                        "base_topic": "av",
                        "topic_title": "Title FR",
                        "abstract": "Abstract FR",
                        "meta_data": meta_data,
                        "website": "https://geodienste.ch/services/av",
                        "keywords": "",
                    }
                ]
            },
            "it": {
                "services": [
                    {
                        "canton": "LU",
                        "broker": None,
                        "base_topic": "av",
                        "topic_title": "Title IT",
                        "abstract": "Abstract IT",
                        "meta_data": meta_data,
                        "website": "https://geodienste.ch/services/av",
                        "keywords": None,
                    }
                ]
            },
        }
    )

    # ------
    # Create
    # ------
    out = StringIO()
    call_command("import_geodienste", datasets=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Dataset with dataset_id ch.kgk.av does not exist yet, creating a new one" in out
    assert (
        "Dataset with dataset_id ch.geodienste-lu.av does not exist yet, creating a new one" in out
    )
    assert "Adding relationship 'ch.geodienste-lu.av is a part of ch.kgk.av'" in out
    assert "Setting attribution ch.kgk for ch.kgk.av" in out

    assert Dataset.objects.count() == 2

    aggregate = Dataset.objects.get(dataset_id="ch.kgk.av")
    assert aggregate.data_source == Dataset.DataSource.GEODIENSTE
    assert aggregate.external_ids == [{"source": Dataset.DataSource.GEODIENSTE, "id": "KGK.av"}]
    assert aggregate.sgid == "dat_av"
    assert aggregate.description_de == "Abstract DE"
    assert aggregate.description_en == "Abstract DE"
    assert aggregate.description_fr == "Abstract FR"
    assert aggregate.description_it == "Abstract IT"
    assert aggregate.description_rm is None
    assert aggregate.geocat_id == "d929eef4-791d-4728-9d56-226b6952cf1f"
    assert aggregate.title_de == "Title DE"
    assert aggregate.title_en == "Title DE"
    assert aggregate.title_fr == "Title FR"
    assert aggregate.title_it == "Title IT"
    assert aggregate.title_short_de == "Title DE"
    assert aggregate.title_short_en == "Title DE"
    assert aggregate.title_short_fr == "Title FR"
    assert aggregate.title_short_it == "Title IT"
    assert aggregate.title_short_rm is None
    assert aggregate.additional_search_text_de == ["Keyword 1 DE", "Keyword 2 DE"]
    assert aggregate.additional_search_text_en == []
    assert aggregate.additional_search_text_fr == []
    assert aggregate.additional_search_text_it == []
    assert aggregate.additional_search_text_rm == []
    assert aggregate.status == Dataset.Status.PUBLISHED
    assert (
        aggregate.legacy_part_info_url_de
        == "https://geodienste.ch/services/av?locale=de#info_cantons"
    )
    assert (
        aggregate.legacy_part_info_url_fr
        == "https://geodienste.ch/services/av?locale=fr#info_cantons"
    )
    assert (
        aggregate.legacy_part_info_url_it
        == "https://geodienste.ch/services/av?locale=it#info_cantons"
    )
    assert aggregate.legacy_contacts == [
        {
            "role": "pointOfContact",
            "org_name": "Konferenz der kantonalen Geoinformations- und Katasterstellen",
            "org_name_de": "Konferenz der kantonalen Geoinformations- und Katasterstellen",
            "org_name_en": "Konferenz der kantonalen Geoinformations- und Katasterstellen",
            "org_name_fr": "Conférence des services cantonaux de la Géoinformation et du Cadastre",
            "org_name_it": "Conferenza dei servizi cantonali per la Geoinformazione e del Catasto",
            "org_name_rm": "Conferenza dals posts chantunals da Geoinfurmaziun e Cataster",
            "org_acronym": "KGK",
            "org_acronym_de": "KGK",
            "org_acronym_fr": "CGC",
            "org_acronym_en": "KGK",
            "org_acronym_it": "CGC",
            "org_acronym_rm": "CGC",
            "contact_voice": None,
            "contact_city": "Bern",
            "contact_postal_code": "3001",
            "contact_country": "CH",
            "contact_electronic_mail_addresses": ["support@geodienste.kgk-cgc.ch"],
            "contact_delivery_point": "Haus der Kantone, Speichergasse 6, Postfach",
            "online_resources": [
                {
                    "url": "https://kgk-cgc.ch/",
                    "url_de": "https://kgk-cgc.ch/",
                    "url_fr": "https://kgk-cgc.ch/fr",
                    "url_en": None,
                    "url_it": "https://kgk-cgc.ch/it",
                    "url_rm": None,
                }
            ],
        }
    ]
    assert aggregate.attribution == attribution

    part = Dataset.objects.get(dataset_id="ch.geodienste-lu.av")
    assert part.data_source == Dataset.DataSource.GEODIENSTE
    assert part.external_ids == [{"source": Dataset.DataSource.GEODIENSTE, "id": "LU.av"}]
    assert part.sgid == "dat_av-lu"
    assert part.description_de == "Abstract DE"
    assert part.description_en == "Abstract DE"
    assert part.description_fr == "Abstract FR"
    assert part.description_it == "Abstract IT"
    assert part.description_rm is None
    assert part.geocat_id is None
    assert part.title_de == "Title DE"
    assert part.title_en == "Title DE"
    assert part.title_fr == "Title FR"
    assert part.title_it == "Title IT"
    assert part.title_rm is None
    assert part.title_short_de == "Title DE"
    assert part.title_short_en == "Title DE"
    assert part.title_short_fr == "Title FR"
    assert part.title_short_it == "Title IT"
    assert part.title_short_rm is None
    assert part.status == Dataset.Status.PUBLISHED

    assert aggregate.related_datasets(DatasetToDataset.Role.PART).first() == part

    # ------
    # Re-Run
    # ------
    out = StringIO()
    call_command("import_geodienste", datasets=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Dataset with dataset_id ch.kgk.av already exists" in out
    assert "Dataset with dataset_id ch.geodienste-lu.av already exists" in out


@patch("organization.models.Client")
@patch("harvest.management.commands.import_geodienste.get", name="get")
def test_command_creates_broker_dataset(mock, client, db):  # noqa: PLR0915
    org = Organization(
        sgid="org_kgk",
        organization_id="ch.kgk",
        name_de="Konferenz der kantonalen Geoinformations- und Katasterstellen",
        name_fr="Conférence des services cantonaux de la Géoinformation et du Cadastre",
        name_en="Konferenz der kantonalen Geoinformations- und Katasterstellen",
        name_it="Conferenza dei servizi cantonali per la Geoinformazione e del Catasto",
        name_rm="Conferenza dals posts chantunals da Geoinfurmaziun e Cataster",
        abbreviation_de="KGK",
        abbreviation_fr="CGC",
        abbreviation_en="KGK",
        abbreviation_it="CGC",
        abbreviation_rm="CGC",
    )
    org.save()

    contact = Contact(
        organization=org,
        emails=["support@geodienste.kgk-cgc.ch"],
        address_delivery_point="Haus der Kantone, Speichergasse 6, Postfach",
        address_postal_code="3001",
        address_city="Bern",
        address_country="CH",
        url_de="https://kgk-cgc.ch/",
        url_fr="https://kgk-cgc.ch/fr",
        url_it="https://kgk-cgc.ch/it",
    )
    contact.save()

    broker = Organization(
        sgid="org_bfe",
        organization_id="ch.bfe",
        name_de="BFE",
        name_fr="BFE",
        name_en="BFE",
        abbreviation_de="BFE",
        abbreviation_fr="BFE",
        abbreviation_en="BFE",
    )
    broker.save()

    attribution = Attribution(
        attribution_id="ch.bfe",
        organization=broker,
        name_de="BFE",
        name_fr="BFE",
        name_en="BFE",
        abbreviation_de="BFE",
        abbreviation_fr="BFE",
        abbreviation_en="BFE",
    )
    attribution.save()

    meta_data = {
        "dataset_url": "https://www.geocat.ch/geonetwork/srv/ita/catalog.search#/metadata/d929eef4-791d-4728-9d56-226b6952cf1f"
    }
    mock.side_effect = api_response(
        {
            "de": {
                "services": [
                    {
                        "canton": "Broker",
                        "broker": "BFE",
                        "base_topic": "thermische_netze",
                        "topic_title": "Title DE",
                        "abstract": "Abstract DE",
                        "meta_data": meta_data,
                        "keywords": "Keyword 1 DE, Keyword 2 DE",
                    }
                ]
            },
            "fr": {
                "services": [
                    {
                        "canton": "Broker",
                        "broker": "BFE",
                        "base_topic": "thermische_netze",
                        "topic_title": "Title FR",
                        "abstract": "Abstract FR",
                        "meta_data": meta_data,
                        "keywords": "",
                    }
                ]
            },
            "it": {
                "services": [
                    {
                        "canton": "Broker",
                        "broker": "BFE",
                        "base_topic": "thermische_netze",
                        "topic_title": "Title IT",
                        "abstract": "Abstract IT",
                        "meta_data": meta_data,
                        "keywords": None,
                    }
                ]
            },
        }
    )

    # ------
    # Create
    # ------
    out = StringIO()
    call_command("import_geodienste", datasets=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Dataset with dataset_id ch.bfe.thermische_netze does not exist yet" in out
    assert "Creating dataset unit ch.bfe (default) as owner in ch.bfe.thermische_netze" in out
    assert "Creating dataset unit ch.kgk (default) as maintainer in ch.bfe.thermische_netze" in out
    assert "Setting attribution ch.bfe for ch.bfe.thermische_netze" in out

    assert Dataset.objects.count() == 1

    dataset = Dataset.objects.get(dataset_id="ch.bfe.thermische_netze")
    assert dataset.data_source == Dataset.DataSource.GEODIENSTE
    assert dataset.external_ids == [
        {"source": Dataset.DataSource.GEODIENSTE, "id": "BFE.thermische_netze"}
    ]
    assert dataset.description_de == "Abstract DE"
    assert dataset.description_en == "Abstract DE"
    assert dataset.description_fr == "Abstract FR"
    assert dataset.description_it == "Abstract IT"
    assert dataset.description_rm is None
    assert dataset.geocat_id == "d929eef4-791d-4728-9d56-226b6952cf1f"
    assert dataset.title_de == "Title DE"
    assert dataset.title_en == "Title DE"
    assert dataset.title_fr == "Title FR"
    assert dataset.title_it == "Title IT"
    assert dataset.title_rm is None
    assert dataset.title_short_de == "Title DE"
    assert dataset.title_short_en == "Title DE"
    assert dataset.title_short_fr == "Title FR"
    assert dataset.title_short_it == "Title IT"
    assert dataset.title_short_rm is None
    assert dataset.additional_search_text_de == ["Keyword 1 DE", "Keyword 2 DE"]
    assert dataset.additional_search_text_en == []
    assert dataset.additional_search_text_fr == []
    assert dataset.additional_search_text_it == []
    assert dataset.additional_search_text_rm == []
    assert dataset.legacy_part_info_url_de is None
    assert dataset.legacy_part_info_url_fr is None
    assert dataset.legacy_part_info_url_it is None
    assert dataset.status == Dataset.Status.PUBLISHED
    assert dataset.legacy_contacts == [
        {
            "role": "pointOfContact",
            "org_name": "Konferenz der kantonalen Geoinformations- und Katasterstellen",
            "org_name_de": "Konferenz der kantonalen Geoinformations- und Katasterstellen",
            "org_name_en": "Konferenz der kantonalen Geoinformations- und Katasterstellen",
            "org_name_fr": "Conférence des services cantonaux de la Géoinformation et du Cadastre",
            "org_name_it": "Conferenza dei servizi cantonali per la Geoinformazione e del Catasto",
            "org_name_rm": "Conferenza dals posts chantunals da Geoinfurmaziun e Cataster",
            "org_acronym": "KGK",
            "org_acronym_de": "KGK",
            "org_acronym_fr": "CGC",
            "org_acronym_en": "KGK",
            "org_acronym_it": "CGC",
            "org_acronym_rm": "CGC",
            "contact_voice": None,
            "contact_city": "Bern",
            "contact_postal_code": "3001",
            "contact_country": "CH",
            "contact_electronic_mail_addresses": ["support@geodienste.kgk-cgc.ch"],
            "contact_delivery_point": "Haus der Kantone, Speichergasse 6, Postfach",
            "online_resources": [
                {
                    "url": "https://kgk-cgc.ch/",
                    "url_de": "https://kgk-cgc.ch/",
                    "url_fr": "https://kgk-cgc.ch/fr",
                    "url_en": None,
                    "url_it": "https://kgk-cgc.ch/it",
                    "url_rm": None,
                }
            ],
        }
    ]
    assert dataset.attribution == attribution

    # ------
    # Re-Run
    # ------
    out = StringIO()
    call_command("import_geodienste", datasets=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Dataset with dataset_id ch.bfe.thermische_netze already exists" in out
    assert "Dataset unit ch.bfe (default) as owner in ch.bfe.thermische_netze already" in out
    assert "Dataset unit ch.kgk (default) as maintainer in ch.bfe.thermische_netze already" in out


@patch("harvest.management.commands.import_geodienste.get", name="get")
def test_command_updates_datasets(mock, db):  # noqa: PLR0915
    aggregate = Dataset(
        sgid="dat_av-kgk",
        dataset_id="ch.kgk.av",
        data_source=Dataset.DataSource.GEODIENSTE,
        external_ids=[{"source": Dataset.DataSource.GEODIENSTE, "id": "KGK.av"}],
        description_de="Abstract DE",
        description_en="Abstract EN",
        description_fr="Abstract FR",
        description_it="Abstract IT",
        description_rm=None,
        geocat_id="d929eef4-791d-4728-9d56-226b6952cf1f",
        title_de="Title DE",
        title_en="",
        title_fr="Title FR",
        title_it="Title IT",
        title_rm=None,
        status=Dataset.Status.PUBLISHED,
    )
    aggregate.save()

    part = Dataset(
        sgid="dat_av-lu",
        dataset_id="ch.geodienste-lu.av",
        data_source=Dataset.DataSource.GEODIENSTE,
        external_ids=[{"source": Dataset.DataSource.GEODIENSTE, "id": "LU.av"}],
        description_de="Abstract DE",
        description_en="Abstract EN",
        description_fr="",
        description_it="Abstract IT",
        description_rm=None,
        geocat_id=None,
        title_de="Title DE",
        title_en="Title DE",
        title_fr="Title FR",
        title_it="Title IT",
        title_rm=None,
        status=Dataset.Status.READY,
    )
    part.save()

    meta_data = {
        "dataset_url": "https://www.geocat.ch/geonetwork/srv/ita/catalog.search#/metadata/d929eef4-791d-4728-9d56-226b6952cf1f"
    }
    mock.side_effect = api_response(
        {
            "de": {
                "services": [
                    {
                        "canton": "LU",
                        "broker": None,
                        "base_topic": "av",
                        "topic_title": "Title DE",
                        "abstract": "Abstract DE",
                        "meta_data": meta_data,
                        "website": "https://geodienste.ch/services/av",
                        "keywords": "Keywords DE",
                    }
                ]
            },
            "fr": {
                "services": [
                    {
                        "canton": "LU",
                        "broker": None,
                        "base_topic": "av",
                        "topic_title": "Title FR",
                        "abstract": "Abstract FR",
                        "meta_data": meta_data,
                        "website": "https://geodienste.ch/services/av",
                        "keywords": "Keywords FR",
                    }
                ]
            },
            "it": {
                "services": [
                    {
                        "canton": "LU",
                        "broker": None,
                        "base_topic": "av",
                        "topic_title": "Title IT",
                        "abstract": "Abstract IT",
                        "meta_data": meta_data,
                        "website": "https://geodienste.ch/services/av",
                        "keywords": "Keywords IT",
                    }
                ]
            },
        }
    )

    # ------
    # Create
    # ------
    out = StringIO()
    call_command("import_geodienste", datasets=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Dataset with dataset_id ch.kgk.av already exists" in out
    assert "Dataset with dataset_id ch.geodienste-lu.av already exists" in out
    assert "Dataset with dataset_id ch.kgk.av changed, updating" in out
    assert "Dataset with dataset_id ch.geodienste-lu.av changed, updating" in out
    assert "Adding relationship 'ch.geodienste-lu.av is a part of ch.kgk.av'" in out

    aggregate.refresh_from_db()
    assert aggregate.data_source == Dataset.DataSource.GEODIENSTE
    assert aggregate.external_ids == [{"source": Dataset.DataSource.GEODIENSTE, "id": "KGK.av"}]
    assert aggregate.description_de == "Abstract DE"
    assert aggregate.description_en == "Abstract DE"
    assert aggregate.description_fr == "Abstract FR"
    assert aggregate.description_it == "Abstract IT"
    assert aggregate.description_rm is None
    assert aggregate.geocat_id == "d929eef4-791d-4728-9d56-226b6952cf1f"
    assert aggregate.title_de == "Title DE"
    assert aggregate.title_en == "Title DE"
    assert aggregate.title_fr == "Title FR"
    assert aggregate.title_it == "Title IT"
    assert aggregate.title_rm is None
    assert aggregate.status == Dataset.Status.PUBLISHED

    part.refresh_from_db()
    assert part.data_source == Dataset.DataSource.GEODIENSTE
    assert part.external_ids == [{"source": Dataset.DataSource.GEODIENSTE, "id": "LU.av"}]
    assert part.dataset_id == "ch.geodienste-lu.av"
    assert part.description_de == "Abstract DE"
    assert part.description_en == "Abstract DE"
    assert part.description_fr == "Abstract FR"
    assert part.description_it == "Abstract IT"
    assert part.description_rm is None
    assert part.geocat_id is None
    assert part.preferred_distribution_de_id is None
    assert part.preferred_distribution_fr_id is None
    assert part.preferred_distribution_en_id is None
    assert part.preferred_distribution_it_id is None
    assert part.preferred_distribution_rm_id is None
    assert part.title_de == "Title DE"
    assert part.title_en == "Title DE"
    assert part.title_fr == "Title FR"
    assert part.title_it == "Title IT"
    assert part.title_rm is None
    assert part.status == Dataset.Status.READY

    assert aggregate.related_datasets(DatasetToDataset.Role.PART).first() == part

    # ------
    # Re-Run
    # ------
    out = StringIO()
    call_command("import_geodienste", datasets=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "updating" not in out


@patch("harvest.management.commands.import_geodienste.get", name="get")
def test_command_uses_dataset_mapping(mock, db):
    aggregate = Dataset(
        sgid="dat_av-kgk-cgc",
        dataset_id="ch.kgk-cgc.av",
        data_source=Dataset.DataSource.USER_INPUT,
        external_ids=[],
        description_de="x",
        description_en="x",
        description_fr="x",
        description_it="x",
        description_rm="x",
        geocat_id="x",
        title_de="x",
        title_en="x",
        title_fr="x",
        title_it="x",
        title_rm="x",
    )
    aggregate.save()

    part = Dataset(
        sgid="dat_av-rawi",
        dataset_id="ch.rawi.av",
        data_source=Dataset.DataSource.USER_INPUT,
        external_ids=[],
        description_de="x",
        description_en="x",
        description_fr="x",
        description_it="x",
        description_rm="x",
        geocat_id=None,
        title_de="x",
        title_en="x",
        title_fr="x",
        title_it="x",
        title_rm="x",
    )
    part.save()

    aggregate_mapping = DatasetMapping(
        dataset_id_prefix="ch.kgk.av", dataset_id="ch.kgk-cgc.av", update=False
    )
    aggregate_mapping.save()
    part_mapping = DatasetMapping(
        dataset_id_prefix="ch.geodienste-lu.av", dataset_id="ch.rawi.av", update=False
    )
    part_mapping.save()

    meta_data = {
        "dataset_url": "https://www.geocat.ch/geonetwork/srv/ita/catalog.search#/metadata/d929eef4-791d-4728-9d56-226b6952cf1f"
    }
    mock.side_effect = api_response(
        {
            "de": {
                "services": [
                    {
                        "canton": "LU",
                        "broker": None,
                        "base_topic": "av",
                        "topic_title": "Title DE",
                        "abstract": "Abstract DE",
                        "meta_data": meta_data,
                        "website": "https://geodienste.ch/services/av",
                        "keywords": "Keywords DE",
                    }
                ]
            },
            "fr": {
                "services": [
                    {
                        "canton": "LU",
                        "broker": None,
                        "base_topic": "av",
                        "topic_title": "Title FR",
                        "abstract": "Abstract FR",
                        "meta_data": meta_data,
                        "website": "https://geodienste.ch/services/av",
                        "keywords": "Keywords FR",
                    }
                ]
            },
            "it": {
                "services": [
                    {
                        "canton": "LU",
                        "broker": None,
                        "base_topic": "av",
                        "topic_title": "Title IT",
                        "abstract": "Abstract IT",
                        "meta_data": meta_data,
                        "website": "https://geodienste.ch/services/av",
                        "keywords": "Keywords IT",
                    }
                ]
            },
        }
    )

    # ---------
    # No update
    # ---------
    out = StringIO()
    call_command("import_geodienste", datasets=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Dataset mapping found for dataset_id ch.kgk.av: ch.kgk-cgc.av" in out
    assert "Dataset mapping found for dataset_id ch.geodienste-lu.av: ch.rawi.av" in out

    aggregate.refresh_from_db()
    assert aggregate.title_de == "x"

    part.refresh_from_db()
    assert aggregate.title_de == "x"

    # ---------
    # Update
    # ---------
    aggregate_mapping.update = True
    aggregate_mapping.save()
    part_mapping.update = True
    part_mapping.save()

    out = StringIO()
    call_command("import_geodienste", datasets=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Dataset mapping found for dataset_id ch.kgk.av: ch.kgk-cgc.av" in out
    assert "Dataset mapping found for dataset_id ch.geodienste-lu.av: ch.rawi.av" in out
    assert "Dataset with dataset_id ch.kgk.av changed, updating" in out
    assert "Dataset with dataset_id ch.geodienste-lu.av changed, updating" in out

    aggregate.refresh_from_db()
    assert aggregate.data_source == Dataset.DataSource.USER_INPUT
    assert aggregate.external_ids == []
    assert aggregate.title_de == "Title DE"

    part.refresh_from_db()
    assert part.data_source == Dataset.DataSource.USER_INPUT
    assert part.external_ids == []
    assert part.title_de == "Title DE"

    assert aggregate.related_datasets(DatasetToDataset.Role.PART).first() == part


@patch("harvest.management.commands.import_geodienste.get", name="get")
def test_command_cleans_datasets(mock, db):
    Dataset(
        sgid="dat_obsolete",
        dataset_id="obsolete",
        data_source=Dataset.DataSource.GEODIENSTE,
        external_ids=[],
        description_de="Obsolete",
        description_en="Obsolete",
        description_fr="Obsolete",
        title_de="Obsolete",
        title_en="Obsolete",
        title_fr="Obsolete",
    ).save()
    Dataset(
        sgid="dat_removed",
        dataset_id="removed",
        data_source=Dataset.DataSource.GEODIENSTE,
        external_ids=[{"source": Dataset.DataSource.GEODIENSTE, "id": "KGK.removed"}],
        description_de="Removed",
        description_en="Removed",
        description_fr="Removed",
        title_de="Removed",
        title_en="Removed",
        title_fr="Removed",
    ).save()

    mock.side_effect = api_response(
        {
            "de": {
                "services": [
                    {
                        "canton": "LU",
                        "broker": None,
                        "base_topic": "av",
                        "topic_title": "Title DE",
                        "abstract": "Abstract DE",
                        "meta_data": {},
                        "website": "https://geodienste.ch/services/av",
                        "keywords": "Keywords DE",
                    }
                ]
            },
            "fr": {
                "services": [
                    {
                        "canton": "LU",
                        "broker": None,
                        "base_topic": "av",
                        "topic_title": "Title FR",
                        "abstract": "Abstract FR",
                        "meta_data": {},
                        "website": "https://geodienste.ch/services/av",
                        "keywords": "Keywords FR",
                    }
                ]
            },
            "it": {
                "services": [
                    {
                        "canton": "LU",
                        "broker": None,
                        "base_topic": "av",
                        "topic_title": "Title IT",
                        "abstract": "Abstract IT",
                        "meta_data": {},
                        "website": "https://geodienste.ch/services/av",
                        "keywords": "Keywords IT",
                    }
                ]
            },
        }
    )

    # ---------
    # No clean
    # --------
    out = StringIO()
    call_command("import_geodienste", datasets=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Datasets with removed external IDs found: KGK.removed" in out
    assert "Obsolete datasets found: obsolete" in out

    assert Dataset.objects.count() == 4

    # ------
    # Clean
    # ------
    out = StringIO()
    call_command("import_geodienste", datasets=True, clean=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Removing obsolete external ID KGK.removed from datasets" in out
    assert "Removing obsolete dataset obsolete" in out
    assert "Removing obsolete dataset removed" in out

    assert Dataset.objects.count() == 2


# --------------------------------------------------------------------------------------------------
# Dataset Units
# --------------------------------------------------------------------------------------------------
@patch("organization.models.Client")
@patch("harvest.management.commands.import_geodienste.get", name="get")
def test_command_creates_removes_dataset_unit(mock, client, db):
    meta_data = {
        "dataset_url": "https://www.geocat.ch/geonetwork/srv/ita/catalog.search#/metadata/d929eef4-791d-4728-9d56-226b6952cf1f"
    }
    mock.side_effect = api_response(
        {
            "de": {
                "services": [
                    {
                        "canton": "LU",
                        "broker": None,
                        "base_topic": "av",
                        "topic_title": "Title DE",
                        "abstract": "Abstract DE",
                        "meta_data": meta_data,
                        "website": "https://geodienste.ch/services/av",
                        "keywords": "Keywords DE",
                    }
                ]
            },
            "fr": {
                "services": [
                    {
                        "canton": "LU",
                        "broker": None,
                        "base_topic": "av",
                        "topic_title": "Title FR",
                        "abstract": "Abstract FR",
                        "meta_data": meta_data,
                        "website": "https://geodienste.ch/services/av",
                        "keywords": "Keywords FR",
                    }
                ]
            },
            "it": {
                "services": [
                    {
                        "canton": "LU",
                        "broker": None,
                        "base_topic": "av",
                        "topic_title": "Title IT",
                        "abstract": "Abstract IT",
                        "meta_data": meta_data,
                        "website": "https://geodienste.ch/services/av",
                        "keywords": "Keywords IT",
                    }
                ]
            },
        }
    )

    # ------
    # No org
    # ------
    out = StringIO()
    call_command("import_geodienste", datasets=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Organization with organization_id ch.kgk does not exist" in out
    assert "Organization with organization_id ch.geodienste-lu does not exist" in out

    # ------
    # Create
    # ------
    org_aggregate = Organization(
        sgid="org_kgk",
        organization_id="ch.kgk",
        name_de="Konferenz der kantonalen Geoinformations- und Katasterstellen",
        name_fr="Conférence des services cantonaux de la Géoinformation et du Cadastre",
        name_en="Konferenz der kantonalen Geoinformations- und Katasterstellen",
        name_it="Conferenza dei servizi cantonali per la Geoinformazione e del Catasto",
        name_rm="Conferenza dals posts chantunals da Geoinfurmaziun e Cataster",
        abbreviation_de="KGK",
        abbreviation_fr="CGC",
        abbreviation_en="KGK",
        abbreviation_it="CGC",
        abbreviation_rm="CGC",
        data_source=Organization.DataSource.GEODIENSTE,
        external_ids=[{"source": Organization.DataSource.GEODIENSTE, "id": "KGK"}],
    )
    org_aggregate.save()

    org_part = Organization(
        sgid="org_geodienste-lu",
        organization_id="ch.geodienste-lu",
        name_de="Kanton Luzern",
        name_en="Canton of Lucerne",
        name_fr="Canton de Lucerne",
        name_it="Cantone di Lucerna",
        name_rm="Chantun Lucerna",
        abbreviation_de="LU",
        abbreviation_fr="LU",
        abbreviation_en="LU",
        abbreviation_it="LU",
        abbreviation_rm="LU",
        data_source=Organization.DataSource.GEODIENSTE,
    )
    org_part.save()

    out = StringIO()
    call_command("import_geodienste", datasets=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Creating dataset unit ch.kgk (default) as owner in ch.kgk.av" in out
    assert (
        "Creating dataset unit ch.geodienste-lu (default) as maintainer in ch.geodienste-lu.av"
        in out
    )

    dataset_unit = org_aggregate.unit_set.get().dataset_units.get()
    assert dataset_unit.role == DatasetToUnit.Role.OWNER
    assert dataset_unit.dataset.dataset_id == "ch.kgk.av"

    dataset_unit = org_part.unit_set.get().dataset_units.get()
    assert dataset_unit.role == DatasetToUnit.Role.MAINTAINER
    assert dataset_unit.dataset.dataset_id == "ch.geodienste-lu.av"

    # ------
    # Rerun
    # ------
    out = StringIO()
    call_command("import_geodienste", datasets=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Dataset unit ch.kgk (default) as owner in ch.kgk.av already exists" in out
    assert (
        "Dataset unit ch.geodienste-lu (default) as maintainer in ch.geodienste-lu.av already "
        "exists" in out
    )

    # ------
    # Update
    # ------
    dataset = Dataset.objects.get(dataset_id="ch.geodienste-lu.av")
    unit = org_aggregate.unit_set.get()
    DatasetToUnit(dataset=dataset, unit=unit, role=DatasetToUnit.Role.MAINTAINER).save()
    DatasetToUnit(dataset=dataset, unit=unit, role=DatasetToUnit.Role.OWNER).save()

    out = StringIO()
    call_command("import_geodienste", datasets=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert (
        "Removing obsolete dataset unit ch.kgk (default) as maintainer in ch.geodienste-lu.av"
        in out
    )

    assert dataset.dataset_units.count() == 2


@patch("organization.models.Client")
@patch("harvest.management.commands.import_geodienste.get", name="get")
def test_command_uses_org_mapping_for_dataset_unit(mock, client, db):
    org_aggregate = Organization(
        sgid="org_kgk-cgc",
        organization_id="ch.kgk-cgc",
        name_de="Konferenz der kantonalen Geoinformations- und Katasterstellen",
        name_fr="Conférence des services cantonaux de la Géoinformation et du Cadastre",
        name_en="Konferenz der kantonalen Geoinformations- und Katasterstellen",
        name_it="Conferenza dei servizi cantonali per la Geoinformazione e del Catasto",
        name_rm="Conferenza dals posts chantunals da Geoinfurmaziun e Cataster",
        abbreviation_de="KGK",
        abbreviation_fr="CGC",
        abbreviation_en="KGK",
        abbreviation_it="CGC",
        abbreviation_rm="CGC",
    )
    org_aggregate.save()

    org_part = Organization(
        sgid="org_rawi",
        organization_id="ch.rawi",
        name_de="Raum und Wirtschaft",
        name_en="Raum und Wirtschaft",
        name_fr="Raum und Wirtschaft",
        abbreviation_de="RAWI",
        abbreviation_fr="RAWI",
        abbreviation_en="RAWI",
    )
    org_part.save()

    meta_data = {
        "dataset_url": "https://www.geocat.ch/geonetwork/srv/ita/catalog.search#/metadata/d929eef4-791d-4728-9d56-226b6952cf1f"
    }
    mock.side_effect = api_response(
        {
            "de": {
                "services": [
                    {
                        "canton": "LU",
                        "broker": None,
                        "base_topic": "av",
                        "topic_title": "Title DE",
                        "abstract": "Abstract DE",
                        "meta_data": meta_data,
                        "website": "https://geodienste.ch/services/av",
                        "keywords": "Keywords DE",
                    }
                ]
            },
            "fr": {
                "services": [
                    {
                        "canton": "LU",
                        "broker": None,
                        "base_topic": "av",
                        "topic_title": "Title FR",
                        "abstract": "Abstract FR",
                        "meta_data": meta_data,
                        "website": "https://geodienste.ch/services/av",
                        "keywords": "Keywords FR",
                    }
                ]
            },
            "it": {
                "services": [
                    {
                        "canton": "LU",
                        "broker": None,
                        "base_topic": "av",
                        "topic_title": "Title IT",
                        "abstract": "Abstract IT",
                        "meta_data": meta_data,
                        "website": "https://geodienste.ch/services/av",
                        "keywords": "Keywords IT",
                    }
                ]
            },
        }
    )

    OrganizationMapping(provider_id_prefix="KGK", organization_id="ch.kgk-cgc").save()
    OrganizationMapping(provider_id_prefix="LU", organization_id="ch.rawi").save()

    out = StringIO()
    call_command("import_geodienste", datasets=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Mapping found for provider_id KGK: ch.kgk-cgc" in out
    assert "Mapping found for provider_id LU: ch.rawi" in out
    assert "Creating dataset unit ch.kgk-cgc (default) as owner in ch.kgk.av" in out
    assert "Creating dataset unit ch.rawi (default) as maintainer in ch.geodienste-lu.av" in out

    dataset_unit = org_aggregate.unit_set.get().dataset_units.get()
    assert dataset_unit.role == DatasetToUnit.Role.OWNER
    assert dataset_unit.dataset.dataset_id == "ch.kgk.av"

    dataset_unit = org_part.unit_set.get().dataset_units.get()
    assert dataset_unit.role == DatasetToUnit.Role.MAINTAINER
    assert dataset_unit.dataset.dataset_id == "ch.geodienste-lu.av"


@patch("organization.models.Client")
@patch("harvest.management.commands.import_geodienste.get", name="get")
def test_command_uses_mapping_for_dataset_unit(mock, client, db):
    org_aggregate = Organization(
        sgid="org_kgk-cgc",
        organization_id="ch.kgk-cgc",
        name_de="Konferenz der kantonalen Geoinformations- und Katasterstellen",
        name_fr="Conférence des services cantonaux de la Géoinformation et du Cadastre",
        name_en="Konferenz der kantonalen Geoinformations- und Katasterstellen",
        name_it="Conferenza dei servizi cantonali per la Geoinformazione e del Catasto",
        name_rm="Conferenza dals posts chantunals da Geoinfurmaziun e Cataster",
        abbreviation_de="KGK",
        abbreviation_fr="CGC",
        abbreviation_en="KGK",
        abbreviation_it="CGC",
        abbreviation_rm="CGC",
    )
    org_aggregate.save()
    unit_aggregate = Unit(
        organization=org_aggregate, unit_id="aggregate", name_de="x", name_fr="x", name_en="x"
    )
    unit_aggregate.save()

    org_part = Organization(
        sgid="org_rawi",
        organization_id="ch.rawi",
        name_de="Raum und Wirtschaft",
        name_en="Raum und Wirtschaft",
        name_fr="Raum und Wirtschaft",
        abbreviation_de="RAWI",
        abbreviation_fr="RAWI",
        abbreviation_en="RAWI",
    )
    org_part.save()
    unit_part = Unit(organization=org_part, unit_id="part", name_de="x", name_fr="x", name_en="x")
    unit_part.save()

    meta_data = {
        "dataset_url": "https://www.geocat.ch/geonetwork/srv/ita/catalog.search#/metadata/d929eef4-791d-4728-9d56-226b6952cf1f"
    }
    mock.side_effect = api_response(
        {
            "de": {
                "services": [
                    {
                        "canton": "LU",
                        "broker": None,
                        "base_topic": "av",
                        "topic_title": "Title DE",
                        "abstract": "Abstract DE",
                        "meta_data": meta_data,
                        "website": "https://geodienste.ch/services/av",
                        "keywords": "Keywords DE",
                    },
                    {
                        "canton": "Broker",
                        "broker": "BFE",
                        "base_topic": "thermische_netze",
                        "topic_title": "Title DE",
                        "abstract": "Abstract DE",
                        "meta_data": meta_data,
                        "keywords": "Keyword 1 DE, Keyword 2 DE",
                    },
                ]
            },
            "fr": {
                "services": [
                    {
                        "canton": "LU",
                        "broker": None,
                        "base_topic": "av",
                        "topic_title": "Title FR",
                        "abstract": "Abstract FR",
                        "meta_data": meta_data,
                        "website": "https://geodienste.ch/services/av",
                        "keywords": "Keywords FR",
                    },
                    {
                        "canton": "Broker",
                        "broker": "BFE",
                        "base_topic": "thermische_netze",
                        "topic_title": "Title FR",
                        "abstract": "Abstract FR",
                        "meta_data": meta_data,
                        "keywords": "",
                    },
                ]
            },
            "it": {
                "services": [
                    {
                        "canton": "LU",
                        "broker": None,
                        "base_topic": "av",
                        "topic_title": "Title IT",
                        "abstract": "Abstract IT",
                        "meta_data": meta_data,
                        "website": "https://geodienste.ch/services/av",
                        "keywords": "Keywords IT",
                    },
                    {
                        "canton": "Broker",
                        "broker": "BFE",
                        "base_topic": "thermische_netze",
                        "topic_title": "Title IT",
                        "abstract": "Abstract IT",
                        "meta_data": meta_data,
                        "keywords": None,
                    },
                ]
            },
        }
    )

    DatasetToUnitMapping(
        dataset_id_prefix="ch.kgk.av",
        organization_id="ch.kgk-cgc",
        unit_id="aggregate",
        role=DatasetToUnit.Role.OWNER,
    ).save()
    DatasetToUnitMapping(
        dataset_id_prefix="ch.geodienste-lu.av",
        organization_id="ch.rawi",
        unit_id="part",
        role=DatasetToUnit.Role.MAINTAINER,
    ).save()

    DatasetToUnitMapping(
        dataset_id_prefix="ch.bfe.thermische_netze",
        organization_id="ch.kgk-cgc",
        unit_id="aggregate",
        role=DatasetToUnit.Role.OWNER,
    ).save()
    DatasetToUnitMapping(
        dataset_id_prefix="ch.bfe.thermische_netze",
        organization_id="ch.rawi",
        unit_id="part",
        role=DatasetToUnit.Role.MAINTAINER,
    ).save()

    out = StringIO()
    call_command("import_geodienste", datasets=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "dataset_id ch.bfe.thermische_netze and role owner: aggregate of ch.kgk-cgc" in out
    assert "dataset_id ch.geodienste-lu.av and role maintainer: part of ch.rawi" in out
    assert "dataset_id ch.bfe.thermische_netze and role owner: aggregate of ch.kgk-cgc" in out
    assert "dataset_id ch.bfe.thermische_netze and role maintainer: part of ch.rawi" in out

    assert {(du.role, du.dataset.dataset_id) for du in unit_aggregate.dataset_units.all()} == {
        ("owner", "ch.bfe.thermische_netze"),
        ("owner", "ch.kgk.av"),
    }

    assert {(du.role, du.dataset.dataset_id) for du in unit_part.dataset_units.all()} == {
        ("maintainer", "ch.geodienste-lu.av"),
        ("maintainer", "ch.bfe.thermische_netze"),
    }


# --------------------------------------------------------------------------------------------------
# Dataset Contacts
# --------------------------------------------------------------------------------------------------
@patch("organization.models.Client")
@patch("harvest.management.commands.import_geodienste.get", name="get")
def test_command_creates_updates_cleans_dataset_contacts(mock, client, db):
    org_aggregate = Organization(
        sgid="org_kgk",
        organization_id="ch.kgk",
        name_de="Konferenz der kantonalen Geoinformations- und Katasterstellen",
        name_fr="Conférence des services cantonaux de la Géoinformation et du Cadastre",
        name_en="Konferenz der kantonalen Geoinformations- und Katasterstellen",
        name_it="Conferenza dei servizi cantonali per la Geoinformazione e del Catasto",
        name_rm="Conferenza dals posts chantunals da Geoinfurmaziun e Cataster",
        abbreviation_de="KGK",
        abbreviation_fr="CGC",
        abbreviation_en="KGK",
        abbreviation_it="CGC",
        abbreviation_rm="CGC",
        data_source=Organization.DataSource.GEODIENSTE,
        external_ids=[{"source": Organization.DataSource.GEODIENSTE, "id": "KGK"}],
    )
    org_aggregate.save()
    contact_aggregate = Contact(
        organization=org_aggregate,
        data_source=Contact.DataSource.GEODIENSTE,
        external_ids=[{"source": Contact.DataSource.GEODIENSTE, "id": "KGK"}],
        name_en="kgk",
    )
    contact_aggregate.save()

    org_part = Organization(
        sgid="org_geodienste-lu",
        organization_id="ch.geodienste-lu",
        name_de="Kanton Luzern",
        name_en="Canton of Lucerne",
        name_fr="Canton de Lucerne",
        name_it="Cantone di Lucerna",
        name_rm="Chantun Lucerna",
        abbreviation_de="LU",
        abbreviation_fr="LU",
        abbreviation_en="LU",
        abbreviation_it="LU",
        abbreviation_rm="LU",
        data_source=Organization.DataSource.GEODIENSTE,
    )
    org_part.save()
    contact_part_org = Contact(
        organization=org_part,
        data_source=Contact.DataSource.GEODIENSTE,
        external_ids=[{"source": Contact.DataSource.GEODIENSTE, "id": "LU"}],
        name_en="LU",
    )
    contact_part_org.save()
    contact_part_specialist = Contact(
        organization=org_part,
        data_source=Contact.DataSource.GEODIENSTE,
        external_ids=[{"source": Contact.DataSource.GEODIENSTE, "id": "LU.av"}],
        name_en="LU.av",
    )
    contact_part_specialist.save()

    meta_data = {
        "dataset_url": "https://www.geocat.ch/geonetwork/srv/ita/catalog.search#/metadata/d929eef4-791d-4728-9d56-226b6952cf1f"
    }
    mock.side_effect = api_response(
        {
            "de": {
                "services": [
                    {
                        "canton": "LU",
                        "broker": None,
                        "base_topic": "av",
                        "topic_title": "Title DE",
                        "abstract": "Abstract DE",
                        "meta_data": meta_data,
                        "website": "https://geodienste.ch/services/av",
                        "keywords": "Keywords DE",
                    }
                ]
            },
            "fr": {
                "services": [
                    {
                        "canton": "LU",
                        "broker": None,
                        "base_topic": "av",
                        "topic_title": "Title FR",
                        "abstract": "Abstract FR",
                        "meta_data": meta_data,
                        "website": "https://geodienste.ch/services/av",
                        "keywords": "Keywords FR",
                    }
                ]
            },
            "it": {
                "services": [
                    {
                        "canton": "LU",
                        "broker": None,
                        "base_topic": "av",
                        "topic_title": "Title IT",
                        "abstract": "Abstract IT",
                        "meta_data": meta_data,
                        "website": "https://geodienste.ch/services/av",
                        "keywords": "Keywords IT",
                    }
                ]
            },
        }
    )

    # ------
    # Create
    # ------
    out = StringIO()
    call_command("import_geodienste", datasets=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Creating dataset contact ch.kgk (kgk) as pointOfContact in ch.kgk.av" in out
    assert (
        "Creating dataset contact ch.geodienste-lu (LU.av) as owner in ch.geodienste-lu.av" in out
    )
    assert (
        "Creating dataset contact ch.geodienste-lu (LU) as custodian in ch.geodienste-lu.av" in out
    )

    dataset_contact = contact_aggregate.dataset_contacts.get()
    assert dataset_contact.role == DatasetToContact.Role.POINT_OF_CONTACT
    assert dataset_contact.dataset.dataset_id == "ch.kgk.av"

    dataset_contact = contact_part_org.dataset_contacts.get()
    assert dataset_contact.role == DatasetToContact.Role.CUSTODIAN
    assert dataset_contact.dataset.dataset_id == "ch.geodienste-lu.av"

    dataset_contact = contact_part_specialist.dataset_contacts.get()
    assert dataset_contact.role == DatasetToContact.Role.OWNER
    assert dataset_contact.dataset.dataset_id == "ch.geodienste-lu.av"

    # ------
    # Update
    # ------
    contact_aggregate.external_ids = []
    contact_aggregate.save()

    contact_aggregate_new = Contact(
        organization=org_aggregate,
        data_source=Contact.DataSource.GEODIENSTE,
        external_ids=[{"source": Contact.DataSource.GEODIENSTE, "id": "KGK"}],
        name_en="kgk_new",
    )
    contact_aggregate_new.save()

    out = StringIO()
    call_command("import_geodienste", datasets=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Removing obsolete dataset contact ch.kgk (kgk) as pointOfContact in ch.kgk.av" in out
    assert "Creating dataset contact ch.kgk (kgk_new) as pointOfContact in ch.kgk.av" in out
    assert (
        "Dataset contact ch.geodienste-lu (LU.av) as owner in ch.geodienste-lu.av already exists"
        in out
    )
    assert (
        "Dataset contact ch.geodienste-lu (LU) as custodian in ch.geodienste-lu.av already exists"
        in out
    )

    assert contact_aggregate.dataset_contacts.first() is None

    dataset_contact = contact_aggregate_new.dataset_contacts.get()
    assert dataset_contact.role == DatasetToContact.Role.POINT_OF_CONTACT
    assert dataset_contact.dataset.dataset_id == "ch.kgk.av"

    dataset_contact = contact_part_org.dataset_contacts.get()
    assert dataset_contact.role == DatasetToContact.Role.CUSTODIAN
    assert dataset_contact.dataset.dataset_id == "ch.geodienste-lu.av"

    dataset_contact = contact_part_specialist.dataset_contacts.get()
    assert dataset_contact.role == DatasetToContact.Role.OWNER
    assert dataset_contact.dataset.dataset_id == "ch.geodienste-lu.av"


@patch("organization.models.Client")
@patch("harvest.management.commands.import_geodienste.get", name="get")
def test_command_uses_contact_mappings(mock, client, db):
    org_aggregate = Organization(
        sgid="org_kgk",
        organization_id="ch.kgk",
        name_de="Konferenz der kantonalen Geoinformations- und Katasterstellen",
        name_fr="Conférence des services cantonaux de la Géoinformation et du Cadastre",
        name_en="Konferenz der kantonalen Geoinformations- und Katasterstellen",
        name_it="Conferenza dei servizi cantonali per la Geoinformazione e del Catasto",
        name_rm="Conferenza dals posts chantunals da Geoinfurmaziun e Cataster",
        abbreviation_de="KGK",
        abbreviation_fr="CGC",
        abbreviation_en="KGK",
        abbreviation_it="CGC",
        abbreviation_rm="CGC",
    )
    org_aggregate.save()
    contact_aggregate = Contact(
        organization=org_aggregate,
        data_source=Contact.DataSource.GEODIENSTE,
        name_en="KGK",
    )
    contact_aggregate.save()

    org_part = Organization(
        sgid="org_geodienste-lu",
        organization_id="ch.geodienste-lu",
        name_de="Kanton Luzern",
        name_en="Canton of Lucerne",
        name_fr="Canton de Lucerne",
        name_it="Cantone di Lucerna",
        name_rm="Chantun Lucerna",
        abbreviation_de="LU",
        abbreviation_fr="LU",
        abbreviation_en="LU",
        abbreviation_it="LU",
        abbreviation_rm="LU",
    )
    org_part.save()
    contact_part_org = Contact(
        organization=org_part,
        name_en="LU",
    )
    contact_part_org.save()
    contact_part_specialist = Contact(
        organization=org_part,
        name_en="LU.av",
    )
    contact_part_specialist.save()

    DatasetToContactMapping(
        dataset_id_prefix="ch.kgk.av",
        role=DatasetToContact.Role.POINT_OF_CONTACT,
        organization_id="ch.kgk",
        contact_name_en="KGK",
    ).save()
    DatasetToContactMapping(
        dataset_id_prefix="ch.geodienste-lu.av",
        role=DatasetToContact.Role.CUSTODIAN,
        organization_id="ch.geodienste-lu",
        contact_name_en="LU",
    ).save()
    DatasetToContactMapping(
        dataset_id_prefix="ch.geodienste-lu.av",
        role=DatasetToContact.Role.OWNER,
        organization_id="ch.geodienste-lu",
        contact_name_en="LU.av",
    ).save()

    meta_data = {
        "dataset_url": "https://www.geocat.ch/geonetwork/srv/ita/catalog.search#/metadata/d929eef4-791d-4728-9d56-226b6952cf1f"
    }
    mock.side_effect = api_response(
        {
            "de": {
                "services": [
                    {
                        "canton": "LU",
                        "broker": None,
                        "base_topic": "av",
                        "topic_title": "Title DE",
                        "abstract": "Abstract DE",
                        "meta_data": meta_data,
                        "website": "https://geodienste.ch/services/av",
                        "keywords": "Keywords DE",
                    }
                ]
            },
            "fr": {
                "services": [
                    {
                        "canton": "LU",
                        "broker": None,
                        "base_topic": "av",
                        "topic_title": "Title FR",
                        "abstract": "Abstract FR",
                        "meta_data": meta_data,
                        "website": "https://geodienste.ch/services/av",
                        "keywords": "Keywords FR",
                    }
                ]
            },
            "it": {
                "services": [
                    {
                        "canton": "LU",
                        "broker": None,
                        "base_topic": "av",
                        "topic_title": "Title IT",
                        "abstract": "Abstract IT",
                        "meta_data": meta_data,
                        "website": "https://geodienste.ch/services/av",
                        "keywords": "Keywords IT",
                    }
                ]
            },
        }
    )

    out = StringIO()
    call_command("import_geodienste", datasets=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert (
        "Contact mapping found for dataset_id ch.kgk.av and role pointOfContact: ch.kgk (KGK)"
        in out
    )
    assert (
        "Contact mapping found for dataset_id ch.geodienste-lu.av and role owner: "
        "ch.geodienste-lu (LU.av)" in out
    )
    assert (
        "Contact mapping found for dataset_id ch.geodienste-lu.av and role custodian: "
        "ch.geodienste-lu (LU)" in out
    )
    assert "Creating dataset contact ch.kgk (KGK) as pointOfContact in ch.kgk.av" in out
    assert (
        "Creating dataset contact ch.geodienste-lu (LU.av) as owner in ch.geodienste-lu.av" in out
    )
    assert (
        "Creating dataset contact ch.geodienste-lu (LU) as custodian in ch.geodienste-lu.av" in out
    )

    dataset_contact = contact_aggregate.dataset_contacts.get()
    assert dataset_contact.role == DatasetToContact.Role.POINT_OF_CONTACT
    assert dataset_contact.dataset.dataset_id == "ch.kgk.av"

    dataset_contact = contact_part_org.dataset_contacts.get()
    assert dataset_contact.role == DatasetToContact.Role.CUSTODIAN
    assert dataset_contact.dataset.dataset_id == "ch.geodienste-lu.av"

    dataset_contact = contact_part_specialist.dataset_contacts.get()
    assert dataset_contact.role == DatasetToContact.Role.OWNER
    assert dataset_contact.dataset.dataset_id == "ch.geodienste-lu.av"


# --------------------------------------------------------------------------------------------------
# Concepts
# --------------------------------------------------------------------------------------------------
@patch("organization.models.Client")
@patch("harvest.management.commands.import_geodienste.get", name="get")
@patch("thesaurus.utils.get", name="rdf")
def test_command_creates_concepts(rdf, mock, client, db):  # noqa: PLR0915
    out = StringIO()
    call_command("loaddata", "app/fixtures/ech0166.json", stdout=out)
    out = out.getvalue()
    assert "Installed" in out

    concept = Concept.objects.filter(
        thesaurus__thesaurus_id=ECH0166_THESAURUS_ID, concept_id="imageryBaseMapsEarthCover_Imagery"
    ).first()

    aggregate_dataset = Dataset(
        sgid="dat_av-kgk",
        dataset_id="ch.kgk.av",
        description_de="Abstract DE",
        description_en="Abstract EN",
        description_fr="Abstract FR",
        title_de="Title DE",
        title_en="Title EN",
        title_fr="Title FR",
    )
    aggregate_dataset.save()
    aggregate_dataset.concepts.add(concept)

    part_dataset = Dataset(
        sgid="dat_av-lu",
        dataset_id="ch.geodienste-lu.av",
        description_de="Abstract DE",
        description_en="Abstract EN",
        description_fr="Abstract FR",
        title_de="Title DE",
        title_en="Title EN",
        title_fr="Title FR",
    )
    part_dataset.save()
    part_dataset.concepts.add(concept)

    mock.side_effect = api_response(
        {
            "services": [
                {
                    "canton": "LU",
                    "broker": None,
                    "base_topic": "av",
                    "keywords_gemet": "foo de",
                    "keywords_geocat": "bar de, baz de",
                }
            ]
        }
    )

    gemet_response = Mock()
    gemet_response.status_code = 200
    gemet_response.content = """<?xml version="1.0" encoding="UTF-8"?>
        <rdf:RDF
            xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
            xmlns:dc="http://purl.org/dc/elements/1.1/"
            xmlns:ns4="http://www.opengis.net/gml#"
            xmlns:skos="http://www.w3.org/2004/02/skos/core#"
            xmlns:rdfs="http://www.w3.org/2000/01/rdf-schema#">

            <rdf:Description rdf:about="concept/1">
                <skos:prefLabel xml:lang="de">foo de</skos:prefLabel>
                <skos:prefLabel xml:lang="fr">foo fr</skos:prefLabel>
                <skos:prefLabel xml:lang="en">foo en</skos:prefLabel>
                <skos:prefLabel xml:lang="it">foo it</skos:prefLabel>
                <rdf:type rdf:resource="http://www.w3.org/2004/02/skos/core#Concept"/>
            </rdf:Description>
        </rdf:RDF>"""

    geocat_response = Mock()
    geocat_response.status_code = 200
    geocat_response.content = """<?xml version="1.0" encoding="UTF-8"?>
        <rdf:RDF
            xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
            xmlns:dc="http://purl.org/dc/elements/1.1/"
            xmlns:ns4="http://www.opengis.net/gml#"
            xmlns:skos="http://www.w3.org/2004/02/skos/core#"
            xmlns:rdfs="http://www.w3.org/2000/01/rdf-schema#">

            <rdf:Description rdf:about="http://geocat.ch/concept#1">
                <skos:prefLabel xml:lang="de">bar de</skos:prefLabel>
                <skos:prefLabel xml:lang="fr">bar fr</skos:prefLabel>
                <skos:prefLabel xml:lang="en">bar en</skos:prefLabel>
                <skos:prefLabel xml:lang="it">bar it</skos:prefLabel>
                <skos:prefLabel xml:lang="rm">bar rm</skos:prefLabel>
                <rdf:type rdf:resource="http://www.w3.org/2004/02/skos/core#Concept"/>
            </rdf:Description>
        </rdf:RDF>"""

    # ------
    # Create
    # ------
    rdf.side_effect = [gemet_response, geocat_response]

    out = StringIO()
    call_command("import_geodienste", concepts=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Thesaurus geonetwork.thesaurus.external.theme.gemet created" in out
    assert "Thesaurus geonetwork.thesaurus.local.theme.geocat.ch created" in out
    assert "Loading lookup table / RDF from" in out
    assert "www.geocat.ch/geonetwork/srv/api/registries/vocabularies/external.theme.gemet" in out
    assert "www.geocat.ch/geonetwork/srv/api/registries/vocabularies/local.theme.geocat.ch" in out
    assert "Adding concept concept/1" in out
    assert "Adding concept http://geocat.ch/concept#1" in out
    assert "Concept baz de not found in thesaurus ThesaurusLookup" in out

    assert {k.label_fr for k in aggregate_dataset.concepts.all()} == {"Images", "bar fr", "foo fr"}
    assert {k.label_fr for k in part_dataset.concepts.all()} == {"Images", "bar fr", "foo fr"}
    assert Thesaurus.objects.count() == 3

    gemet = Thesaurus.objects.get(thesaurus_id="geonetwork.thesaurus.external.theme.gemet")
    concept = gemet.concept_set.first()
    assert concept.label_de == "foo de"
    assert concept.label_fr == "foo fr"
    assert concept.label_en == "foo en"
    assert concept.label_it == "foo it"
    assert concept.label_rm is None

    geocat = Thesaurus.objects.get(thesaurus_id="geonetwork.thesaurus.local.theme.geocat.ch")
    concept = geocat.concept_set.first()
    assert concept.label_de == "bar de"
    assert concept.label_fr == "bar fr"
    assert concept.label_en == "bar en"
    assert concept.label_it == "bar it"
    assert concept.label_rm == "bar rm"

    # ------
    # Re-run
    # ------
    part_dataset.concepts.clear()

    rdf.side_effect = [gemet_response, geocat_response]

    out = StringIO()
    call_command("import_geodienste", concepts=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert {k.label_fr for k in aggregate_dataset.concepts.all()} == {"Images", "bar fr", "foo fr"}
    assert {k.label_fr for k in part_dataset.concepts.all()} == {"bar fr", "foo fr"}


@patch("organization.models.Client")
@patch("harvest.management.commands.import_geodienste.get", name="get")
@patch("thesaurus.utils.get", name="rdf")
def test_command_use_mapping_for_concepts(rdf, mock, client, db):
    aggregate_dataset = Dataset(
        sgid="dat_av-kgk-cgc",
        dataset_id="ch.kgk-cgc.av",
        description_de="Abstract DE",
        description_en="Abstract EN",
        description_fr="Abstract FR",
        title_de="Title DE",
        title_en="Title EN",
        title_fr="Title FR",
    )
    aggregate_dataset.save()

    part_dataset = Dataset(
        sgid="dat_av-rawi",
        dataset_id="ch.rawi.av",
        description_de="Abstract DE",
        description_en="Abstract EN",
        description_fr="Abstract FR",
        title_de="Title DE",
        title_en="Title EN",
        title_fr="Title FR",
    )
    part_dataset.save()

    aggregate_mapping = DatasetMapping(
        dataset_id_prefix="ch.kgk.av", dataset_id="ch.kgk-cgc.av", update=False
    )
    aggregate_mapping.save()

    part_mapping = DatasetMapping(
        dataset_id_prefix="ch.geodienste-lu.av", dataset_id="ch.rawi.av", update=False
    )
    part_mapping.save()

    mock.side_effect = api_response(
        {
            "services": [
                {
                    "canton": "LU",
                    "broker": None,
                    "base_topic": "av",
                    "keywords_gemet": "foo de",
                    "keywords_geocat": None,
                }
            ]
        }
    )

    gemet_response = Mock()
    gemet_response.status_code = 200
    gemet_response.content = """<?xml version="1.0" encoding="UTF-8"?>
        <rdf:RDF
            xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
            xmlns:dc="http://purl.org/dc/elements/1.1/"
            xmlns:ns4="http://www.opengis.net/gml#"
            xmlns:skos="http://www.w3.org/2004/02/skos/core#"
            xmlns:rdfs="http://www.w3.org/2000/01/rdf-schema#">

            <rdf:Description rdf:about="concept/1">
                <skos:prefLabel xml:lang="de">foo de</skos:prefLabel>
                <skos:prefLabel xml:lang="fr">foo fr</skos:prefLabel>
                <skos:prefLabel xml:lang="en">foo en</skos:prefLabel>
                <skos:prefLabel xml:lang="it">foo it</skos:prefLabel>
                <rdf:type rdf:resource="http://www.w3.org/2004/02/skos/core#Concept"/>
            </rdf:Description>
        </rdf:RDF>"""

    geocat_response = Mock()
    geocat_response.status_code = 200
    geocat_response.content = """<?xml version="1.0" encoding="UTF-8"?>
        <rdf:RDF
            xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
            xmlns:dc="http://purl.org/dc/elements/1.1/"
            xmlns:ns4="http://www.opengis.net/gml#"
            xmlns:skos="http://www.w3.org/2004/02/skos/core#"
            xmlns:rdfs="http://www.w3.org/2000/01/rdf-schema#">
        </rdf:RDF>"""

    # ---------
    # No update
    # ---------
    rdf.side_effect = [gemet_response, geocat_response]

    out = StringIO()
    call_command("import_geodienste", concepts=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Dataset mapping found for dataset_id ch.kgk.av: ch.kgk-cgc.av" in out
    assert "Dataset mapping found for dataset_id ch.geodienste-lu.av: ch.rawi.av" in out

    assert aggregate_dataset.concepts.count() == 0
    assert part_dataset.concepts.count() == 0

    # ------
    # Re-run
    # ------
    aggregate_mapping.update = True
    aggregate_mapping.save()

    part_mapping.update = True
    part_mapping.save()

    rdf.side_effect = [gemet_response, geocat_response]

    out = StringIO()
    call_command("import_geodienste", concepts=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert aggregate_dataset.concepts.count() == 1
    assert part_dataset.concepts.count() == 1


# --------------------------------------------------------------------------------------------------
# Distributions
# --------------------------------------------------------------------------------------------------
@patch("organization.models.Client")
@patch("harvest.management.commands.import_geodienste.get", name="get")
def test_command_creates_updates_distributions(mock, client, db):  # noqa: PLR0915
    dataset = Dataset(
        sgid="dat_fixpunkte",
        dataset_id="ch.kgk.fixpunkte",
        description_de="Abstract DE",
        description_en="Abstract EN",
        description_fr="Abstract FR",
        title_de="Title DE",
        title_en="Title EN",
        title_fr="Title FR",
    )
    dataset.save()

    # ------
    # Create
    # ------
    mock.side_effect = api_response(
        services={
            "services": [
                {
                    "base_topic": "fixpunkte",
                    "canton": "lu",
                    "broker": None,
                }
            ]
        },
        config={
            "de": {
                "fixpunkte": {
                    "default": {
                        "layers": [{"name": "daten", "opacity": 0.9}],
                        "wms": "https://geodienste.ch/db/fixpunkte_0/deu",
                    },
                    "languages": ["deu", "fra", "ita", "eng"],
                    "derivates": {},
                }
            },
            "fr": {
                "fixpunkte": {
                    "default": {
                        "layers": [{"name": "donnees", "opacity": 0.9}],
                        "wms": "https://geodienste.ch/db/fixpunkte_0/fra",
                    },
                    "languages": ["deu", "fra", "ita", "eng"],
                    "derivates": {},
                }
            },
            "it": {
                "fixpunkte": {
                    "default": {
                        "layers": [{"name": "dati", "opacity": 0.9}],
                        "wms": "https://geodienste.ch/db/fixpunkte_0/ita",
                    },
                    "languages": ["deu", "fra", "ita", "eng"],
                    "derivates": {},
                }
            },
            "en": {
                "fixpunkte": {
                    "default": {
                        "layers": [{"name": "data", "opacity": 0.9}],
                        "wms": "https://geodienste.ch/db/fixpunkte_0/eng",
                    },
                    "languages": ["deu", "fra", "ita", "eng"],
                    "derivates": {},
                }
            },
        },
    )

    out = StringIO()
    call_command("import_geodienste", distributions=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "srv_wms-geodienste-fixpunkte does not exist yet" in out
    assert "srv_wms-geodienste-fixpunkte-availability does not" in out
    assert "srv_stac-geodienste not found, created" in out
    assert "WMS distribution with external ID daten" in out
    assert "WMS distribution with external ID donnees" in out
    assert "WMS distribution with external ID dati" in out
    assert "WMS distribution with external ID data" in out
    assert "WMS distribution with external ID availability" in out
    assert "STAC distribution with external ID fixpunkte" in out
    assert "as preferred de distribution for dataset ch.kgk.fixpunkte" in out
    assert "as preferred fr distribution for dataset ch.kgk.fixpunkte" in out
    assert "as preferred it distribution for dataset ch.kgk.fixpunkte" in out
    assert "as preferred en distribution for dataset ch.kgk.fixpunkte" in out

    # Dataservice: Data
    dataservice_data = Dataservice.objects.get(sgid="srv_wms-geodienste-fixpunkte")
    assert dataservice_data.data_source == Dataservice.DataSource.GEODIENSTE
    assert dataservice_data.external_ids == [
        {"source": Dataservice.DataSource.GEODIENSTE, "id": "fixpunkte"}
    ]
    assert dataservice_data.default_language == "de"
    assert dataservice_data.languages == ["de", "fr", "it", "en"]
    assert dataservice_data.title == "WMS geodienste.ch fixpunkte"
    assert (
        dataservice_data.capabilities_url
        == "https://geodienste.ch/db/fixpunkte_0/{lang3}?SERVICE=WMS&REQUEST=GetCapabilities"
    )

    # Datservice: Availability
    dataservice_availability = Dataservice.objects.get(
        sgid="srv_wms-geodienste-fixpunkte-availability"
    )
    assert dataservice_availability.data_source == Dataservice.DataSource.GEODIENSTE
    assert dataservice_availability.external_ids == [
        {"source": Dataservice.DataSource.GEODIENSTE, "id": "fixpunkte"}
    ]
    assert dataservice_availability.default_language == "de"
    assert dataservice_availability.languages == ["de", "fr", "it", "en"]
    assert dataservice_availability.title == "WMS geodienste.ch fixpunkte (availability)"
    assert (
        dataservice_availability.capabilities_url
        == "https://geodienste.ch/db/availability/fixpunkte/portrayal/{lang3}?SERVICE=WMS&REQUEST=GetCapabilities"
    )

    # Distribution: Data DE
    distribution_data_de = ExternalWMSDistribution.objects.get(
        external_ids__contains=[{"id": "daten"}]
    )
    assert distribution_data_de.data_source == Distribution.DataSource.GEODIENSTE
    assert distribution_data_de.external_ids == [
        {"source": Distribution.DataSource.GEODIENSTE, "id": "daten"}
    ]
    assert distribution_data_de.title_de == "Title DE"
    assert distribution_data_de.title_en == "Title EN"
    assert distribution_data_de.title_fr == "Title FR"
    assert distribution_data_de.description_de == "Abstract DE"
    assert distribution_data_de.description_en == "Abstract EN"
    assert distribution_data_de.description_fr == "Abstract FR"
    assert distribution_data_de.wms_layer_name == "daten"
    assert distribution_data_de.supported_languages == ["de", "rm"]
    assert distribution_data_de.opacity == Decimal("0.90")
    assert distribution_data_de.meta_information is False
    assert distribution_data_de.dataservice == dataservice_data
    assert distribution_data_de.dataset == dataset
    assert distribution_data_de.sgid.startswith("dst_fixpunkte-")

    # Distribution: Data FR
    distribution_data_fr = ExternalWMSDistribution.objects.get(
        external_ids__contains=[{"id": "donnees"}]
    )
    assert distribution_data_fr.data_source == Distribution.DataSource.GEODIENSTE
    assert distribution_data_fr.external_ids == [
        {"source": Distribution.DataSource.GEODIENSTE, "id": "donnees"}
    ]
    assert distribution_data_fr.title_de == "Title DE"
    assert distribution_data_fr.title_en == "Title EN"
    assert distribution_data_fr.title_fr == "Title FR"
    assert distribution_data_fr.description_de == "Abstract DE"
    assert distribution_data_fr.description_en == "Abstract EN"
    assert distribution_data_fr.description_fr == "Abstract FR"
    assert distribution_data_fr.wms_layer_name == "donnees"
    assert distribution_data_fr.supported_languages == ["fr"]
    assert distribution_data_fr.opacity == Decimal("0.90")
    assert distribution_data_fr.meta_information is False
    assert distribution_data_fr.dataservice == dataservice_data
    assert distribution_data_fr.dataset == dataset
    assert distribution_data_fr.sgid.startswith("dst_fixpunkte-")

    # Distribution: Data IT
    distribution_data_it = ExternalWMSDistribution.objects.get(
        external_ids__contains=[{"id": "dati"}]
    )
    assert distribution_data_it.data_source == Distribution.DataSource.GEODIENSTE
    assert distribution_data_it.external_ids == [
        {"source": Distribution.DataSource.GEODIENSTE, "id": "dati"}
    ]
    assert distribution_data_it.title_de == "Title DE"
    assert distribution_data_it.title_en == "Title EN"
    assert distribution_data_it.title_fr == "Title FR"
    assert distribution_data_it.description_de == "Abstract DE"
    assert distribution_data_it.description_en == "Abstract EN"
    assert distribution_data_it.description_fr == "Abstract FR"
    assert distribution_data_it.wms_layer_name == "dati"
    assert distribution_data_it.supported_languages == ["it"]
    assert distribution_data_it.opacity == Decimal("0.90")
    assert distribution_data_it.meta_information is False
    assert distribution_data_it.dataservice == dataservice_data
    assert distribution_data_it.dataset == dataset
    assert distribution_data_it.sgid.startswith("dst_fixpunkte-")

    # Distribution: Data EN
    distribution_data_en = ExternalWMSDistribution.objects.get(
        external_ids__contains=[{"id": "data"}]
    )
    assert distribution_data_en.data_source == Distribution.DataSource.GEODIENSTE
    assert distribution_data_en.external_ids == [
        {"source": Distribution.DataSource.GEODIENSTE, "id": "data"}
    ]
    assert distribution_data_en.title_de == "Title DE"
    assert distribution_data_en.title_en == "Title EN"
    assert distribution_data_en.title_fr == "Title FR"
    assert distribution_data_en.description_de == "Abstract DE"
    assert distribution_data_en.description_en == "Abstract EN"
    assert distribution_data_en.description_fr == "Abstract FR"
    assert distribution_data_en.wms_layer_name == "data"
    assert distribution_data_en.supported_languages == ["en"]
    assert distribution_data_en.opacity == Decimal("0.90")
    assert distribution_data_en.meta_information is False
    assert distribution_data_en.dataservice == dataservice_data
    assert distribution_data_en.dataset == dataset
    assert distribution_data_en.sgid.startswith("dst_fixpunkte-")

    # Distribution: Availability
    distribution_availability = ExternalWMSDistribution.objects.get(
        external_ids__contains=[{"id": "availability"}]
    )
    assert distribution_availability.data_source == Distribution.DataSource.GEODIENSTE
    assert distribution_availability.external_ids == [
        {"source": Distribution.DataSource.GEODIENSTE, "id": "availability"}
    ]
    assert distribution_availability.title_de == "Verfügbarkeit"
    assert distribution_availability.title_en == "Availability"
    assert distribution_availability.title_fr == "Disponibilité"
    assert distribution_availability.title_it == "Disponibilità"
    assert distribution_availability.description_de == "Kantonalen Verfügbarkeit der Daten."
    assert distribution_availability.description_en == "Availability of data at cantonal level."
    assert (
        distribution_availability.description_fr == "Disponibilité des données au niveau cantonal."
    )
    assert distribution_availability.description_it == "Disponibilità dei dati a livello cantonale."
    assert distribution_availability.wms_layer_name == "availability"
    assert distribution_availability.supported_languages == ["de", "fr", "en", "it", "rm"]
    assert distribution_availability.meta_information is True
    assert distribution_availability.dataservice == dataservice_availability
    assert distribution_availability.dataset == dataset
    assert distribution_availability.sgid.startswith("dst_fixpunkte-")

    # Dataservice: STAC
    dataservice_stac = Dataservice.objects.get(sgid=settings.STAC_DATASERVICE_SGID_GEODIENSTE)
    assert dataservice_stac.title == "STAC API Geodienste"
    assert (
        dataservice_stac.documentation_url_en
        == "https://geodienste.ch/api-docs/index.html?urls.primaryName=geodienste.ch%20STAC%20API"
    )
    assert dataservice_stac.landing_page_url == "https://geodienste.ch/stac"

    # Distribution: STAC
    distribution_stac = ExternalStacDistribution.objects.get(
        external_ids__contains=[{"id": "fixpunkte"}]
    )
    assert distribution_stac.data_source == Distribution.DataSource.GEODIENSTE
    assert distribution_stac.external_ids == [
        {"source": Distribution.DataSource.GEODIENSTE, "id": "fixpunkte"}
    ]
    assert distribution_stac.title_de == "STAC Download Collection"
    assert distribution_stac.title_en == "STAC Download Collection"
    assert distribution_stac.title_fr == "STAC Download Collection"
    assert distribution_stac.title_it == "STAC Download Collection"
    assert distribution_stac.title_rm == "STAC Download Collection"
    assert distribution_stac.description_de is None
    assert distribution_stac.description_en is None
    assert distribution_stac.description_fr is None
    assert distribution_stac.description_it is None
    assert distribution_stac.description_rm is None
    assert distribution_stac.stac_collection_id == "fixpunkte"
    assert distribution_stac.supported_languages == ["de", "fr", "en", "it", "rm"]
    assert distribution_stac.meta_information is False
    assert distribution_stac.dataservice.sgid == settings.STAC_DATASERVICE_SGID_GEODIENSTE
    assert distribution_stac.dataset == dataset
    assert distribution_stac.sgid.startswith("dst_fixpunkte-")

    # Dataset
    dataset.refresh_from_db()
    assert dataset.preferred_distribution_de == distribution_data_de
    assert dataset.preferred_distribution_fr == distribution_data_fr
    assert dataset.preferred_distribution_en == distribution_data_en
    assert dataset.preferred_distribution_it == distribution_data_it
    assert dataset.preferred_distribution_rm == distribution_data_de

    # ------
    # Update
    # ------
    dataservice_data.default_language = ""
    dataservice_data.languages = []
    dataservice_data.capabilities_url = "fixme"
    dataservice_data.save()

    distribution_data_de.wms_layer_name = "fixme"
    distribution_data_de.save()

    distribution_stac.stac_collection_id = "fixme"
    distribution_stac.save()

    out = StringIO()
    call_command("import_geodienste", distributions=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "srv_wms-geodienste-fixpunkte already exists" in out
    assert "srv_wms-geodienste-fixpunkte changed" in out
    assert "srv_wms-geodienste-fixpunkte-availability already exists" in out
    assert "daten for dataset ch.kgk.fixpunkte already exists" in out
    assert "donnees for dataset ch.kgk.fixpunkte already exists" in out
    assert "dati for dataset ch.kgk.fixpunkte already exists" in out
    assert "data for dataset ch.kgk.fixpunkte already exists" in out
    assert "availability for dataset ch.kgk.fixpunkte already exists" in out
    assert "fixpunkte for dataset ch.kgk.fixpunkte already exists" in out
    assert f"{distribution_data_de} changed" in out
    assert f"{distribution_stac} changed" in out

    dataservice_data.refresh_from_db()
    assert dataservice_data.default_language == "de"
    assert dataservice_data.languages == ["de", "fr", "it", "en"]
    assert (
        dataservice_data.capabilities_url
        == "https://geodienste.ch/db/fixpunkte_0/{lang3}?SERVICE=WMS&REQUEST=GetCapabilities"
    )

    distribution_data_de.refresh_from_db()
    assert distribution_data_de.wms_layer_name == "daten"

    distribution_stac.refresh_from_db()
    assert distribution_stac.stac_collection_id == "fixpunkte"

    out = StringIO()
    call_command("import_geodienste", distributions=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "changed" not in out


@patch("organization.models.Client")
@patch("harvest.management.commands.import_geodienste.get", name="get")
def test_command_creates_broker_distributions(mock, client, db):  # noqa: PLR0915
    dataset = Dataset(
        sgid="dat_thermische-netze",
        dataset_id="ch.bfe.thermische_netze",
        description_de="Abstract DE",
        description_en="Abstract EN",
        description_fr="Abstract FR",
        title_de="Title DE",
        title_en="Title EN",
        title_fr="Title FR",
    )
    dataset.save()

    # ------
    # Create
    # ------
    mock.side_effect = api_response(
        services={
            "services": [
                {
                    "base_topic": "thermische_netze",
                    "canton": "Broker",
                    "broker": "BFE",
                }
            ]
        },
        config={
            "de": {
                "thermische_netze": {
                    "default": {
                        "layers": [{"name": "daten", "opacity": 0.9}],
                        "wms": "https://geodienste.ch/db/thermische_netze_0/deu",
                    },
                    "languages": ["deu", "fra", "ita", "eng"],
                    "derivates": {},
                }
            },
            "fr": {
                "thermische_netze": {
                    "default": {
                        "layers": [{"name": "donnees", "opacity": 0.9}],
                        "wms": "https://geodienste.ch/db/thermische_netze_0/fra",
                    },
                    "languages": ["deu", "fra", "ita", "eng"],
                    "derivates": {},
                }
            },
            "it": {
                "thermische_netze": {
                    "default": {
                        "layers": [{"name": "dati", "opacity": 0.9}],
                        "wms": "https://geodienste.ch/db/thermische_netze_0/ita",
                    },
                    "languages": ["deu", "fra", "ita", "eng"],
                    "derivates": {},
                }
            },
            "en": {
                "thermische_netze": {
                    "default": {
                        "layers": [{"name": "data", "opacity": 0.9}],
                        "wms": "https://geodienste.ch/db/thermische_netze_0/eng",
                    },
                    "languages": ["deu", "fra", "ita", "eng"],
                    "derivates": {},
                }
            },
        },
    )

    out = StringIO()
    call_command("import_geodienste", distributions=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "srv_wms-geodienste-thermische-netze does not exist yet" in out
    assert "srv_wms-geodienste-thermische-netze-availability does not exist yet" in out
    assert "srv_stac-geodienste not found, created" in out
    assert "WMS distribution with external ID availability" in out
    assert "WMS distribution with external ID data" in out
    assert "WMS distribution with external ID daten" in out
    assert "WMS distribution with external ID dati" in out
    assert "WMS distribution with external ID donnees" in out
    assert "STAC distribution with external ID thermische_netze" in out
    assert "fr distribution for dataset ch.bfe.thermische_netze" in out
    assert "en distribution for dataset ch.bfe.thermische_netze" in out
    assert "de distribution for dataset ch.bfe.thermische_netze" in out
    assert "rm distribution for dataset ch.bfe.thermische_netze" in out
    assert "it distribution for dataset ch.bfe.thermische_netze" in out

    # Dataservice: Data
    dataservice_data = Dataservice.objects.get(sgid="srv_wms-geodienste-thermische-netze")
    assert dataservice_data.data_source == Dataservice.DataSource.GEODIENSTE
    assert dataservice_data.external_ids == [
        {"source": Dataservice.DataSource.GEODIENSTE, "id": "thermische_netze"}
    ]
    assert dataservice_data.default_language == "de"
    assert dataservice_data.languages == ["de", "fr", "it", "en"]
    assert dataservice_data.title == "WMS geodienste.ch thermische_netze"
    assert (
        dataservice_data.capabilities_url
        == "https://geodienste.ch/db/thermische_netze_0/{lang3}?SERVICE=WMS&REQUEST=GetCapabilities"
    )

    # Dataservice: Availability
    dataservice_availability = Dataservice.objects.get(
        sgid="srv_wms-geodienste-thermische-netze-availability"
    )
    assert dataservice_availability.data_source == Dataservice.DataSource.GEODIENSTE
    assert dataservice_availability.external_ids == [
        {"source": Dataservice.DataSource.GEODIENSTE, "id": "thermische_netze"}
    ]
    assert dataservice_availability.default_language == "de"
    assert dataservice_availability.languages == ["de", "fr", "it", "en"]
    assert dataservice_availability.title == "WMS geodienste.ch thermische_netze (availability)"
    assert (
        dataservice_availability.capabilities_url
        == "https://geodienste.ch/db/availability/thermische_netze/portrayal/{lang3}?SERVICE=WMS&REQUEST=GetCapabilities"
    )

    # Distribution: Data DE
    distribution_data_de = ExternalWMSDistribution.objects.get(
        external_ids__contains=[{"id": "daten"}]
    )
    assert distribution_data_de.data_source == Dataservice.DataSource.GEODIENSTE
    assert distribution_data_de.external_ids == [
        {"source": Dataservice.DataSource.GEODIENSTE, "id": "daten"}
    ]
    assert distribution_data_de.title_de == "Title DE"
    assert distribution_data_de.title_en == "Title EN"
    assert distribution_data_de.title_fr == "Title FR"
    assert distribution_data_de.description_de == "Abstract DE"
    assert distribution_data_de.description_en == "Abstract EN"
    assert distribution_data_de.description_fr == "Abstract FR"
    assert distribution_data_de.wms_layer_name == "daten"
    assert distribution_data_de.supported_languages == ["de", "rm"]
    assert distribution_data_de.opacity == Decimal("0.90")
    assert distribution_data_de.meta_information is False
    assert distribution_data_de.dataservice == dataservice_data
    assert distribution_data_de.dataset == dataset
    assert distribution_data_de.sgid.startswith("dst_thermische-netze-")

    # Distribution: Data FR
    distribution_data_fr = ExternalWMSDistribution.objects.get(
        external_ids__contains=[{"id": "donnees"}]
    )
    assert distribution_data_fr.data_source == Dataservice.DataSource.GEODIENSTE
    assert distribution_data_fr.external_ids == [
        {"source": Dataservice.DataSource.GEODIENSTE, "id": "donnees"}
    ]
    assert distribution_data_fr.title_de == "Title DE"
    assert distribution_data_fr.title_en == "Title EN"
    assert distribution_data_fr.title_fr == "Title FR"
    assert distribution_data_fr.description_de == "Abstract DE"
    assert distribution_data_fr.description_en == "Abstract EN"
    assert distribution_data_fr.description_fr == "Abstract FR"
    assert distribution_data_fr.wms_layer_name == "donnees"
    assert distribution_data_fr.supported_languages == ["fr"]
    assert distribution_data_fr.opacity == Decimal("0.90")
    assert distribution_data_fr.meta_information is False
    assert distribution_data_fr.dataservice == dataservice_data
    assert distribution_data_fr.dataset == dataset
    assert distribution_data_fr.sgid.startswith("dst_thermische-netze-")

    # Distribution: Data IT
    distribution_data_it = ExternalWMSDistribution.objects.get(
        external_ids__contains=[{"id": "dati"}]
    )
    assert distribution_data_it.data_source == Dataservice.DataSource.GEODIENSTE
    assert distribution_data_it.external_ids == [
        {"source": Dataservice.DataSource.GEODIENSTE, "id": "dati"}
    ]
    assert distribution_data_it.title_de == "Title DE"
    assert distribution_data_it.title_en == "Title EN"
    assert distribution_data_it.title_fr == "Title FR"
    assert distribution_data_it.description_de == "Abstract DE"
    assert distribution_data_it.description_en == "Abstract EN"
    assert distribution_data_it.description_fr == "Abstract FR"
    assert distribution_data_it.wms_layer_name == "dati"
    assert distribution_data_it.supported_languages == ["it"]
    assert distribution_data_it.opacity == Decimal("0.90")
    assert distribution_data_it.meta_information is False
    assert distribution_data_it.dataservice == dataservice_data
    assert distribution_data_it.dataset == dataset
    assert distribution_data_it.sgid.startswith("dst_thermische-netze-")

    # Distribution: Data EN
    distribution_data_en = ExternalWMSDistribution.objects.get(
        external_ids__contains=[{"id": "data"}]
    )
    assert distribution_data_en.data_source == Dataservice.DataSource.GEODIENSTE
    assert distribution_data_en.external_ids == [
        {"source": Dataservice.DataSource.GEODIENSTE, "id": "data"}
    ]
    assert distribution_data_en.title_de == "Title DE"
    assert distribution_data_en.title_en == "Title EN"
    assert distribution_data_en.title_fr == "Title FR"
    assert distribution_data_en.description_de == "Abstract DE"
    assert distribution_data_en.description_en == "Abstract EN"
    assert distribution_data_en.description_fr == "Abstract FR"
    assert distribution_data_en.wms_layer_name == "data"
    assert distribution_data_en.supported_languages == ["en"]
    assert distribution_data_en.opacity == Decimal("0.90")
    assert distribution_data_en.meta_information is False
    assert distribution_data_en.dataservice == dataservice_data
    assert distribution_data_en.dataset == dataset
    assert distribution_data_en.sgid.startswith("dst_thermische-netze-")

    # Distribution: Availability
    distribution_availability = ExternalWMSDistribution.objects.get(
        external_ids__contains=[{"id": "availability"}]
    )
    assert distribution_availability.data_source == Dataservice.DataSource.GEODIENSTE
    assert distribution_availability.external_ids == [
        {"source": Dataservice.DataSource.GEODIENSTE, "id": "availability"}
    ]
    assert distribution_availability.title_de == "Verfügbarkeit"
    assert distribution_availability.title_en == "Availability"
    assert distribution_availability.title_fr == "Disponibilité"
    assert distribution_availability.title_it == "Disponibilità"
    assert distribution_availability.description_de == "Kantonalen Verfügbarkeit der Daten."
    assert distribution_availability.description_en == "Availability of data at cantonal level."
    assert (
        distribution_availability.description_fr == "Disponibilité des données au niveau cantonal."
    )
    assert distribution_availability.description_it == "Disponibilità dei dati a livello cantonale."
    assert distribution_availability.wms_layer_name == "availability"
    assert distribution_availability.meta_information is True
    assert distribution_availability.dataservice == dataservice_availability
    assert distribution_availability.dataset == dataset
    assert distribution_availability.sgid.startswith("dst_thermische-netze-")

    # Dataservice: STAC
    dataservice_stac = Dataservice.objects.get(sgid=settings.STAC_DATASERVICE_SGID_GEODIENSTE)
    assert dataservice_stac.title == "STAC API Geodienste"
    assert (
        dataservice_stac.documentation_url_en
        == "https://geodienste.ch/api-docs/index.html?urls.primaryName=geodienste.ch%20STAC%20API"
    )
    assert dataservice_stac.landing_page_url == "https://geodienste.ch/stac"

    # Distribution: STAC
    distribution_stac = ExternalStacDistribution.objects.get(
        external_ids__contains=[{"id": "thermische_netze"}]
    )
    assert distribution_stac.data_source == Dataservice.DataSource.GEODIENSTE
    assert distribution_stac.external_ids == [
        {"source": Dataservice.DataSource.GEODIENSTE, "id": "thermische_netze"}
    ]
    assert distribution_stac.title_de == "STAC Download Collection"
    assert distribution_stac.title_en == "STAC Download Collection"
    assert distribution_stac.title_fr == "STAC Download Collection"
    assert distribution_stac.title_it == "STAC Download Collection"
    assert distribution_stac.title_rm == "STAC Download Collection"
    assert distribution_stac.description_de is None
    assert distribution_stac.description_en is None
    assert distribution_stac.description_fr is None
    assert distribution_stac.description_it is None
    assert distribution_stac.description_rm is None
    assert distribution_stac.stac_collection_id == "thermische_netze"
    assert distribution_stac.meta_information is False
    assert distribution_stac.dataservice.sgid == settings.STAC_DATASERVICE_SGID_GEODIENSTE
    assert distribution_stac.dataset == dataset
    assert distribution_stac.sgid.startswith("dst_thermische-netze-")

    # Dataset
    dataset.refresh_from_db()
    assert dataset.preferred_distribution_de == distribution_data_de
    assert dataset.preferred_distribution_fr == distribution_data_fr
    assert dataset.preferred_distribution_en == distribution_data_en
    assert dataset.preferred_distribution_it == distribution_data_it
    assert dataset.preferred_distribution_rm == distribution_data_de


@patch("organization.models.Client")
@patch("harvest.management.commands.import_geodienste.get", name="get")
def test_command_creates_distributions_title_from_wms(mock, client, db):
    out = StringIO()
    call_command("loaddata", "app/fixtures/dataservice.json", stdout=out)
    out = out.getvalue()
    assert "Installed" in out

    dataset = Dataset(
        sgid="dat_fixpunkte",
        dataset_id="ch.kgk.fixpunkte",
        description_de="x",
        description_en="x",
        description_fr="x",
        title_de="x",
        title_en="x",
        title_fr="x",
    )
    dataset.save()

    mock.side_effect = api_response(
        services={
            "services": [
                {
                    "base_topic": "fixpunkte",
                    "canton": "lu",
                    "broker": None,
                }
            ]
        },
        config={
            "de": {
                "fixpunkte": {
                    "default": {
                        "layers": [{"name": "fixpunkte", "opacity": 0.9}],
                        "wms": "https://geodienste.ch/db/fixpunkte_0/deu",
                    },
                    "languages": ["deu", "fra", "ita", "eng"],
                    "derivates": {},
                }
            },
            "fr": {
                "fixpunkte": {
                    "default": {
                        "layers": [{"name": "points_fixes", "opacity": 0.9}],
                        "wms": "https://geodienste.ch/db/fixpunkte_0/fra",
                    },
                    "languages": ["deu", "fra", "ita", "eng"],
                    "derivates": {},
                }
            },
            "it": {
                "fixpunkte": {
                    "default": {
                        "layers": [{"name": "punti_fissi", "opacity": 0.9}],
                        "wms": "https://geodienste.ch/db/fixpunkte_0/ita",
                    },
                    "languages": ["deu", "fra", "ita", "eng"],
                    "derivates": {},
                }
            },
            "en": {
                "fixpunkte": {
                    "default": {
                        "layers": [{"name": "control_points", "opacity": 0.9}],
                        "wms": "https://geodienste.ch/db/fixpunkte_0/eng",
                    },
                    "languages": ["deu", "fra", "ita", "eng"],
                    "derivates": {},
                }
            },
        },
        capabilities={
            "de": b"""<?xml version="1.0" encoding="UTF-8" standalone="no"?>
                <WMS_Capabilities version="1.3.0" xmlns="http://www.opengis.net/wms">
                    <Capability>
                        <Layer>
                            <Name>fixpunkte</Name>
                            <Title>Title DE</Title>
                            <Abstract>Abstract DE</Abstract>
                        </Layer>
                    </Capability>
                </WMS_Capabilities>""",
            "fr": b"""<?xml version="1.0" encoding="UTF-8" standalone="no"?>
                <WMS_Capabilities version="1.3.0" xmlns="http://www.opengis.net/wms">
                    <Capability>
                        <Layer>
                            <Name>points_fixes</Name>
                            <Title>Title FR</Title>
                            <Abstract>Abstract FR</Abstract>
                        </Layer>
                    </Capability>
                </WMS_Capabilities>""",
            "it": b"""<?xml version="1.0" encoding="UTF-8" standalone="no"?>
                <WMS_Capabilities version="1.3.0" xmlns="http://www.opengis.net/wms">
                    <Capability>
                        <Layer>
                            <Name>punti_fissi</Name>
                            <Title>Title IT</Title>
                            <Abstract>Abstract IT</Abstract>
                        </Layer>
                    </Capability>
                </WMS_Capabilities>""",
            "en": b"""<?xml version="1.0" encoding="UTF-8" standalone="no"?>
                <WMS_Capabilities version="1.3.0" xmlns="http://www.opengis.net/wms">
                    <Capability>
                        <Layer>
                            <Name>control_points</Name>
                            <Title>Title EN</Title>
                            <Abstract>Abstract EN</Abstract>
                        </Layer>
                    </Capability>
                </WMS_Capabilities>""",
        },
    )

    out = StringIO()
    call_command("import_geodienste", distributions=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "fixpunkte for dataset ch.kgk.fixpunkte" in out
    assert "points_fixes for dataset ch.kgk.fixpunkte" in out
    assert "punti_fissi for dataset ch.kgk.fixpunkte" in out
    assert "control_points for dataset ch.kgk.fixpunkte" in out

    for external_id in ("fixpunkte", "points_fixes", "punti_fissi", "control_points"):
        distribution = ExternalWMSDistribution.objects.get(
            external_ids__contains=[{"id": external_id}]
        )
        assert distribution.title_de == "Title DE"
        assert distribution.title_en == "Title EN"
        assert distribution.title_fr == "Title FR"
        assert distribution.title_it == "Title IT"
        assert distribution.title_rm is None
        assert distribution.description_de == "Abstract DE"
        assert distribution.description_en == "Abstract EN"
        assert distribution.description_fr == "Abstract FR"
        assert distribution.description_it == "Abstract IT"
        assert distribution.description_rm is None


@patch("organization.models.Client")
@patch("harvest.management.commands.import_geodienste.get", name="get")
def test_command_cleans_distributions(mock, client, db):
    dataset = Dataset(
        sgid="dat_av-kgk",
        dataset_id="ch.kgk.av",
        description_de="Abstract DE",
        description_en="Abstract EN",
        description_fr="Abstract FR",
        title_de="Title DE",
        title_en="Title EN",
        title_fr="Title FR",
    )
    dataset.save()

    dataservice_obsolete = WMSDataservice(
        sgid="srv_obsolete",
        data_source=Dataservice.DataSource.GEODIENSTE,
        external_ids=[],
    )
    dataservice_obsolete.save()

    dataservice_removed = WMSDataservice(
        sgid="srv_removed",
        data_source=Dataservice.DataSource.GEODIENSTE,
        external_ids=[{"source": Dataservice.DataSource.GEODIENSTE, "id": "removed"}],
    )
    dataservice_removed.save()

    ExternalWMSDistribution(
        sgid="dst_obsolete-123",
        data_source=Distribution.DataSource.GEODIENSTE,
        external_ids=[],
        wms_layer_name="daten",
        dataset=dataset,
        dataservice=dataservice_obsolete,
    ).save()
    ExternalStacDistribution(
        sgid="dst_obsolete-456",
        data_source=Distribution.DataSource.GEODIENSTE,
        external_ids=[],
        stac_collection_id="daten",
        dataset=dataset,
    ).save()
    ExternalWMSDistribution(
        sgid="dst_removed-123",
        data_source=Distribution.DataSource.GEODIENSTE,
        external_ids=[{"source": Distribution.DataSource.GEODIENSTE, "id": "removed"}],
        wms_layer_name="daten",
        dataset=dataset,
        dataservice=dataservice_removed,
    ).save()
    ExternalStacDistribution(
        sgid="dst_removed-456",
        data_source=Distribution.DataSource.GEODIENSTE,
        external_ids=[{"source": Distribution.DataSource.GEODIENSTE, "id": "removed"}],
        stac_collection_id="daten",
        dataset=dataset,
    ).save()

    mock.side_effect = api_response(
        services={
            "services": [
                {
                    "base_topic": "av",
                    "canton": "lu",
                    "broker": None,
                    "getcapabilities_wms": [
                        "https://geodienste.ch/db/av_0/deu?SERVICE=WMS&REQUEST=GetCapabilities"
                    ],
                }
            ]
        },
        config={
            "de": {
                "av": {
                    "default": {
                        "layers": [{"name": "daten", "opacity": 0.9}],
                        "wms": "https://geodienste.ch/db/av_0/deu",
                    },
                    "languages": ["deu", "fra", "ita", "eng"],
                    "derivates": {},
                }
            },
            "fr": {
                "av": {
                    "default": {
                        "layers": [{"name": "donnees", "opacity": 0.9}],
                        "wms": "https://geodienste.ch/db/av_0/fra",
                    },
                    "languages": ["deu", "fra", "ita", "eng"],
                    "derivates": {},
                }
            },
            "it": {
                "av": {
                    "default": {
                        "layers": [{"name": "dati", "opacity": 0.9}],
                        "wms": "https://geodienste.ch/db/av_0/ita",
                    },
                    "languages": ["deu", "fra", "ita", "eng"],
                    "derivates": {},
                }
            },
            "en": {
                "av": {
                    "default": {
                        "layers": [{"name": "data", "opacity": 0.9}],
                        "wms": "https://geodienste.ch/db/av_0/eng",
                    },
                    "languages": ["deu", "fra", "ita", "eng"],
                    "derivates": {},
                }
            },
        },
    )

    # --------
    # No clean
    # --------
    out = StringIO()
    call_command("import_geodienste", distributions=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Dataservices with removed external IDs found: removed" in out
    assert "Obsolete dataservices found: srv_obsolete" in out
    assert "Externalstacdistributions with removed external IDs found: removed" in out
    assert "Obsolete externalwmsdistributions found: dst_obsolete-123" in out
    assert "Obsolete externalstacdistributions found: dst_obsolete-456" in out

    assert Dataservice.objects.count() == 5
    assert Distribution.objects.count() == 10

    # --------
    # Clean
    # --------
    out = StringIO()
    call_command("import_geodienste", distributions=True, clean=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Removing obsolete external ID removed from dataservices" in out
    assert "Removing obsolete dataservice srv_obsolete" in out
    assert "Removing obsolete dataservice srv_removed" in out
    assert "Removing obsolete external ID removed from externalstacdistributions" in out
    assert "Removing obsolete externalwmsdistribution dst_obsolete-123" in out
    assert "Removing obsolete externalwmsdistribution dst_removed-123" in out
    assert "Removing obsolete externalstacdistribution dst_obsolete-456" in out
    assert "Removing obsolete externalstacdistribution dst_removed-456" in out

    assert Dataservice.objects.count() == 3
    assert Distribution.objects.count() == 6


@patch("organization.models.Client")
@patch("harvest.management.commands.import_geodienste.get", name="get")
def test_command_uses_dataset_mapping_for_distributions(mock, client, db):
    Dataset(
        sgid="dat_av-kgk",
        dataset_id="ch.kgk.av",
        description_de="Abstract DE",
        description_en="Abstract EN",
        description_fr="Abstract FR",
        title_de="Title DE",
        title_en="Title EN",
        title_fr="Title FR",
    ).save()
    dataset = Dataset(
        sgid="dat_av-kgk-cgc",
        dataset_id="ch.kgk-cgc.av",
        description_de="Abstract DE",
        description_en="Abstract EN",
        description_fr="Abstract FR",
        title_de="Title DE",
        title_en="Title EN",
        title_fr="Title FR",
    )
    dataset.save()

    DatasetMapping(dataset_id_prefix="ch.kgk.av", dataset_id="ch.kgk-cgc.av").save()

    mock.side_effect = api_response(
        services={
            "services": [
                {
                    "base_topic": "av",
                    "canton": "lu",
                    "broker": None,
                    "getcapabilities_wms": [
                        "https://geodienste.ch/db/av_0/deu?SERVICE=WMS&REQUEST=GetCapabilities"
                    ],
                }
            ]
        },
        config={
            "de": {
                "av": {
                    "default": {
                        "layers": [{"name": "daten", "opacity": 0.9}],
                        "wms": "https://geodienste.ch/db/av_0/deu",
                    },
                    "languages": ["deu", "fra", "ita", "eng"],
                    "derivates": {},
                }
            },
            "fr": {
                "av": {
                    "default": {
                        "layers": [{"name": "donnees", "opacity": 0.9}],
                        "wms": "https://geodienste.ch/db/av_0/fra",
                    },
                    "languages": ["deu", "fra", "ita", "eng"],
                    "derivates": {},
                }
            },
            "it": {
                "av": {
                    "default": {
                        "layers": [{"name": "dati", "opacity": 0.9}],
                        "wms": "https://geodienste.ch/db/av_0/ita",
                    },
                    "languages": ["deu", "fra", "ita", "eng"],
                    "derivates": {},
                }
            },
            "en": {
                "av": {
                    "default": {
                        "layers": [{"name": "data", "opacity": 0.9}],
                        "wms": "https://geodienste.ch/db/av_0/eng",
                    },
                    "languages": ["deu", "fra", "ita", "eng"],
                    "derivates": {},
                }
            },
        },
    )

    out = StringIO()
    call_command("import_geodienste", distributions=True, verbosity=2, stdout=out)
    out = out.getvalue()

    assert "Dataset mapping found for dataset_id ch.kgk.av: ch.kgk-cgc.av" in out
    assert "preferred de distribution for dataset ch.kgk-cgc.av" in out
    assert "preferred rm distribution for dataset ch.kgk-cgc.av" in out
    assert "preferred fr distribution for dataset ch.kgk-cgc.av" in out
    assert "preferred it distribution for dataset ch.kgk-cgc.av" in out
    assert "preferred en distribution for dataset ch.kgk-cgc.av" in out

    dataset.refresh_from_db()
    assert dataset.preferred_distribution_de
    assert dataset.preferred_distribution_fr
    assert dataset.preferred_distribution_en
    assert dataset.preferred_distribution_it
    assert dataset.preferred_distribution_rm
