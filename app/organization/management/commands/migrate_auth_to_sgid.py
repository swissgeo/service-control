import re
from collections.abc import Callable
from typing import Any

from botocore.exceptions import ClientError

from django.core.management.base import CommandParser

from cognito.utils.client import Client as CognitoClient
from cognito.utils.client import CognitoUserGroup, OrganizationGroup, UnitGroup
from organization.models import Organization, Unit
from user.models import HumanUser, MachineUser
from utils.command import CustomBaseCommand
from verified_permissions.utils.client import Client as VPClient

# Verified Permissions rejects duplicate template-linked policies with e.g.:
# "An identical template-linked policy with id BbQzTet4JBhAHzbdnory9v already exists ..."
EXISTING_POLICY_RE = re.compile(r"identical template-linked policy with id (\w+) already exists")


class LegacyOrganizationGroup(CognitoUserGroup):
    """
    Old organization cognito groups used the organization_id with a prefix
    """

    prefix = "O_"

    @property
    def name(self) -> str:
        return f"{self.prefix}{self.resource_id}"


class LegacyUnitGroup(CognitoUserGroup):
    """
    Cognito groups that relate to a unit have the prefix "U_", as well as the organization_id as
    part of the identifier to avoid name clashes between units of different organizations.
    """

    prefix = "U_"
    organization_id: str

    def __init__(self, identifier: str, organization_id: str) -> None:
        super().__init__(identifier)
        self.organization_id = organization_id

    @property
    def name(self) -> str:
        return f"{self.prefix}{self.organization_id}_{self.resource_id}"


class Command(CustomBaseCommand):
    help = "Migrate cognito groups and VP policies to use the organization and unit sgid."

    def add_arguments(self, parser: CommandParser) -> None:
        # Call the base class method to get default arguments defined in the base class
        # (mainly 'logger')
        super().add_arguments(parser)

    def handle(self, *args: Any, **options: Any) -> None:  # noqa: ARG002
        """Main entry point of command."""
        self.cognito = CognitoClient()
        self.vp = VPClient()
        orgs = Organization.objects.prefetch_related("unit_set")
        for org in orgs:
            try:
                self._migrate_org(org)
            except Exception as e:  # noqa: BLE001
                self.print_error(f"{org} ({org.sgid}) failed: {e}")

        self.print_success("Migration completed")

    def _migrate_org(self, org: Organization) -> None:
        self._migrate_cognito_org_group(org)

        # Migrate verified permissions
        self._replace_policy(
            lambda: self.vp.create_org_admin_policy(OrganizationGroup(org.sgid)),
            org.vp_org_admin_policy_id,
            # Update without using the model save()
            lambda new_id: Organization.objects.filter(pk=org.pk).update(
                vp_org_admin_policy_id=new_id
            ),
        )

        # Migrate machine user policies
        for machine_user in MachineUser.objects.filter(organization=org):
            self._replace_policy(
                lambda mu=machine_user: self.vp.create_machine_user_policy(mu.sub, org.sgid),
                machine_user.vp_machine_user_policy_id,
                lambda new_id, mu=machine_user: MachineUser.objects.filter(pk=mu.pk).update(
                    vp_machine_user_policy_id=new_id
                ),
            )
            self.print_success(f"{machine_user} migrated")

        # Migrate units
        for unit in org.unit_set.all():  # ty: ignore[missing-attribute]
            new_unit = UnitGroup(resource_id=unit.sgid)
            self._migrate_cognito_unit_group(unit)
            self._replace_policy(
                lambda g=new_unit: self.vp.create_dataset_admin_policy(g),
                unit.vp_dataset_admin_policy_id,
                # Update without using the model save()
                lambda new_id, u=unit: Unit.objects.filter(pk=u.pk).update(
                    vp_dataset_admin_policy_id=new_id
                ),
            )
            self._replace_policy(
                lambda g=new_unit: self.vp.create_dataset_contributor_policy(g),
                unit.vp_dataset_contributor_policy_id,
                # Update without using the model save()
                lambda new_id, u=unit: Unit.objects.filter(pk=u.pk).update(
                    vp_dataset_contributor_policy_id=new_id
                ),
            )
            self.print_success(f"{unit} migrated")

        self.print_success(f"{org} migrated")

    def _replace_policy(
        self,
        create: Callable[[], str],
        old_policy_id: str | None,
        save: Callable[[str], Any],
    ) -> None:
        """Create the new policy, store its id and delete the old policy.

        Safe to re-run: if an identical template-linked policy already exists (e.g. created by a
        previous, interrupted run), its id is reused instead of failing.
        """
        try:
            new_policy_id = create()
        except ClientError as e:
            match = EXISTING_POLICY_RE.search(str(e))
            if e.response.get("Error", {}).get("Code") != "ValidationException" or not match:
                raise
            new_policy_id = match.group(1)
        save(new_policy_id)
        if old_policy_id is not None and old_policy_id != new_policy_id:
            self.vp.delete_policy(old_policy_id)

    def _migrate_cognito_org_group(self, org: Organization) -> None:
        old_group = LegacyOrganizationGroup(org.organization_id)
        new_group = OrganizationGroup(org.sgid)  # No longer need group prefix "O_"
        self.cognito.create_group(new_group)
        # get old group members
        members = HumanUser.objects.filter(organization=org, cognito_username__isnull=False)
        for member in members:
            self.cognito.add_user_to_group(member.cognito_username, new_group)
        # Delete has a "bug" in that it accepts the group name and not a CognitoUserGroup object
        self.cognito.delete_group(old_group.name)

    def _migrate_cognito_unit_group(self, unit: Unit) -> None:
        old_group = LegacyUnitGroup(unit.unit_id, unit.organization.organization_id)
        new_group = UnitGroup(resource_id=unit.sgid)
        self.cognito.create_group(new_group)
        # get old group members
        members = HumanUser.objects.filter(unit=unit, cognito_username__isnull=False)
        for member in members:
            self.cognito.add_user_to_group(member.cognito_username, new_group)
        # Delete has a "bug" in that it accepts the group name and not a CognitoUserGroup object
        self.cognito.delete_group(old_group.name)
