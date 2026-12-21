import logging

from django.contrib.postgres.fields import ArrayField
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import QuerySet
from django.utils.translation import pgettext_lazy as _

from thesaurus.models import Concept
from utils.model import ExternalIdsManagerMixin, ExternalIdsModelMixin

logger = logging.getLogger(__name__)


DATASET_SGID_REGEX = r"^dat_[a-z0-9]+(-[a-z0-9]+)*$"


class DatasetManager(ExternalIdsManagerMixin, models.Manager):
    def get_by_natural_key(self, sgid: str) -> Dataset:
        return self.get(sgid=sgid)


class Dataset(ExternalIdsModelMixin, models.Model):
    """Dataset model."""

    _context = "Dataset Model"

    sgid = models.CharField(
        max_length=128,
        unique=True,
        validators=[RegexValidator(DATASET_SGID_REGEX)],
    )

    class DataSource(models.TextChoices):
        BOD_DATASET = "bod-dataset", _("Dataset DataSource", "BOD (dataset)")
        USER_INPUT = "user-input", _("Dataset DataSource", "User Input (Admin UI/API)")
        GEODIENSTE = "geodienste", _("Dataset DataSource", "geodienste.ch")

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

    # Status to e.g. hide datasets from OA-Records
    class Status(models.TextChoices):
        PUBLISHED = "published", _("Dataset Status", "Published")
        DEPUBLISHED = "depublished", _("Dataset Status", "Depublished")
        DRAFT = "draft", _("Dataset Status", "Draft")
        READY = "ready", _("Dataset Status", "Ready")

    status = models.CharField(
        _(_context, "Status"), choices=Status.choices, default=Status.PUBLISHED, max_length=255
    )

    title_de = models.CharField(_(_context, "Title (German)"))
    title_fr = models.CharField(_(_context, "Title (French)"))
    title_en = models.CharField(_(_context, "Title (English)"))
    title_it = models.CharField(_(_context, "Title (Italian)"), null=True, blank=True)
    title_rm = models.CharField(_(_context, "Title (Romansh)"), null=True, blank=True)

    title_short_de = models.CharField(_(_context, "Short Title (German)"), null=True, blank=True)
    title_short_fr = models.CharField(_(_context, "Short Title (French)"), null=True, blank=True)
    title_short_en = models.CharField(_(_context, "Short Title (English)"), null=True, blank=True)
    title_short_it = models.CharField(_(_context, "Short Title (Italian)"), null=True, blank=True)
    title_short_rm = models.CharField(_(_context, "Short Title (Romansh)"), null=True, blank=True)

    description_de = models.TextField(_(_context, "Description (German)"))
    description_fr = models.TextField(_(_context, "Description (French)"))
    description_en = models.TextField(_(_context, "Description (English)"))
    description_it = models.TextField(_(_context, "Description (Italian)"), null=True, blank=True)
    description_rm = models.TextField(_(_context, "Description (Romansh)"), null=True, blank=True)

    additional_search_text_de = ArrayField(
        models.CharField(max_length=100),
        default=list,
        blank=True,
        verbose_name=_(_context, "Additional text for search (German)"),
        help_text=_(
            _context, "List of additional terms used for the German search (comma-separated list)"
        ),
    )
    additional_search_text_fr = ArrayField(
        models.CharField(max_length=100),
        default=list,
        blank=True,
        verbose_name=_(_context, "Additional text for search (French)"),
        help_text=_(
            _context, "List of additional terms used for the French search (comma-separated list)"
        ),
    )
    additional_search_text_en = ArrayField(
        models.CharField(max_length=100),
        default=list,
        blank=True,
        verbose_name=_(_context, "Additional text for search (English)"),
        help_text=_(
            _context, "List of additional terms used for the English search (comma-separated list)"
        ),
    )
    additional_search_text_it = ArrayField(
        models.CharField(max_length=100),
        default=list,
        blank=True,
        verbose_name=_(_context, "Additional text for search (Italian)"),
        help_text=_(
            _context, "List of additional terms used for the Italian search (comma-separated list)"
        ),
    )
    additional_search_text_rm = ArrayField(
        models.CharField(max_length=100),
        default=list,
        blank=True,
        verbose_name=_(_context, "Additional text for search (Romansh)"),
        help_text=_(
            _context, "List of additional terms used for the Romansh search (comma-separated list)"
        ),
    )

    geocat_id = models.CharField(_(_context, "Geocat ID"), max_length=100, null=True, blank=True)

    preferred_distribution_de = models.ForeignKey(
        "distribution.Distribution",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="preferred_de_for_datasets",
    )
    preferred_distribution_fr = models.ForeignKey(
        "distribution.Distribution",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="preferred_fr_for_datasets",
    )
    preferred_distribution_en = models.ForeignKey(
        "distribution.Distribution",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="preferred_for_datasets",
    )
    preferred_distribution_it = models.ForeignKey(
        "distribution.Distribution",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="preferred_it_for_datasets",
    )
    preferred_distribution_rm = models.ForeignKey(
        "distribution.Distribution",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="preferred_rm_for_datasets",
    )

    concepts = models.ManyToManyField(Concept, related_name="datasets", blank=True)

    units = models.ManyToManyField(
        "organization.Unit", through="DatasetToUnit", related_name="datasets"
    )
    contacts = models.ManyToManyField(
        "organization.Contact", through="DatasetToContact", related_name="datasets"
    )
    attribution = models.ForeignKey(
        "organization.Attribution",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="attribution_datasets",
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name=_(_context, "Created at"),
        help_text=_(_context, "Date and time when the dataset was created"),
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name=_(_context, "Updated at"),
        help_text=_(_context, "Date and time when the dataset was last updated"),
    )

    # Stores the contacts as defined in geocat (until service-control becomes data master for these)
    legacy_contacts = models.JSONField(_(_context, "Contacts (Legacy)"), default=list, blank=True)

    # Stores the links to the information page about cantonal data, e.g. https://geodienste.ch/services/av
    legacy_part_info_url_de = models.URLField(
        _(_context, "URL to the German information about the part datasets"),
        max_length=500,
        blank=True,
        null=True,
    )
    legacy_part_info_url_fr = models.URLField(
        _(_context, "URL to the French information about the part datasets"),
        max_length=500,
        blank=True,
        null=True,
    )
    legacy_part_info_url_it = models.URLField(
        _(_context, "URL to the Italian information about the part datasets"),
        max_length=500,
        blank=True,
        null=True,
    )

    objects = DatasetManager()

    class Meta:
        verbose_name = _("Dataset Model", "Dataset")
        verbose_name_plural = _("Dataset Model", "Datasets")
        constraints = (
            models.CheckConstraint(
                condition=models.Q(sgid__regex=DATASET_SGID_REGEX),
                name="dataset_sgid_format",
            ),
        )

    def __str__(self) -> str:
        return self.sgid

    def natural_key(self) -> tuple:
        return (self.sgid,)

    def related_datasets(
        self, role: DatasetToDataset.Role, reverse: bool = False
    ) -> QuerySet[Dataset]:
        """Return all related dataset with the given role.

        For example:
        - related_datasets(DatasetToDataset.Role.PART) returns all parts of the dataset.
        - related_datasets(DatasetToDataset.Role.CHILD, True) returns all parents of the dataset.
        """
        if reverse:
            return Dataset.objects.filter(
                dataset_relations_as_object__role=role,
                dataset_relations_as_object__subject=self,
            )
        return Dataset.objects.filter(
            dataset_relations_as_subject__role=role.value, dataset_relations_as_subject__object=self
        )

    @property
    def is_aggregate(self) -> bool:
        return self.related_datasets(DatasetToDataset.Role.PART).exists()


class DatasetToDatasetManager(models.Manager):
    def get_queryset(self) -> QuerySet[DatasetToDataset]:
        return super().get_queryset().select_related("subject", "object")


class DatasetToDataset(models.Model):
    """Each dataset can be associated with another dataset in different roles.

    These are unidirectional relations in the form of [subject] is [role] of [object].
    """

    class Role(models.TextChoices):
        CHILD = "child", _("DatasetToDataset Role", "Child")
        PART = "part", _("DatasetToDataset Role", "Part")
        DERIVATE = "derivate", _("DatasetToDataset Role", "Derivate")
        CLIPPAGE = "clippage", _("DatasetToDataset Role", "Clippage")

    subject = models.ForeignKey(
        Dataset, on_delete=models.CASCADE, related_name="dataset_relations_as_subject"
    )
    object = models.ForeignKey(
        Dataset, on_delete=models.CASCADE, related_name="dataset_relations_as_object"
    )
    role = models.CharField(max_length=100, choices=Role.choices)

    objects = DatasetToDatasetManager()

    class Meta:
        indexes = (models.Index(fields=["subject", "object"]),)
        verbose_name = _("DatasetToDataset Model", "Dataset Relation")

    def __str__(self) -> str:
        return f"{self.subject} is a {self.role} of {self.object}"


class DatasetToUnitManager(models.Manager):
    def get_queryset(self) -> QuerySet[DatasetToUnit]:
        return super().get_queryset().select_related("dataset", "unit")

    def get_by_natural_key(
        self, dataset_sgid: str, organization_sgid: str, unit_id: str, role: str
    ) -> DatasetToUnit:
        return self.get(
            dataset__sgid=dataset_sgid,
            unit__organization__sgid=organization_sgid,
            unit__unit_id=unit_id,
            role=role,
        )


class DatasetToUnit(models.Model):
    """Each dataset can be associated with organizational units in different roles."""

    class Role(models.TextChoices):
        OWNER = "owner", _("DatasetToUnit Role", "Owner")
        MAINTAINER = "maintainer", _("DatasetToUnit Role", "Maintainer")
        CONTRIBUTOR = "contributor", _("DatasetToUnit Role", "Contributor")

    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name="dataset_units")
    unit = models.ForeignKey(
        "organization.Unit", on_delete=models.CASCADE, related_name="dataset_units"
    )
    role = models.CharField(max_length=100, choices=Role.choices)

    objects = DatasetToUnitManager()

    class Meta:
        indexes = (models.Index(fields=["dataset", "unit"]),)
        verbose_name = _("DatasetToUnit Model", "Dataset Unit")

    def __str__(self) -> str:
        return f"{self.unit} as {self.role} in {self.dataset}"

    def natural_key(self) -> tuple:
        return (*self.dataset.natural_key(), *self.unit.natural_key(), self.role)

    natural_key.dependencies = ["dataset.dataset", "organization.unit"]  # noqa: RUF012, RUF100  # ty:ignore[missing-attribute]


class DatasetToContactManager(models.Manager):
    def get_queryset(self) -> QuerySet[DatasetToContact]:
        return super().get_queryset().select_related("dataset", "contact")

    def get_by_natural_key(
        self, dataset_sgid: str, organization_sgid: str, contact_name_de: str | None, role: str
    ) -> DatasetToContact:
        return self.get(
            dataset__sgid=dataset_sgid,
            contact__organization__sgid=organization_sgid,
            contact__name_de=contact_name_de,
            role=role,
        )


class DatasetToContact(models.Model):
    """A dataset can have different contacts with specific roles.

    See eCH-0271: CI_RoleCode.
    """

    class Role(models.TextChoices):
        # Recommended
        CUSTODIAN = "custodian", _("DatasetToContact Role", "Custodian")
        OWNER = "owner", _("DatasetToContact Role", "Owner")
        DISTRIBUTOR = "distributor", _("DatasetToContact Role", "Distributor")
        POINT_OF_CONTACT = "pointOfContact", _("DatasetToContact Role", "Point of Contact")
        PUBLISHER = "publisher", _("DatasetToContact Role", "Publisher")
        # Not recommended
        RESOURCE_PROVIDER = "resourceProvider", _("DatasetToContact Role", "Resource Provider")
        USER = "user", _("DatasetToContact Role", "User")
        ORIGINATOR = "originator", _("DatasetToContact Role", "Originator")
        PRINCIPAL_INVESTIGATOR = (
            "principalInvestigator",
            _("DatasetToContact Role", "Principal Investigator"),
        )
        PROCESSOR = "processor", _("DatasetToContact Role", "Processor")
        AUTHOR = "author", _("DatasetToContact Role", "Author")
        SPONSOR = "sponsor", _("DatasetToContact Role", "Sponsor")
        CO_AUTHOR = "coAuthor", _("DatasetToContact Role", "Co-Author")
        COLLABORATOR = "collaborator", _("DatasetToContact Role", "Collaborator")
        EDITOR = "editor", _("DatasetToContact Role", "Editor")
        MEDIATOR = "mediator", _("DatasetToContact Role", "Mediator")
        RIGHTS_HOLDER = "rightsHolder", _("DatasetToContact Role", "Rights Holder")
        CONTRIBUTOR = "contributor", _("DatasetToContact Role", "Contributor")
        FUNDER = "funder", _("DatasetToContact Role", "Funder")
        STAKEHOLDER = "stakeholder", _("DatasetToContact Role", "Stakeholder")

    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name="dataset_contacts")
    contact = models.ForeignKey(
        "organization.Contact", on_delete=models.CASCADE, related_name="dataset_contacts"
    )
    role = models.CharField(max_length=100, choices=Role.choices)

    objects = DatasetToContactManager()

    class Meta:
        indexes = (models.Index(fields=["dataset", "contact"]),)
        verbose_name = _("DatasetToContact Model", "Dataset Contact")

    def __str__(self) -> str:
        return f"{self.contact} as {self.role} in {self.dataset}"

    def natural_key(self) -> tuple:
        return (*self.dataset.natural_key(), *self.contact.natural_key(), self.role)

    natural_key.dependencies = ["dataset.dataset", "organization.contact"]  # noqa: RUF012, RUF100  # ty:ignore[missing-attribute]
