from unittest.mock import patch

import pytest

from organization.models import Unit

# ==========  GET  ==========


@patch("utils.auth._get_vp_client")
@pytest.mark.parametrize(("username", "status_code"), [("anonymous", 401), ("user", 403)])
def test_get_unit_unauthorized(vp_client, username, status_code, user_headers, unit, client):
    vp_client.return_value.is_authorized.return_value = False
    response = client.get(
        f"/api/v1/organizations/{unit.organization.sgid}/units/{unit.sgid}",
        headers=user_headers[username],
    )

    assert response.status_code == status_code


@pytest.mark.parametrize("username", ["superuser", "organization_admin"])
def test_get_unit_returns_existing_with_default_language(username, user_headers, unit, client):
    response = client.get(
        f"/api/v1/organizations/{unit.organization.sgid}/units/{unit.sgid}",
        headers=user_headers[username],
    )

    assert response.status_code == 200
    assert response.json() == {
        "sgid": "unt_bafu-fauna",
        "organization_sgid": "org_bafu",
        "name": "Fauna",
        "name_translations": {
            "de": "Fauna",
            "fr": "Faune",
            "en": "Fauna",
            "it": "Fauna",
            "rm": "Fauna",
        },
    }


def test_get_unit_returns_with_language_from_query(user_headers, unit, client):
    response = client.get(
        f"/api/v1/organizations/{unit.organization.sgid}/units/{unit.sgid}?lang=fr",
        headers=user_headers["superuser"],
    )

    assert response.status_code == 200
    assert response.json() == {
        "sgid": "unt_bafu-fauna",
        "organization_sgid": "org_bafu",
        "name": "Faune",
        "name_translations": {
            "de": "Fauna",
            "fr": "Faune",
            "en": "Fauna",
            "it": "Fauna",
            "rm": "Fauna",
        },
    }


def test_get_unit_returns_404_for_nonexisting_organization(user_headers, client, unit):
    response = client.get(
        f"/api/v1/organizations/non_existant/units/{unit.sgid}",
        headers=user_headers["superuser"],
    )

    assert response.status_code == 404
    assert response.json() == {"code": 404, "description": "Resource not found"}

    response = client.get(
        f"/api/v1/organizations/{unit.sgid}/units/non_existant",
        headers=user_headers["superuser"],
    )

    assert response.status_code == 404
    assert response.json() == {"code": 404, "description": "Resource not found"}


def test_get_unit_skips_translations_that_are_not_available(user_headers, unit, client):
    unit = Unit.objects.last()
    unit.name_it = None
    unit.name_rm = None
    unit.abbreviation_it = None
    unit.abbreviation_rm = None
    unit.save()

    response = client.get(
        f"/api/v1/organizations/{unit.organization.sgid}/units/{unit.sgid}",
        headers=user_headers["superuser"],
    )

    assert response.status_code == 200
    assert response.json() == {
        "sgid": "unt_bafu-fauna",
        "organization_sgid": "org_bafu",
        "name": "Fauna",
        "name_translations": {
            "de": "Fauna",
            "fr": "Faune",
            "en": "Fauna",
        },
    }


def test_get_unit_returns_with_language_from_header(user_headers, unit, client):
    response = client.get(
        f"/api/v1/organizations/{unit.organization.sgid}/units/{unit.sgid}",
        headers=user_headers["superuser"] | {"Accept-Language": "de"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "sgid": "unt_bafu-fauna",
        "organization_sgid": "org_bafu",
        "name": "Fauna",
        "name_translations": {
            "de": "Fauna",
            "fr": "Faune",
            "en": "Fauna",
            "it": "Fauna",
            "rm": "Fauna",
        },
    }


def test_get_unit_returns_with_language_from_query_param_even_if_header_set(
    user_headers, unit, client
):
    response = client.get(
        f"/api/v1/organizations/{unit.organization.sgid}/units/{unit.sgid}?lang=fr",
        headers=user_headers["superuser"] | {"Accept-Language": "de"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "sgid": "unt_bafu-fauna",
        "organization_sgid": "org_bafu",
        "name": "Faune",
        "name_translations": {
            "de": "Fauna",
            "fr": "Faune",
            "en": "Fauna",
            "it": "Fauna",
            "rm": "Fauna",
        },
    }


def test_get_unit_returns_with_default_language_if_header_empty(user_headers, unit, client):
    response = client.get(
        f"/api/v1/organizations/{unit.organization.sgid}/units/{unit.sgid}",
        headers=user_headers["superuser"] | {"Accept-Language": ""},
    )

    assert response.status_code == 200
    assert response.json() == {
        "sgid": "unt_bafu-fauna",
        "organization_sgid": "org_bafu",
        "name": "Fauna",
        "name_translations": {
            "de": "Fauna",
            "fr": "Faune",
            "en": "Fauna",
            "it": "Fauna",
            "rm": "Fauna",
        },
    }


def test_get_unit_returns_with_first_known_language_from_header(user_headers, unit, client):
    response = client.get(
        f"/api/v1/organizations/{unit.organization.sgid}/units/{unit.sgid}",
        headers=user_headers["superuser"] | {"Accept-Language": "cn, *, de-DE, en"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "sgid": "unt_bafu-fauna",
        "organization_sgid": "org_bafu",
        "name": "Fauna",
        "name_translations": {
            "de": "Fauna",
            "fr": "Faune",
            "en": "Fauna",
            "it": "Fauna",
            "rm": "Fauna",
        },
    }


def test_get_unit_returns_with_first_known_language_from_header_ignoring_qfactor(
    user_headers, unit, client
):
    response = client.get(
        f"/api/v1/organizations/{unit.organization.sgid}/units/{unit.sgid}",
        headers=user_headers["superuser"] | {"Accept-Language": "fr;q=0.9, de;q=0.8"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "sgid": "unt_bafu-fauna",
        "organization_sgid": "org_bafu",
        "name": "Faune",
        "name_translations": {
            "de": "Fauna",
            "fr": "Faune",
            "en": "Fauna",
            "it": "Fauna",
            "rm": "Fauna",
        },
    }


def test_get_units_returns_single_with_given_language(user_headers, unit, client):
    response = client.get(
        f"/api/v1/organizations/{unit.organization.sgid}/units?lang=fr",
        headers=user_headers["superuser"],
    )

    assert response.status_code == 200
    assert response.json() == {
        "items": [
            {
                "sgid": "unt_bafu-default",
                "organization_sgid": "org_bafu",
                "name": "Default",
                "name_translations": {
                    "de": "Default",
                    "fr": "Default",
                    "en": "Default",
                    "it": "Default",
                    "rm": "Default",
                },
            },
            {
                "sgid": "unt_bafu-fauna",
                "organization_sgid": "org_bafu",
                "name": "Faune",
                "name_translations": {
                    "de": "Fauna",
                    "fr": "Faune",
                    "en": "Fauna",
                    "it": "Fauna",
                    "rm": "Fauna",
                },
            },
        ],
    }


def test_get_units_skips_translations_that_are_not_available(user_headers, unit, client):
    unit = Unit.objects.last()
    unit.name_it = None
    unit.name_rm = None
    unit.save()

    response = client.get(
        f"/api/v1/organizations/{unit.organization.sgid}/units",
        headers=user_headers["superuser"],
    )

    assert response.status_code == 200
    assert response.json() == {
        "items": [
            {
                "sgid": "unt_bafu-default",
                "organization_sgid": "org_bafu",
                "name": "Default",
                "name_translations": {
                    "de": "Default",
                    "fr": "Default",
                    "en": "Default",
                    "it": "Default",
                    "rm": "Default",
                },
            },
            {
                "sgid": "unt_bafu-fauna",
                "organization_sgid": "org_bafu",
                "name": "Fauna",
                "name_translations": {
                    "de": "Fauna",
                    "fr": "Faune",
                    "en": "Fauna",
                },
            },
        ],
    }


def test_get_units_returns_with_language_from_header(user_headers, unit, client):
    response = client.get(
        f"/api/v1/organizations/{unit.organization.sgid}/units",
        headers=user_headers["superuser"] | {"Accept-Language": "de"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "items": [
            {
                "sgid": "unt_bafu-default",
                "organization_sgid": "org_bafu",
                "name": "Default",
                "name_translations": {
                    "de": "Default",
                    "fr": "Default",
                    "en": "Default",
                    "it": "Default",
                    "rm": "Default",
                },
            },
            {
                "sgid": "unt_bafu-fauna",
                "organization_sgid": "org_bafu",
                "name": "Fauna",
                "name_translations": {
                    "de": "Fauna",
                    "fr": "Faune",
                    "en": "Fauna",
                    "it": "Fauna",
                    "rm": "Fauna",
                },
            },
        ],
    }


# ==========  POST  ==========


@patch("utils.auth._get_vp_client")
@patch("organization.models.Client")
@pytest.mark.parametrize(("username", "status_code"), [("anonymous", 401), ("user", 403)])
def test_create_unit_unauthorized(
    boto_client, vp_client, status_code, username, user_headers, client, organization
):
    vp_client.return_value.is_authorized.return_value = False
    data = {
        "name_translations": {
            "de": "Fauna",
            "fr": "Faune",
            "en": "Fauna",
            "it": "Fauna",
            "rm": "Fauna",
        },
    }
    response = client.post(
        "/api/v1/organizations/org_bafu/units",
        content_type="application/json",
        headers=user_headers[username],
        data=data,
    )

    assert response.status_code == status_code


@patch("organization.models.Client")
@patch("organization.models.VPClient")
@pytest.mark.parametrize("username", ["superuser", "organization_admin"])
def test_create_unit_creates_unit_as_expected(
    vp_client, boto_client, username, user_headers, client, organization
):
    vp_client.return_value.create_dataset_admin_policy.return_value = "mock-admin-policy-id"
    vp_client.return_value.create_dataset_contributor_policy.return_value = (
        "mock-contributor-policy-id"
    )
    data = {
        "name_translations": {
            "de": "Fauna",
            "fr": "Faune",
            "en": "Fauna",
            "it": "Fauna",
            "rm": "Fauna",
        },
    }
    response = client.post(
        "/api/v1/organizations/org_bafu/units",
        content_type="application/json",
        headers=user_headers[username],
        data=data,
    )

    assert response.status_code == 201
    body = response.json()
    sgid = body.pop("sgid")
    assert sgid.startswith("unt_bafu-")
    assert body == {
        "organization_sgid": "org_bafu",
        "name": "Fauna",
        "name_translations": {
            "de": "Fauna",
            "fr": "Faune",
            "en": "Fauna",
            "it": "Fauna",
            "rm": "Fauna",
        },
    }
    actual = Unit.objects.last()
    assert actual.sgid.startswith("unt_bafu-")
    assert actual.organization.sgid == "org_bafu"
    assert actual.name_de == data["name_translations"]["de"]
    assert actual.name_fr == data["name_translations"]["fr"]
    assert actual.name_en == data["name_translations"]["en"]
    assert actual.name_it == data["name_translations"]["it"]
    assert actual.name_rm == data["name_translations"]["rm"]


# ==========  PUT  ==========


@patch("utils.auth._get_vp_client")
@pytest.mark.parametrize(("username", "status_code"), [("anonymous", 401), ("user", 403)])
def test_update_unit_unauthorized(vp_client, username, status_code, user_headers, client, unit):
    vp_client.return_value.is_authorized.return_value = False
    data = {
        "name_translations": {
            "de": "Name DE",
            "fr": "Name FR",
            "en": "Name EN",
            "it": "Name IT",
            "rm": "Name RM",
        },
    }
    response = client.put(
        f"/api/v1/organizations/{unit.organization.sgid}/units/{unit.sgid}",
        content_type="application/json",
        headers=user_headers[username],
        data=data,
    )
    assert response.status_code == status_code


@pytest.mark.parametrize("username", ["superuser", "organization_admin"])
def test_update_unit_updates_unit_as_expected(username, user_headers, client, unit):
    data = {
        "name_translations": {
            "de": "Name DE",
            "fr": "Name FR",
            "en": "Name EN",
            "it": "Name IT",
            "rm": "Name RM",
        },
    }
    response = client.put(
        f"/api/v1/organizations/{unit.organization.sgid}/units/{unit.sgid}",
        content_type="application/json",
        headers=user_headers[username],
        data=data,
    )
    assert response.status_code == 200
    assert response.json() == {
        "sgid": "unt_bafu-fauna",
        "organization_sgid": "org_bafu",
        "name": "Name EN",
        "name_translations": {
            "de": "Name DE",
            "fr": "Name FR",
            "en": "Name EN",
            "it": "Name IT",
            "rm": "Name RM",
        },
    }
    actual = Unit.objects.last()
    assert actual.name_de == data["name_translations"]["de"]
    assert actual.name_fr == data["name_translations"]["fr"]
    assert actual.name_en == data["name_translations"]["en"]
    assert actual.name_it == data["name_translations"]["it"]
    assert actual.name_rm == data["name_translations"]["rm"]


# ==========  DELETE  ==========


@patch("utils.auth._get_vp_client")
@pytest.mark.parametrize(("username", "status_code"), [("anonymous", 401), ("user", 403)])
def test_delete_unit_unauthorized(vp_client, username, status_code, user_headers, client, unit):
    vp_client.return_value.is_authorized.return_value = False
    response = client.delete(
        f"/api/v1/organizations/{unit.organization.sgid}/units/{unit.sgid}",
        headers=user_headers[username],
    )
    assert response.status_code == status_code


@pytest.mark.parametrize("username", ["superuser", "organization_admin"])
def test_delete_unit_deletes_unit_as_expected(username, user_headers, client, unit):
    response = client.delete(
        f"/api/v1/organizations/{unit.organization.sgid}/units/{unit.sgid}",
        headers=user_headers[username],
    )
    assert response.status_code == 204
    assert not Unit.objects.filter(sgid=unit.sgid).exists()
