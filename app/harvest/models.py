from typing import TypeVar

from django.db import models
from django.utils.translation import pgettext_lazy as _

from dataset.models import Dataset, DatasetToContact, DatasetToUnit
from organization.models import Contact, Organization, Unit

T = TypeVar("T")
M = TypeVar("M")


class PrefixLookupTable[T, M]:
    def __init__(self, mapping: dict[str, tuple[T, M]]) -> None:
        self.table = dict(sorted(mapping.items(), key=lambda x: len(x[0]), reverse=True))

    def match(self, value: str) -> tuple[T, M] | tuple[None, None]:
        for prefix, (obj, mapping) in self.table.items():
            if value.startswith(prefix):
                refresh_from_db = getattr(obj, "refresh_from_db", None)
                if callable(refresh_from_db):
                    refresh_from_db()
                return (obj, mapping)
        return None, None


class OrganizationMappingManager(models.Manager):
    def get_by_natural_key(
        self, provider_id_prefix: str, organization_id: str
    ) -> OrganizationMapping:
        return self.get(
            provider_id_prefix=provider_id_prefix,
            organization_id=organization_id,
        )


class OrganizationMapping(models.Model):
    """Mapping used to map providers/organization during import of harvested organizations."""

    _context = "OrganizationMapping Model"

    provider_id_prefix = models.CharField(
        _(_context, "Prefix"),
        max_length=100,
        help_text=_(
            _context,
            "<br>".join(  # noqa:FLY002
                (
                    "Prefix used for matching:",
                    "- Provider ID during import of organizations from harvest table/BOD",
                    "- Canton/Broker during import of geodienste organizations, contacts, datasets",
                )
            ),
        ),
    )
    organization_id = models.CharField(
        _(_context, "Organization ID"),
        max_length=100,
        help_text=_(_context, "The ID of the organization in this database"),
    )
    update = models.BooleanField(
        _(_context, "Update"),
        default=False,
        help_text=_(_context, "Whetever the matching entry should update the organization"),
    )
    description = models.TextField(_(_context, "Description"), null=True, blank=True)

    objects = OrganizationMappingManager()

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=["provider_id_prefix", "organization_id"],
                name="unique_organizationmapping_prefix_org",
            ),
        )

    def __str__(self) -> str:
        return f"{self.provider_id_prefix} -> {self.organization_id}"

    def natural_key(self) -> tuple[str, str]:
        return (self.provider_id_prefix, self.organization_id)

    @classmethod
    def table(cls) -> PrefixLookupTable[Organization, OrganizationMapping]:
        """Constructs a lookup table of prefixes and organizations, sorted by most specific
        (i.e. longest) prefixes first.

        """
        return PrefixLookupTable(
            {
                mapping.provider_id_prefix: (organization, mapping)
                for mapping in OrganizationMapping.objects.all()
                if (
                    organization := Organization.objects.filter(
                        organization_id=mapping.organization_id,
                    ).first()
                )
            }
        )


class DatasetMappingManager(models.Manager):
    def get_by_natural_key(self, dataset_id_prefix: str, dataset_sgid: str) -> DatasetMapping:
        return self.get(
            dataset_id_prefix=dataset_id_prefix,
            dataset_sgid=dataset_sgid,
        )


class DatasetMapping(models.Model):
    """Mapping used to map datasets during import of harvested datasets and STAC sync."""

    _context = "DatasetMapping Model"

    dataset_id_prefix = models.CharField(
        _(_context, "Prefix"),
        max_length=100,
        help_text=_(
            _context,
            "<br>".join(  # noqa:FLY002
                (
                    "Prefix used for matching:",
                    "- Dataset ID during import of datasets from harvest table/BOD (if enabled)",
                    "- Layer ID during import of distributions from harvest table/BOD (if enabled)",
                    (
                        "- STAC Collection ID during syncing distributions from capabilities "
                        "(if enabled)"
                    ),
                    "- Base topic during import of datasets from geodienste",
                )
            ),
        ),
    )
    dataset_sgid = models.CharField(
        _(_context, "Dataset SGID"),
        max_length=128,
        help_text=_(_context, "The SGID of the dataset in this database"),
    )
    enabled_for_bod_dataset = models.BooleanField(
        _(_context, "Datasets"),
        default=True,
        help_text=_(
            _context,
            (
                "Whetever the matching entry should be used while importing datasets from "
                "harvest tables/BOD"
            ),
        ),
    )
    enabled_for_bod_distribution = models.BooleanField(
        _(_context, "Distributions (BOD)"),
        default=True,
        help_text=_(
            _context,
            (
                "Whetever the matching entry should be used while importing distributions from "
                "harvest tables/BOD"
            ),
        ),
    )
    enabled_for_stac_distribution = models.BooleanField(
        _(_context, "Distributions (STAC)"),
        default=True,
        help_text=_(
            _context,
            "Whetever the matching entry should be used while importing distributions from STAC",
        ),
    )
    update = models.BooleanField(
        _(_context, "Update"),
        default=False,
        help_text=_(
            _context, "Whetever the matching entry should update the dataset or distribution"
        ),
    )
    description = models.TextField(_(_context, "Description"), null=True, blank=True)

    objects = DatasetMappingManager()

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=["dataset_id_prefix", "dataset_sgid"],
                name="unique_datasetmapping_prefix_ds",
            ),
        )

    def __str__(self) -> str:
        return f"{self.dataset_id_prefix} -> {self.dataset_sgid}"

    def natural_key(self) -> tuple[str, str]:
        return (self.dataset_id_prefix, self.dataset_sgid)

    @classmethod
    def table(cls) -> PrefixLookupTable[Dataset, DatasetMapping]:
        """Constructs a lookup table of prefixes and datasets, sorted by most specific
        (i.e. longest) prefixes first.

        """
        return PrefixLookupTable(
            {
                mapping.dataset_id_prefix: (dataset, mapping)
                for mapping in DatasetMapping.objects.all()
                if (
                    dataset := Dataset.objects.filter(
                        sgid=mapping.dataset_sgid,
                    ).first()
                )
            }
        )


class DatasetToUnitMappingManager(models.Manager):
    def get_by_natural_key(
        self, dataset_id_prefix: str, organization_id: str, unit_id: str, role: str
    ) -> DatasetToUnitMapping:
        return self.get(
            dataset_id_prefix=dataset_id_prefix,
            organization_id=organization_id,
            unit_id=unit_id,
            role=role,
        )


class DatasetToUnitMapping(models.Model):
    """Mapping used to map datasets to organization units during import of harvested datasets."""

    _context = "DatasetToUnitMapping Model"

    dataset_id_prefix = models.CharField(
        _(_context, "Prefix"),
        max_length=100,
        help_text=_(
            _context,
            "<br>".join(  # noqa:FLY002
                (
                    "Prefix used for matching:",
                    "- Dataset ID during import of dataset units from harvest/BOD",
                    "- Dataset ID during import of dataset units from geodienste",
                )
            ),
        ),
    )
    organization_id = models.CharField(
        _(_context, "Organization ID"),
        max_length=100,
        help_text=_(_context, "The ID of the organization in this database"),
    )
    unit_id = models.CharField(
        _(_context, "Unit ID"),
        default=Unit.DEFAULT_UNIT_ID,
        max_length=100,
        help_text=_(_context, "The ID of the organization unit in this database"),
    )
    role = models.CharField(
        max_length=100,
        choices=DatasetToUnit.Role.choices,
        default=DatasetToUnit.Role.OWNER,
        help_text=_(
            _context,
            "Role used for matching during import of datasets from harvest",
        ),
    )
    description = models.TextField(_(_context, "Description"), null=True, blank=True)

    objects = DatasetToUnitMappingManager()

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=["dataset_id_prefix", "organization_id", "unit_id", "role"],
                name="unique_datasettounitmapping",
            ),
        )

    def __str__(self) -> str:
        return f"{self.dataset_id_prefix}-{self.role} -> {self.organization_id}: {self.unit_id}"

    def natural_key(self) -> tuple[str, str, str, str]:
        return (self.dataset_id_prefix, self.organization_id, self.unit_id, self.role)

    @classmethod
    def table(cls) -> dict[str, PrefixLookupTable[Unit, DatasetToUnitMapping]]:
        """Constructs a lookup table of prefixes and units by role, sorted by most specific
        (i.e. longest) prefixes first.

        """
        mappings = {}
        for mapping in DatasetToUnitMapping.objects.all():
            if unit := Unit.objects.filter(
                unit_id=mapping.unit_id,
                organization__organization_id=mapping.organization_id,
            ).first():
                mappings.setdefault(mapping.role, {})
                mappings[mapping.role][mapping.dataset_id_prefix] = (unit, mapping)

        return {role: PrefixLookupTable(mapping) for role, mapping in mappings.items()}


class DatasetToContactMappingManager(models.Manager):
    def get_by_natural_key(
        self, dataset_id_prefix: str, role: str, organization_id: str, contact_name_en: str
    ) -> DatasetToContactMapping:
        return self.get(
            dataset_id_prefix=dataset_id_prefix,
            role=role,
            organization_id=organization_id,
            contact_name_en=contact_name_en,
        )


class DatasetToContactMapping(models.Model):
    """Mapping used to map datasets by role to contacts during import of harvested contacts."""

    _context = "DatasetToContactMapping Model"

    dataset_id_prefix = models.CharField(
        _(_context, "Dataset ID Prefix"),
        max_length=100,
        help_text=_(
            _context,
            "<br>".join(  # noqa:FLY002
                (
                    "Prefix used for matching:",
                    "- Dataset ID during import of dataset contacts from harvest/geocat",
                    "- Dataset ID during import of dataset contacts from geodienste",
                )
            ),
        ),
    )
    role = models.CharField(
        max_length=100,
        choices=DatasetToContact.Role.choices,
        help_text=_(
            _context,
            "Role used for matching during import of datasets from harvest/geocat",
        ),
    )
    organization_id = models.CharField(
        _(_context, "Organization ID"),
        max_length=100,
        help_text=_(_context, "The ID of the organization in this database"),
    )
    contact_name_en = models.CharField(
        _(_context, "Contact Name (EN)"),
        null=True,
        blank=True,
        help_text=_(_context, "The contact name (EN) of the organization contact in this database"),
    )
    description = models.TextField(_(_context, "Description"), null=True, blank=True)

    objects = DatasetToContactMappingManager()

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=["dataset_id_prefix", "role", "organization_id", "contact_name_en"],
                name="unique_datasettocontactmapping",
            ),
        )

    def __str__(self) -> str:
        return (
            f"{self.dataset_id_prefix}: {self.role} -> "
            f"{self.organization_id}: {self.contact_name_en}"
        )

    def natural_key(self) -> tuple[str, str, str, str | None]:
        return (self.dataset_id_prefix, self.role, self.organization_id, self.contact_name_en)

    @classmethod
    def table(cls) -> dict[str, PrefixLookupTable[Contact, DatasetToContactMapping]]:
        """Constructs a lookup table of prefixes and contacts by role, sorted by most specific
        (i.e. longest) prefixes first.

        """
        mappings = {}
        for mapping in DatasetToContactMapping.objects.all():
            if contact := Contact.objects.filter(
                name_en=mapping.contact_name_en,
                organization__organization_id=mapping.organization_id,
            ).first():
                mappings.setdefault(mapping.role, {})
                mappings[mapping.role][mapping.dataset_id_prefix] = (contact, mapping)

        return {role: PrefixLookupTable(mapping) for role, mapping in mappings.items()}
