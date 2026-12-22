import re
import secrets
import string
import unicodedata
from urllib.parse import urlparse

ALPHABET = string.ascii_lowercase + string.digits  # [a-z0-9]
UMLAUTS = {"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"}
THESAURUS_SGIDS = {
    "geonetwork.thesaurus.external.theme.gemet": "tsr_gemet",
    "geonetwork.thesaurus.external.theme.gemet-theme": "tsr_gemet-theme",
    "geonetwork.thesaurus.external.theme.httpinspireeceuropaeumetadatacodelistSpatialDataServiceType-SpatialDataServiceType": "tsr_inspire-service-type",  # noqa:E501
    "geonetwork.thesaurus.external.theme.httpinspireeceuropaeumetadatacodelistSpatialScope-SpatialScope": "tsr_inspire-spatial-scope",  # noqa:E501
    "geonetwork.thesaurus.external.theme.httpinspireeceuropaeutheme-theme": "tsr_inspire-theme",
    "geonetwork.thesaurus.local.theme.geocat.ch": "tsr_geocat",
}


def nanoid(size: int) -> str:
    """Generate a NanoID-style random string from the given alphabet."""
    return "".join(secrets.choice(ALPHABET) for _ in range(size))


def normalize(value: str) -> str:
    """Convert a string into a lowercase, ASCII-only slug.

    Applies ``UMLAUTS`` replacements first (``ü`` -> ``ue``), then strips
    remaining accents via NFKD, and collapses everything outside ``[a-z0-9]``
    into single hyphens. Returns an empty string if nothing usable remains.
    """

    value = value.lower()
    for k, v in UMLAUTS.items():
        value = value.replace(k, v)
    value = unicodedata.normalize("NFKD", value)
    value = "".join(c for c in value if not unicodedata.combining(c))
    value = re.sub(r"[^a-z0-9]+", "-", value)
    return value.strip("-")


def dataset_sgid_from_dataset_id(dataset_id: str) -> str:
    """Creates the dataset sgid from a geoadmin/BOD dataset ID."""

    parts = dataset_id.split(".")
    body = ".".join(parts[2:]) if len(parts) > 2 else dataset_id  # noqa: PLR2004
    body = normalize(body)
    return f"dat_{body}"


def distribution_sgid_from_dataset_sgid(dataset_sgid: str) -> str:
    """Creates the distribution sgid from a dataset sgid."""
    dataset_body = dataset_sgid.removeprefix("dat_")
    return f"dst_{dataset_body}-{nanoid(5)}"


def organization_sgid_from_abbreviation(abbreviation_de: str, cantonal_org: bool = False) -> str:
    """Creates an organization sgid from a German organization abbreviation.

    Handle cantonal organizations specials, as the represent a Departement but currently use the
    abbreviations of the canton.
    """
    if cantonal_org:
        return f"org_geodienste-{normalize(abbreviation_de)}"
    return f"org_{normalize(abbreviation_de)}"


def unit_sgid_from_organization_sgid(organization_sgid: str) -> str:
    """Create the unit sgid from an organization sgid."""
    organization_body = organization_sgid.removeprefix("org_")
    return f"unt_{organization_body}-{nanoid(5)}"


def default_unit_sgid_from_organization_sgid(organization_sgid: str) -> str:
    """Create the default unit sgid from an organization sgid."""
    organization_body = organization_sgid.removeprefix("org_")
    return f"unt_{organization_body}-default"


def thesaurus_sgid_from_geocat(thesaurus_id: str) -> str:
    """Create a thesaurus sgid from a geocat.ch thesaurus identifier.

    The identifiers in geocat.ch's eCH-0271 export (e.g. geonetwork.thesaurus.external.theme.gemet)
    seem to be internal GeoNetwork keys referring to local copies of thesauri. Neither the export
    nor these copies reliably expose something usable for constructing an identifier (like the
    concept scheme URI, e.g. http://www.eionet.europa.eu/gemet/gemetThesaurus) originating from the
    original publisher, so the SGID is taken from a manually maintained lookup table.

    Falls back to constructing a random sgid if the given `thesaurus_id` is unknown.
    """

    if sgid := THESAURUS_SGIDS.get(thesaurus_id):
        return sgid

    return f"tsr_unknown-{nanoid(5)}"


def concept_sgid_from_concept_id(thesaurus_sgid: str, concept_id: str) -> str:
    """Create a concept sgid from a thesaurus sgid and the identifier."""
    thesaurus_body = thesaurus_sgid.removeprefix("tsr_")
    return f"cpt_{thesaurus_body}-{normalize(concept_id) or nanoid(5)}"


def concept_sgid_from_geocat_concept_id(thesaurus_sgid: str, concept_id: str) -> str:
    """Create a concept sgid from a thesaurus sgid and the external geocat identifier.

    If the identifier is a URL, the suffix is its fragment or, failing that,
    the last part of its path. In all other cases a random nanoid is used.
    """
    thesaurus_body = thesaurus_sgid.removeprefix("tsr_")

    part = None
    try:
        url = urlparse(concept_id)
    except ValueError:
        url = None

    if url and url.scheme and url.netloc:
        parts = [url.fragment, url.path.rstrip("/").rsplit("/", 1)[-1]]
        parts = [normalized for part in parts if (normalized := normalize(part))]
        part = parts[0] if parts else None

    return f"cpt_{thesaurus_body}-{part or nanoid(5)}"
