from typing import Any

from django.core.management.base import CommandParser

from cognito.utils.client import Client as CognitoClient
from cognito.utils.client import CognitoUserGroup, OrganizationGroup, UnitGroup
from organization.models import Organization, Unit
from user.models import HumanUser, MachineUser
from utils.command import CustomBaseCommand
from verified_permissions.utils.client import Client as VPClient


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
        new_policy_id = self.vp.create_org_admin_policy(OrganizationGroup(org.sgid))
        # Update without using the model save()
        Organization.objects.filter(pk=org.pk).update(vp_org_admin_policy_id=new_policy_id)
        if org.vp_org_admin_policy_id is not None:
            self.vp.delete_policy(org.vp_org_admin_policy_id)

        # Migrate machine user policies
        for machine_user in MachineUser.objects.filter(organization=org):
            new_id = self.vp.create_machine_user_policy(machine_user.sub, org.sgid)
            MachineUser.objects.filter(pk=machine_user.pk).update(vp_machine_user_policy_id=new_id)
            if machine_user.vp_machine_user_policy_id is not None:
                self.vp.delete_policy(machine_user.vp_machine_user_policy_id)
            self.print_success(f"{machine_user} migrated")

        # Migrate units
        for unit in org.unit_set.all():  # ty: ignore[missing-attribute]
            new_unit = UnitGroup(resource_id=unit.sgid)
            self._migrate_cognito_unit_group(unit)
            new_dataset_admin_policy_id = self.vp.create_dataset_admin_policy(new_unit)
            # Update without using the model save()
            Unit.objects.filter(pk=unit.pk).update(
                vp_dataset_admin_policy_id=new_dataset_admin_policy_id
            )
            if unit.vp_dataset_admin_policy_id is not None:
                self.vp.delete_policy(unit.vp_dataset_admin_policy_id)
            new_dataset_contributor_policy_id = self.vp.create_dataset_contributor_policy(new_unit)
            # Update without using the model save()
            Unit.objects.filter(pk=unit.pk).update(
                vp_dataset_contributor_policy_id=new_dataset_contributor_policy_id
            )
            if unit.vp_dataset_contributor_policy_id is not None:
                self.vp.delete_policy(unit.vp_dataset_contributor_policy_id)
            self.print_success(f"{unit} migrated")

        self.print_success(f"{org} migrated")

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
