import logging

from django.core.validators import RegexValidator
from django.db import models
from django.db.models import QuerySet
from django.utils.translation import pgettext_lazy as _

logger = logging.getLogger(__name__)


ROOT_CONCEPT_ID = "root"
ECH0166_THESAURUS_SGID = "tsr_ech0166"
# Concepts that are part of the thesaurus, but aren't exported because they have no layers
EXPORT_EXCLUDED_CONCEPT_IDS = {"oceans"}
THESAURUS_SGID_REGEX = r"^tsr_[a-z0-9]+(-[a-z0-9]+)*$"
CONCEPT_SGID_REGEX = r"^cpt_[a-z0-9]+(-[a-z0-9]+)*$"


class ThesaurusManager(models.Manager):
    def get_by_natural_key(self, sgid: str) -> Thesaurus:
        return self.get(sgid=sgid)


class Thesaurus(models.Model):
    """Thesaurus model."""

    _context = "Thesaurus Model"

    sgid = models.CharField(
        max_length=128,
        unique=True,
        validators=[RegexValidator(THESAURUS_SGID_REGEX)],
    )

    class DataSource(models.TextChoices):
        USER_INPUT = "user-input", _("Thesaurus DataSource", "User Input (Admin UI/API)")
        FIXTURE = "fixture", _("Thesaurus DataSource", "Static fixture")
        GEOCAT = "geocat", _("Thesaurus DataSource", "geocat.ch")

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

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name=_(_context, "Created at"),
        help_text=_(_context, "Date and time when the thesaurus was created"),
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name=_(_context, "Updated at"),
        help_text=_(_context, "Date and time when the thesaurus was last updated"),
    )

    objects = ThesaurusManager()

    class Meta:
        verbose_name_plural = "thesauri"
        ordering = ("sgid",)
        constraints = (
            models.CheckConstraint(
                condition=models.Q(sgid__regex=THESAURUS_SGID_REGEX),
                name="thesaurus_sgid_format",
            ),
        )

    def __str__(self) -> str:
        return str(self.sgid)

    def natural_key(self) -> tuple:
        return (self.sgid,)


class ConceptManager(models.Manager):
    def get_by_natural_key(self, thesaurus_sgid: str, sgid: str) -> Concept:
        return self.get(thesaurus__sgid=thesaurus_sgid, sgid=sgid)

    def get_queryset(self) -> QuerySet[Concept]:
        return super().get_queryset().select_related("thesaurus")


class Concept(models.Model):
    """Concept model."""

    _context = "Concept Model"

    thesaurus = models.ForeignKey(
        Thesaurus,
        on_delete=models.CASCADE,
    )
    parent = models.ForeignKey(
        "self",
        on_delete=models.CASCADE,
        related_name="children",
        null=True,
        blank=True,
    )

    sgid = models.CharField(
        max_length=128,
        unique=True,
        validators=[RegexValidator(CONCEPT_SGID_REGEX)],
    )

    class DataSource(models.TextChoices):
        USER_INPUT = "user-input", _("Concept DataSource", "User Input (Admin UI/API)")
        FIXTURE = "fixture", _("Concept DataSource", "Static fixture")
        GEOCAT = "geocat", _("Concept DataSource", "geocat.ch")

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

    label_de = models.CharField(_(_context, "Label (German)"))
    label_fr = models.CharField(_(_context, "Label (French)"))
    label_en = models.CharField(_(_context, "Label (English)"))
    label_it = models.CharField(_(_context, "Label (Italian)"), null=True, blank=True)
    label_rm = models.CharField(_(_context, "Label (Romansh)"), null=True, blank=True)

    order = models.CharField(_(_context, "Order"), max_length=200, null=True, blank=True)

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name=_(_context, "Created at"),
        help_text=_(_context, "Date and time when the thesaurus was created"),
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name=_(_context, "Updated at"),
        help_text=_(_context, "Date and time when the thesaurus was last updated"),
    )

    objects = ConceptManager()

    class Meta:
        ordering = ("thesaurus__sgid", "order")
        constraints = (
            models.CheckConstraint(
                condition=models.Q(sgid__regex=CONCEPT_SGID_REGEX),
                name="concept_sgid_format",
            ),
        )

    def __str__(self) -> str:
        return f"{self.sgid}"

    def natural_key(self) -> tuple:
        return (self.thesaurus.sgid, self.sgid)

    natural_key.dependencies = ["thesaurus.thesaurus"]  # ty: ignore[missing-attribute]  # noqa: RUF012
