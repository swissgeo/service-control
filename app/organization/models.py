import logging
from collections.abc import Iterable
from typing import Any, ClassVar

from django.contrib.postgres.fields import ArrayField
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import QuerySet
from django.db.models.base import ModelBase
from django.utils.translation import pgettext_lazy as _
from ninja.errors import ValidationError

from cognito.utils.client import Client, OrganizationGroup, UnitGroup
from config.authorization import VPRole
from legal.models import GeopoliticalEntity
from user.models import MachineUser
from utils.fields import CustomSlugField
from utils.identifier import (
    default_unit_sgid_from_organization_sgid,
    unit_sgid_from_organization_sgid,
)
from utils.model import ExternalIdsManagerMixin, ExternalIdsModelMixin
from verified_permissions.utils.client import Client as VPClient

logger = logging.getLogger(__name__)


ORGANIZATION_SGID_REGEX = r"^org_[a-z0-9]+(-[a-z0-9]+)*$"
UNIT_SGID_REGEX = r"^unt_[a-z0-9]+(-[a-z0-9]+)*$"


class OrganizationManager(ExternalIdsManagerMixin, models.Manager):
    def get_by_natural_key(self, sgid: str) -> Organization:
        return self.get(sgid=sgid)


class Organization(ExternalIdsModelMixin, models.Model):
    _context = "Organization model"

    sgid = models.CharField(
        max_length=128,
        unique=True,
        validators=[RegexValidator(ORGANIZATION_SGID_REGEX)],
    )

    organization_id = CustomSlugField(
        _(_context, "External ID"),
        max_length=100,
        unique=True,
        db_index=True,
        null=True,
        blank=True,
    )

    class DataSource(models.TextChoices):
        BOD_CONTACT_ORGANIZATION = (
            "bod-contact-organization",
            _("Organization DataSource", "BOD (contactorganization)"),
        )
        USER_INPUT = "user-input", _("Organization DataSource", "User Input (Admin UI/API)")
        GEODIENSTE = "geodienste", _("Organization DataSource", "geodienste.ch")

    data_source = models.CharField(
        _(_context, "Data Source"),
        choices=DataSource.choices,
        default=DataSource.USER_INPUT,
        max_length=255,
    )

    external_ids = models.JSONField(
        default=list,
        blank=True,
        verbose_name=_(_context, "External IDs"),
        help_text=_(_context, "List of external IDs with their source"),
    )

    geopolitical_entity = models.ForeignKey(
        GeopoliticalEntity,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )

    created = models.DateTimeField(_(_context, "Created"), auto_now_add=True)
    updated = models.DateTimeField(_(_context, "Updated"), auto_now=True)

    name_de = models.CharField(_(_context, "Name (German)"))
    name_fr = models.CharField(_(_context, "Name (French)"))
    name_en = models.CharField(_(_context, "Name (English)"))
    name_it = models.CharField(_(_context, "Name (Italian)"), null=True, blank=True)
    name_rm = models.CharField(_(_context, "Name (Romansh)"), null=True, blank=True)

    abbreviation_de = models.CharField(_(_context, "Abbreviation (German)"))
    abbreviation_fr = models.CharField(_(_context, "Abbreviation (French)"))
    abbreviation_en = models.CharField(_(_context, "Abbreviation (English)"))
    abbreviation_it = models.CharField(_(_context, "Abbreviation (Italian)"), null=True, blank=True)
    abbreviation_rm = models.CharField(_(_context, "Abbreviation (Romansh)"), null=True, blank=True)

    vp_org_admin_policy_id = models.CharField(
        _(_context, f"Verified Permissions Policy ID for {VPRole.ORG_ADMIN.value}"),
        max_length=100,
        null=True,
        blank=True,
    )

    objects = OrganizationManager()

    class Meta:
        constraints = (
            models.CheckConstraint(
                condition=models.Q(sgid__regex=ORGANIZATION_SGID_REGEX),
                name="organization_sgid_format",
            ),
        )

    def __str__(self) -> str:
        return str(self.sgid)

    def save(
        self,
        *args: Any,  # noqa: ARG002 unused arguments
        force_insert: bool | tuple[ModelBase, ...] = False,
        force_update: bool = False,
        using: str | None = None,
        update_fields: Iterable[str] | None = None,
    ) -> None:
        """Validates the model before writing it to the database and create in cognito."""

        self.full_clean()
        is_new = self._state.adding
        cognito_client = Client()
        vp_client = VPClient()
        if is_new:
            user_group = OrganizationGroup(self.sgid)
            if not cognito_client.create_group(user_group):
                logger.warning(
                    "cognito user group '%s' already exists, not created",
                    user_group.name,
                )
            policy_id = vp_client.create_org_admin_policy(user_group)
            self.vp_org_admin_policy_id = policy_id
        else:
            existing_org_sgid = Organization.objects.get(pk=self.pk).sgid
            if self.sgid != existing_org_sgid:
                raise ValidationError(errors=[{"sgid": "cannot be updated"}])
        super().save(
            force_insert=force_insert,
            force_update=force_update,
            using=using,
            update_fields=update_fields,
        )
        if is_new:
            # Create initial unit for the organization
            Unit.objects.create(
                organization=self,
                unit_id=Unit.DEFAULT_UNIT_ID,  # still needed by harvesting
                sgid=default_unit_sgid_from_organization_sgid(self.sgid),
                name_de="Default",
                name_fr="Default",
                name_en="Default",
                name_it="Default",
                name_rm="Default",
            )

    def delete(
        self,
        using: str | None = None,
        keep_parents: bool = False,
    ) -> tuple[int, dict[str, int]]:
        """Deletes from the database and cognito. Also calls delete of the related models which
        also perform some cleanup in cognito."""

        for machine_user in MachineUser.objects.filter(organization=self):
            machine_user.delete()

        for unit in self.unit_set.all():  # ty: ignore[missing-attribute]
            unit.delete()

        result = super().delete(using=using, keep_parents=keep_parents)

        client = Client()
        if not client.delete_group(OrganizationGroup(self.sgid).name):
            logger.warning(
                "cognito user group '%s' not found, not deleted", OrganizationGroup(self.sgid).name
            )

        vp_client = VPClient()
        if self.vp_org_admin_policy_id is not None:
            vp_client.delete_policy(self.vp_org_admin_policy_id)

        return result

    def natural_key(self) -> tuple:
        return (self.sgid,)


class UnitManager(models.Manager):
    def get_queryset(self) -> QuerySet[Unit]:
        return super().get_queryset().select_related("organization")

    def get_by_natural_key(self, sgid: str) -> Unit:
        return self.get(sgid=sgid)


class Unit(models.Model):
    _context = "Organization Unit model"

    DEFAULT_UNIT_ID = "default"

    sgid = models.CharField(
        max_length=128,
        unique=True,
        validators=[RegexValidator(UNIT_SGID_REGEX)],
    )

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE)
    unit_id = CustomSlugField(
        _(_context, "External ID"),
        max_length=100,
        db_index=True,
        null=True,
        blank=True,
    )
    created = models.DateTimeField(_(_context, "Created"), auto_now_add=True)
    updated = models.DateTimeField(_(_context, "Updated"), auto_now=True)

    name_de = models.CharField(_(_context, "Name (German)"))
    name_fr = models.CharField(_(_context, "Name (French)"))
    name_en = models.CharField(_(_context, "Name (English)"))
    name_it = models.CharField(_(_context, "Name (Italian)"), null=True, blank=True)
    name_rm = models.CharField(_(_context, "Name (Romansh)"), null=True, blank=True)

    vp_dataset_admin_policy_id = models.CharField(
        _(_context, f"Verified Permissions Policy ID for {VPRole.DATASET_ADMIN.value}"),
        max_length=100,
        null=True,
        blank=True,
    )
    vp_dataset_contributor_policy_id = models.CharField(
        _(_context, f"Verified Permissions Policy ID for {VPRole.DATASET_CONTRIBUTOR.value}"),
        max_length=100,
        null=True,
        blank=True,
    )

    objects = UnitManager()

    class Meta:
        constraints: ClassVar = [
            models.UniqueConstraint(
                fields=["organization", "unit_id"],
                name="unique_unit_id_per_org",
                violation_error_code="unique",
                violation_error_message="Unit with this External ID already exists.",
            ),
            models.CheckConstraint(
                condition=models.Q(sgid__regex=UNIT_SGID_REGEX),
                name="unit_sgid_format",
            ),
        ]

    def __str__(self) -> str:
        return str(self.sgid)

    def save(
        self,
        *args: Any,  # noqa: ARG002 unused arguments
        force_insert: bool | tuple[ModelBase, ...] = False,
        force_update: bool = False,
        using: str | None = None,
        update_fields: Iterable[str] | None = None,
    ) -> None:
        """Validates the model before writing it to the database and create in cognito."""
        if self._state.adding and not self.sgid:
            # Required before full_clean()
            self.sgid = self._generate_sgid()
        self.full_clean()
        client = Client()
        vp_client = VPClient()
        if self._state.adding:
            user_group = UnitGroup(self.sgid)
            if not client.create_group(user_group):
                logger.warning(
                    "cognito user group '%s' already exists, not created",
                    user_group.name,
                )
            self.vp_dataset_admin_policy_id = vp_client.create_dataset_admin_policy(user_group)
            self.vp_dataset_contributor_policy_id = vp_client.create_dataset_contributor_policy(
                user_group
            )
        else:
            existing_sgid = Unit.objects.get(pk=self.pk).sgid
            if self.sgid != existing_sgid:
                raise ValidationError(errors=[{"sgid": "cannot be updated"}])
        super().save(
            force_insert=force_insert,
            force_update=force_update,
            using=using,
            update_fields=update_fields,
        )

    def delete(
        self,
        using: str | None = None,
        keep_parents: bool = False,
    ) -> tuple[int, dict[str, int]]:
        """Deletes from the database and cognito."""
        client = Client()
        result = super().delete(using=using, keep_parents=keep_parents)
        if not client.delete_group(UnitGroup(self.sgid).name):
            logger.warning(
                "cognito user group '%s' not found, not deleted", UnitGroup(self.sgid).name
            )

        vp_client = VPClient()
        if self.vp_dataset_admin_policy_id is not None:
            vp_client.delete_policy(self.vp_dataset_admin_policy_id)
        if self.vp_dataset_contributor_policy_id is not None:
            vp_client.delete_policy(self.vp_dataset_contributor_policy_id)

        return result

    def natural_key(self) -> tuple:
        return (self.sgid,)

    def _generate_sgid(self) -> str:
        # try a maximum of 10 times to generate a random sgid.
        for _attempt in range(10):
            sgid = unit_sgid_from_organization_sgid(self.organization.sgid)
            if not Unit.objects.filter(sgid=sgid).exists():
                return sgid
        raise ValueError("Could not generate unique sgid for unit")


class ContactManager(ExternalIdsManagerMixin, models.Manager):
    def get_queryset(self) -> QuerySet[Contact]:
        return super().get_queryset().select_related("organization")

    def get_by_natural_key(self, organization_sgid: str, name_de: str | None) -> Contact:
        return self.get(organization__sgid=organization_sgid, name_de=name_de)


class Contact(ExternalIdsModelMixin, models.Model):
    """Contact point of an organization.

    See eCH-0271 CI_Contact.
    """

    _context = "Organization Contact model"

    class DataSource(models.TextChoices):
        GEOCAT = (
            "geocat",
            _("Contact DataSource", "Geocat"),
        )
        USER_INPUT = "user-input", _("Contact DataSource", "User Input (Admin UI/API)")
        GEODIENSTE = "geodienste", _("Contact DataSource", "geodienste.ch")

    data_source = models.CharField(
        _(_context, "Data Source"),
        choices=DataSource.choices,
        default=DataSource.USER_INPUT,
        max_length=255,
    )

    external_ids = models.JSONField(
        default=list,
        blank=True,
        verbose_name=_(_context, "External IDs"),
        help_text=_(_context, "List of external IDs with their source"),
    )

    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
    )

    created = models.DateTimeField(_(_context, "Created"), auto_now_add=True)
    updated = models.DateTimeField(_(_context, "Updated"), auto_now=True)

    name_de = models.CharField(_(_context, "Name (German)"), null=True, blank=True)
    name_fr = models.CharField(_(_context, "Name (French)"), null=True, blank=True)
    name_en = models.CharField(_(_context, "Name (English)"), null=True, blank=True)
    name_it = models.CharField(_(_context, "Name (Italian)"), null=True, blank=True)
    name_rm = models.CharField(_(_context, "Name (Romansh)"), null=True, blank=True)

    emails = ArrayField(
        models.EmailField(),
        default=list,
        null=True,
        blank=True,
        verbose_name=_(_context, "Emails"),
    )
    phone = models.CharField(_(_context, "Phone"), null=True, blank=True)

    address_administrative_area = models.CharField(
        _(_context, "Address: Administrative Area"), null=True, blank=True
    )
    address_delivery_point = models.CharField(
        _(_context, "Address: Delivery Point"), null=True, blank=True
    )
    address_postal_code = models.CharField(
        _(_context, "Address: Postal Code"), null=True, blank=True
    )
    address_city = models.CharField(_(_context, "Address: City"), null=True, blank=True)
    address_country = models.CharField(
        _(_context, "Address: Country"), max_length=2, null=True, blank=True
    )

    url_de = models.URLField(
        _(_context, "URL (German)"),
        max_length=500,
        blank=True,
        null=True,
    )
    url_fr = models.URLField(
        _(_context, "URL (French)"),
        max_length=500,
        blank=True,
        null=True,
    )
    url_en = models.URLField(
        _(_context, "URL (English)"),
        max_length=500,
        blank=True,
        null=True,
    )
    url_it = models.URLField(
        _(_context, "URL (Italian)"),
        max_length=500,
        blank=True,
        null=True,
    )
    url_rm = models.URLField(
        _(_context, "URL (Romansh)"),
        max_length=500,
        blank=True,
        null=True,
    )

    legacy_contact = models.TextField(
        _(_context, "Free Text Contact (Legacy)"), null=True, blank=True
    )

    objects = ContactManager()

    class Meta:
        ordering = ("organization__organization_id", "name_en")

    def __str__(self) -> str:
        return f"{self.organization} ({self.name_en or self.name_de or self.name_fr})"

    def natural_key(self) -> tuple:
        # Note that this currently doesn't necessarily produce a unique value!
        # Validation rules for Contacts (e.g. which fields are necessary) along
        # with defining unique identifiers need refinement!
        return (*self.organization.natural_key(), self.name_de)

    natural_key.dependencies = ["organization.organization"]  # noqa: RUF012, RUF100  # ty:ignore[missing-attribute]


class AttributionManager(ExternalIdsManagerMixin, models.Manager):
    def get_by_natural_key(self, attribution_id: str) -> Attribution:
        return self.get(attribution_id=attribution_id)


class Attribution(ExternalIdsModelMixin, models.Model):
    _context = "Attribution model"

    class DataSource(models.TextChoices):
        BOD_CONTACT_ORGANIZATION = (
            "bod-contact-organization",
            _("Organization DataSource", "BOD (contactorganization)"),
        )
        USER_INPUT = "user-input", _("Organization DataSource", "User Input (Admin UI/API)")
        GEODIENSTE = "geodienste", _("Organization DataSource", "geodienste.ch")

    data_source = models.CharField(
        _(_context, "Data Source"),
        choices=DataSource.choices,
        default=DataSource.USER_INPUT,
        max_length=255,
    )

    external_ids = models.JSONField(
        default=list,
        blank=True,
        verbose_name=_(_context, "External IDs"),
        help_text=_(_context, "List of external IDs with their source"),
    )

    attribution_id = CustomSlugField(
        _(_context, "External ID"), max_length=100, unique=True, db_index=True
    )
    created = models.DateTimeField(_(_context, "Created"), auto_now_add=True)
    updated = models.DateTimeField(_(_context, "Updated"), auto_now=True)

    abbreviation_de = models.CharField(_(_context, "Abbreviation (German)"))
    abbreviation_fr = models.CharField(_(_context, "Abbreviation (French)"))
    abbreviation_en = models.CharField(_(_context, "Abbreviation (English)"))
    abbreviation_it = models.CharField(_(_context, "Abbreviation (Italian)"), null=True, blank=True)
    abbreviation_rm = models.CharField(_(_context, "Abbreviation (Romansh)"), null=True, blank=True)

    name_de = models.CharField(_(_context, "Name (German)"))
    name_fr = models.CharField(_(_context, "Name (French)"))
    name_en = models.CharField(_(_context, "Name (English)"))
    name_it = models.CharField(_(_context, "Name (Italian)"), null=True, blank=True)
    name_rm = models.CharField(_(_context, "Name (Romansh)"), null=True, blank=True)

    url_de = models.URLField(
        _(_context, "URL (German)"),
        max_length=500,
        blank=True,
        null=True,
    )
    url_fr = models.URLField(
        _(_context, "URL (French)"),
        max_length=500,
        blank=True,
        null=True,
    )
    url_en = models.URLField(
        _(_context, "URL (English)"),
        max_length=500,
        blank=True,
        null=True,
    )
    url_it = models.URLField(
        _(_context, "URL (Italian)"),
        max_length=500,
        blank=True,
        null=True,
    )
    url_rm = models.URLField(
        _(_context, "URL (Romansh)"),
        max_length=500,
        blank=True,
        null=True,
    )

    organization = models.ForeignKey("organization.Organization", on_delete=models.CASCADE)

    objects = AttributionManager()

    def __str__(self) -> str:
        return str(self.attribution_id)

    def natural_key(self) -> tuple:
        return (self.attribution_id,)
