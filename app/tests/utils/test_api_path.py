from django.http import HttpRequest

from utils import api_path


def test_parameter_vp_entity():
    request = HttpRequest()
    request.resolver_match = type(
        "ResolverMatch", (), {"kwargs": {"organization_sgid": "org_123"}}
    )()

    result = api_path.Organization.vp_entity(request, "test_namespace")

    assert result == {
        "entityType": "test_namespace::Organization",
        "entityId": "org_123",
    }

    request.resolver_match = type(
        "ResolverMatch", (), {"kwargs": {"organization_sgid": "org123", "unit_sgid": "unt_123"}}
    )()

    result = api_path.Unit.vp_entity(request, "test_namespace")

    assert result == {
        "entityType": "test_namespace::Unit",
        "entityId": "unt_123",
    }

    request.resolver_match = type(
        "ResolverMatch",
        (),
        {"kwargs": {"organization_sgid": "org_123", "machine_user_id": "machine123"}},
    )()

    result = api_path.Machine_user.vp_entity(request, "test_namespace")

    assert result == {
        "entityType": "test_namespace::MachineUser",
        "entityId": "machine123",
    }


def test_parameter_vp_entity_with_parents():
    request = HttpRequest()
    request.resolver_match = type(
        "ResolverMatch", (), {"kwargs": {"organization_sgid": "org_123"}}
    )()

    result = api_path.Organization.vp_entity_with_parents(request, "test_namespace")

    assert result == {
        "identifier": {
            "entityType": "test_namespace::Organization",
            "entityId": "org_123",
        },
        "parents": [],
    }

    request.resolver_match = type(
        "ResolverMatch", (), {"kwargs": {"organization_sgid": "org_123", "unit_sgid": "unt_123"}}
    )()

    result = api_path.Unit.vp_entity_with_parents(request, "test_namespace")

    assert result == {
        "identifier": {
            "entityType": "test_namespace::Unit",
            "entityId": "unt_123",
        },
        "parents": [
            {
                "entityType": "test_namespace::Organization",
                "entityId": "org_123",
            }
        ],
    }
