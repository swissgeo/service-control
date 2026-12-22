import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

import environ
from boto3 import Session

from django.apps import apps
from django.conf import settings
from django.core.management.base import CommandParser
from django.db import transaction
from django.db.models import Q

from dataservice.models import GeoadminFeaturesDataservice, WMSDataservice, WMTSDataservice
from dataset.models import Dataset, DatasetToContact, DatasetToUnit
from distribution.models import (
    Distribution,
    ExternalGeoadminFeaturesDistribution,
    ExternalGeoJSONDistribution,
    ExternalWMSDistribution,
    ExternalWMTSDistribution,
)
from harvest.import_models import (
    AttributionImport,
    ContactList,
    DatasetImport,
    KeywordList,
    LayersJSImport,
    OrganizationImport,
    ParsingError,
)
from harvest.models import (
    DatasetMapping,
    DatasetToContactMapping,
    DatasetToUnitMapping,
    OrganizationMapping,
    PrefixLookupTable,
)
from legal.models import GeopoliticalEntity
from organization.models import Attribution, Contact, Organization, Unit
from schemas import SUPPORTED_LANGS
from thesaurus.models import ECH0166_THESAURUS_ID, Concept, Thesaurus
from utils.command import CustomBaseCommand
from utils.identifier import (
    dataset_sgid_from_dataset_id,
    default_unit_sgid_from_organization_sgid,
    distribution_sgid_from_dataset_sgid,
    organization_sgid_from_abbreviation,
)

if TYPE_CHECKING:
    from mypy_boto3_dynamodb import DynamoDBClient


env = environ.Env()


class Command(CustomBaseCommand):
    """Import data from DynamoDB harvesting tables."""

    help = "Import data from DynamoDB harvesting tables."

    def add_arguments(self, parser: CommandParser) -> None:
        # Call the base class method to get default arguments defined in the base class
        # (mainly 'logger')
        super().add_arguments(parser)

        # Select entities to import
        parser.add_argument(
            "--organizations",
            action="store_true",
            help="Import organizations",
        )
        parser.add_argument(
            "--datasets",
            action="store_true",
            help="Import datasets",
        )
        parser.add_argument(
            "--distributions",
            action="store_true",
            help="Import datasets",
        )
        parser.add_argument(
            "--concepts",
            action="store_true",
            help="Import concepts",
        )
        parser.add_argument(
            "--contacts",
            action="store_true",
            help="Import contacts",
        )

        parser.add_argument(
            "--target-env",
            type=str,
            choices=["dev", "int", "prod"],
            default="dev",
            help="Specify the target environment",
        )

        parser.add_argument(
            "--profile",
            type=str,
            nargs="?",
            default=None,
            help="Specify the profile name (only needed locally)",
        )

        parser.add_argument(
            "--clean",
            action="store_true",
            help="Clean up",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        """Main entry point of command."""

        profile = options.get("profile")
        if profile and profile != "default":
            self.session = Session(profile_name=profile)
        else:
            self.session = Session()

        # Show parsed arguments (useful for debugging)
        if options.get("verbosity", 0) >= 2:  # noqa: PLR2004
            self.print(f"Debug: parsed args = {json.dumps(options, default=str)}")

        # Handle sub-commands
        if options["organizations"]:
            self.import_organizations(*args, **options)
        if options["datasets"]:
            self.import_datasets(*args, **options)
        if options["distributions"]:
            self.import_distributions(*args, **options)
        if options["concepts"]:
            self.import_concepts(*args, **options)
        if options["contacts"]:
            self.import_contacts(*args, **options)

    # ##########################################################################
    def cleanup_objects(
        self,
        cls: type[Dataset | Organization | Attribution],
        data_source: str,
        processed: set[str],
        clean: bool,
    ) -> tuple[int, int]:
        """Cleanup objects

        - Check for external IDs referenced in the database but not present anymore in the harvest
          table; optionally clean them
        - Check for obsolete objects, i.e. objects created by this command but with no external ID
          reference; optionally delete them

        """

        existing = cls.objects.existing_external_ids(data_source)
        name = cls.__name__.lower()

        if removed := existing - processed:
            if clean:
                for external_id in removed:
                    self.print_warning(f"Removing obsolete external ID {external_id} from {name}s ")
                    cls.objects.remove_external_id(data_source, external_id)
            else:
                ids = sorted(str(r) for r in removed)
                self.print_warning(
                    f"{name.capitalize()}s with removed external IDs found: {', '.join(ids)}"
                )

        obsolete = cls.objects.filter(
            data_source=data_source,
            external_ids=[],
        )
        if obsolete.count():
            if clean:
                for obj in obsolete:
                    self.print_warning(f"Removing obsolete {name} {obj}")
                    obj.delete()
            else:
                ids = sorted(str(obj) for obj in obsolete)
                self.print_warning(f"Obsolete {name}s found: {', '.join(ids)}")

        return len(removed), len(obsolete)

    # ##########################################################################
    def import_organization(
        self,
        item: dict[str, Any],
        mappings: PrefixLookupTable,
        geopolitical_entity: GeopoliticalEntity | None = None,
    ) -> tuple[str | None, str, int, int, set[str]]:
        """Import a single organization from a dynamoDB item.

        Returns the provider_id, the state of the import (created, updated, unchanged, failed),
        the number of created and updated attributions, as well as the attribution ids of all
        processed attributions.
        """
        try:
            import_org = OrganizationImport.from_dynamodb_item(item)
            self.print(f"Parsed organization: {import_org.provider_id} - {import_org.name_de}")
        except ParsingError as e:
            self.print_error(f"Failed to parse item: {item}. Error: {e}")
            return None, "failed", 0, 0, set()

        provider_id = import_org.provider_id

        state = "unchanged"
        update = True
        org, mapping = mappings.match(provider_id)
        if org:
            self.print(f"Mapping found for provider_id {provider_id} : {org}")
            update = mapping.update if mapping else True
        else:
            # External IDs should be unique per source across all organizations. This is maintained
            # by removing all external id before adding external id on this org, but it is not
            # enforced on the database as constraint as uniqueness on JSON list elements is not
            # possible. Use get() to fail loudly if there are duplicates.
            try:
                org = Organization.objects.get(
                    external_ids__contains=[
                        {
                            "source": Organization.DataSource.BOD_CONTACT_ORGANIZATION,
                            "id": provider_id,
                        }
                    ],
                    data_source=Organization.DataSource.BOD_CONTACT_ORGANIZATION,
                )
            except Organization.DoesNotExist:
                org = None
            if org:
                self.print(f"Organization with provider_id {provider_id} already exists")
            else:
                self.print(
                    f"Organization with provider_id {provider_id} does not exist"
                    " yet, creating a new one."
                )
                update = False
                state = "created"
                org = Organization(
                    sgid=organization_sgid_from_abbreviation(import_org.acronym_de),
                    data_source=Organization.DataSource.BOD_CONTACT_ORGANIZATION,
                    geopolitical_entity=geopolitical_entity,
                    external_ids=[
                        {
                            "source": Organization.DataSource.BOD_CONTACT_ORGANIZATION,
                            "id": provider_id,
                        }
                    ],
                    **import_org.model_dump(by_alias=True, exclude={"provider_id", "attributions"}),
                )

        if update:
            self.print(f"Updating {org}")
            for name, value in import_org.model_dump(
                by_alias=True, exclude={"provider_id", "attributions"}
            ).items():
                if hasattr(org, name) and getattr(org, name) != value:
                    state = "updated"
                    setattr(org, name, value)

            # Update geopolitical entity if it has changed
            if org.geopolitical_entity != geopolitical_entity:
                state = "updated"
                org.geopolitical_entity = geopolitical_entity

        with transaction.atomic():
            Organization.objects.remove_external_id(
                Organization.DataSource.BOD_CONTACT_ORGANIZATION, provider_id
            )
            org.add_external_id(Organization.DataSource.BOD_CONTACT_ORGANIZATION, provider_id)
            org.save()

        created, updated, processed_attributions = self.import_attributions(
            org, import_org.attributions
        )

        return provider_id, state, created, updated, processed_attributions

    def import_attributions(
        self, org: Organization, attributions: list[AttributionImport]
    ) -> tuple[int, int, set[str]]:
        """Import all attribution dynamoDB items to the given organization.

        Returns the number of created and updated attributions, as well as the attribution ids
        of all processed attributions.
        """

        created, updated = 0, 0
        processed = set()
        for _attribution in attributions:
            attribution_id = _attribution.attribution_id
            processed.add(attribution_id)
            Attribution.objects.remove_external_id(
                Attribution.DataSource.BOD_CONTACT_ORGANIZATION, attribution_id
            )

            try:
                attribution = Attribution.objects.get(
                    attribution_id=attribution_id,
                    data_source=Attribution.DataSource.BOD_CONTACT_ORGANIZATION,
                    organization=org,
                )
                self.print(f"Attribution with attribution_id {attribution_id} already exists")
            except Attribution.DoesNotExist:
                self.print(
                    f"Attribution with attribution_id {attribution_id} does"
                    " not exist yet, creating a new one"
                )
                _attr_dump = _attribution.model_dump(by_alias=True)
                attribution = Attribution(
                    data_source=Attribution.DataSource.BOD_CONTACT_ORGANIZATION,
                    organization=org,
                    abbreviation_de=_attr_dump.pop("name_de"),
                    abbreviation_fr=_attr_dump.pop("name_fr"),
                    abbreviation_en=_attr_dump.pop("name_en"),
                    abbreviation_it=_attr_dump.pop("name_it"),
                    abbreviation_rm=_attr_dump.pop("name_rm"),
                    name_de=_attr_dump.pop("description_de"),
                    name_fr=_attr_dump.pop("description_fr"),
                    name_en=_attr_dump.pop("description_en"),
                    name_it=_attr_dump.pop("description_it"),
                    name_rm=_attr_dump.pop("description_rm"),
                    url_de=_attr_dump.pop("url_de"),
                    url_fr=_attr_dump.pop("url_fr"),
                    url_en=_attr_dump.pop("url_en"),
                    url_it=_attr_dump.pop("url_it"),
                    url_rm=_attr_dump.pop("url_rm"),
                    **_attr_dump,
                )
                created += 1
            else:
                changed = False
                for target, source in (
                    ("abbreviation_de", "name_de"),
                    ("abbreviation_fr", "name_fr"),
                    ("abbreviation_en", "name_en"),
                    ("abbreviation_it", "name_it"),
                    ("abbreviation_rm", "name_rm"),
                    ("name_de", "description_de"),
                    ("name_fr", "description_fr"),
                    ("name_en", "description_en"),
                    ("name_it", "description_it"),
                    ("name_rm", "description_rm"),
                    ("url_de", "url_de"),
                    ("url_fr", "url_fr"),
                    ("url_en", "url_en"),
                    ("url_it", "url_it"),
                    ("url_rm", "url_rm"),
                ):
                    if getattr(attribution, target) != (new := getattr(_attribution, source)):
                        setattr(attribution, target, new)
                        changed = True
                if changed:
                    self.print(f"Updating Attribution {attribution}")
                    updated += 1
            attribution.add_external_id(
                Attribution.DataSource.BOD_CONTACT_ORGANIZATION, attribution_id
            )
            attribution.save()

        return created, updated, processed

    def import_organizations(self, *args: Any, **options: Any) -> None:  # noqa: ARG002
        """Import organizations from the harvest table.

        Processes every organization entry in the harvest table.

        For each entry:

        1. Remove the provider ID reference from all existing organizations.
        2. Resolve the target organization:
        - If a mapping exists for the provider ID and points to an existing organization,
            reuse that organization and determine whether its fields need updating.
        - Otherwise, look for an organization where `provider_id` is in the list of `external_ids`.
        - If no matching organization exists, create a new one.
        3. Update organization fields as needed.
        4. Reassign the provider ID reference to the resolved organization.

        After processing all entries, perform organization cleanup.
        """

        log_metrics = {
            "organizations.total": 0,
            "organizations.failed": 0,
            "organizations.created": 0,
            "organizations.updated": 0,
            "organizations.removed": 0,
            "organizations.obsolete": 0,
            "attributions.created": 0,
            "attributions.updated": 0,
            "attributions.removed": 0,
            "attributions.obsolete": 0,
        }

        self.print_success("Importing organizations")

        dynamodb_client: DynamoDBClient = self.session.client(
            "dynamodb", region_name="eu-central-1"
        )
        paginator = dynamodb_client.get_paginator("scan")

        processed = set()
        processed_attributions = set()

        mappings = OrganizationMapping.table()

        # Federal geopolitical entity to connect legal with organization
        geopolitical_entity = GeopoliticalEntity.objects.filter(abbr="CH").first()
        if geopolitical_entity is None:
            self.print_warning(
                "Federal geopolitical entity is None! Import geopolitical entities first"
            )

        for page in paginator.paginate(TableName=f"harvest-providers-{options['target_env']}"):
            for item in page["Items"]:
                log_metrics["organizations.total"] += 1
                provider_id, state, created, updated, attributions = self.import_organization(
                    item, mappings, geopolitical_entity
                )
                if provider_id:
                    processed.add(provider_id)
                    processed_attributions.update(attributions)
                match state:
                    case "created" | "updated" | "failed":
                        log_metrics[f"organizations.{state}"] += 1
                log_metrics["attributions.created"] += created
                log_metrics["attributions.updated"] += updated

        removed_count, obsolete_count = self.cleanup_objects(
            Organization,
            Organization.DataSource.BOD_CONTACT_ORGANIZATION,
            processed,
            options["clean"],
        )
        log_metrics["organizations.removed"] = removed_count
        log_metrics["organizations.obsolete"] = obsolete_count

        removed_count, obsolete_count = self.cleanup_objects(
            Attribution,
            Attribution.DataSource.BOD_CONTACT_ORGANIZATION,
            processed_attributions,
            options["clean"],
        )
        log_metrics["attributions.removed"] = removed_count
        log_metrics["attributions.obsolete"] = obsolete_count

        self.print_success(f"Organization import completed. Metrics: {log_metrics}")

    # ##########################################################################
    def import_datasets(self, *args: Any, **options: Any) -> None:  # noqa: ARG002,C901,PLR0915,PLR0912
        """Imports datasets from the harvest table.

        Processes every dataset entry in the harvest table.

        For each entry:

        1. Remove the dataset ID reference from all existing datasets.
        2. Resolve the target dataset:
        - If a mapping exists for the dataset ID and points to an existing dataset,
            reuse that dataset and determine whether its fields need updating.
        - Otherwise, look for an dataset where ``dataset_id`` matches.
        - If no matching dataset exists, create a new one.
        3. Update dataset fields as needed.
        4. Reassign the dataset ID reference to the resolved dataset.

        After processing all entries, perform dataset cleanup.

        """

        self.print_success("Importing datasets")

        dynamodb_client: DynamoDBClient = self.session.client(
            "dynamodb", region_name="eu-central-1"
        )
        paginator = dynamodb_client.get_paginator("scan")

        processed = {}

        ds_mappings = DatasetMapping.table()
        unit_mappings = DatasetToUnitMapping.table()

        log_metrics = {
            "datasets.total": 0,
            "datasets.failed": 0,
            "datasets.created": 0,
            "datasets.updated": 0,
            "datasets.removed": 0,
            "datasets.obsolete": 0,
        }

        for page in paginator.paginate(TableName=f"harvest-datasets-{options['target_env']}"):
            for item in page["Items"]:
                log_metrics["datasets.total"] += 1
                try:
                    import_ds = DatasetImport.from_dynamodb_item(item)
                    self.print(f"Parsed dataset: {import_ds.dataset_id} - {import_ds.title_de}")
                except Exception as e:  # noqa: BLE001
                    log_metrics["datasets.failed"] += 1
                    self.print_error(f"Failed to parse item: {item}. Error: {e}")
                    continue

                dataset_id = import_ds.dataset_id
                processed.setdefault(dataset_id, set())

                # Create dataset
                update = True
                ds, mapping = ds_mappings.match(dataset_id)
                if mapping and not mapping.enabled_for_bod_dataset:
                    ds = None
                if ds:
                    self.print(f"Mapping found for dataset_id {dataset_id} : {ds}")
                    update = mapping.update if mapping else True
                else:
                    datasets = Dataset.objects.filter(
                        external_ids__contains=[{"id": dataset_id}],
                        data_source=Dataset.DataSource.BOD_DATASET,
                    ).all()
                    if not datasets:
                        ds = Dataset.objects.create(
                            sgid=dataset_sgid_from_dataset_id(dataset_id),
                            data_source=Dataset.DataSource.BOD_DATASET,
                            external_ids=[
                                {"source": Dataset.DataSource.BOD_DATASET, "id": dataset_id}
                            ],
                            title_de=import_ds.title_de,
                            title_fr=import_ds.title_fr,
                            title_en=import_ds.title_en,
                            title_it=import_ds.title_it,
                            title_rm=import_ds.title_rm,
                            title_short_de=import_ds.title_short_de,
                            title_short_fr=import_ds.title_short_fr,
                            title_short_en=import_ds.title_short_en,
                            title_short_it=import_ds.title_short_it,
                            title_short_rm=import_ds.title_short_rm,
                            description_de=import_ds.description_de,
                            description_fr=import_ds.description_fr,
                            description_en=import_ds.description_en,
                            description_it=import_ds.description_it,
                            description_rm=import_ds.description_rm,
                            geocat_id=import_ds.geocat_id,
                        )
                        self.print(
                            f"Dataset with dataset_id {dataset_id} does not exist"
                            f" yet, creating a new one: {ds}."
                        )
                        log_metrics["datasets.created"] += 1
                        update = False
                    elif len(datasets) > 1:
                        self.print_warning(
                            f"More than one datasets found for dataset_id {dataset_id}"
                        )
                        ds = datasets[0]
                    else:
                        self.print(f"Dataset with dataset_id {dataset_id} already exists: {ds}")
                        ds = datasets[0]
                processed[dataset_id].add(ds)

                # Update
                if update:
                    self.print(f"Updating {ds}")
                    updated = False
                    for target, source in (
                        ("title_de", "title_de"),
                        ("title_fr", "title_fr"),
                        ("title_en", "title_en"),
                        ("title_it", "title_it"),
                        ("title_rm", "title_rm"),
                        ("title_short_de", "title_short_de"),
                        ("title_short_fr", "title_short_fr"),
                        ("title_short_en", "title_short_en"),
                        ("title_short_it", "title_short_it"),
                        ("title_short_rm", "title_short_rm"),
                        ("description_de", "description_de"),
                        ("description_fr", "description_fr"),
                        ("description_en", "description_en"),
                        ("description_it", "description_it"),
                        ("description_rm", "description_rm"),
                        ("geocat_id", "geocat_id"),
                    ):
                        if getattr(ds, target) != (new := getattr(import_ds, source)):
                            setattr(ds, target, new)
                            updated = True
                    if updated:
                        ds.save()
                        log_metrics["datasets.updated"] += 1

                # Handle attribution
                if len(import_ds.attribution) > 1:
                    self.print_warning(
                        f"Dataset {ds} has more than one attribution, "
                        "only the first one will be used"
                    )
                if len(import_ds.attribution) > 0:
                    _attribution = import_ds.attribution[0]
                    try:
                        attribution = Attribution.objects.get(
                            attribution_id=_attribution,
                            data_source=Attribution.DataSource.BOD_CONTACT_ORGANIZATION,
                        )
                    except Attribution.DoesNotExist:
                        self.print_warning(
                            f"Dataset {ds} has attribution {_attribution} which does not exist"
                        )
                        attribution = None
                    ds.attribution = attribution
                    ds.save()

                # Link unit
                unit, _ = (
                    unit_mappings[DatasetToUnit.Role.OWNER].match(dataset_id)
                    if DatasetToUnit.Role.OWNER in unit_mappings
                    else (None, None)
                )
                if not unit:
                    if not import_ds.provider:
                        self.print_warning(f"Dataset {ds} has no provider")
                        continue

                    provider_id = import_ds.provider[0]
                    if not (
                        org := Organization.objects.filter(
                            external_ids__contains=[
                                {
                                    "source": Organization.DataSource.BOD_CONTACT_ORGANIZATION,
                                    "id": provider_id,
                                }
                            ],
                        ).first()
                    ):
                        self.print_warning(f"No organization {provider_id}")
                        continue

                    if not (
                        unit := Unit.objects.filter(
                            sgid=default_unit_sgid_from_organization_sgid(org.sgid)
                        ).first()
                    ):
                        self.print_warning(f"Organization {org} has no default unit")
                        continue

                DatasetToUnit.objects.filter(dataset=ds, role=DatasetToUnit.Role.OWNER).delete()
                DatasetToUnit.objects.create(dataset=ds, unit=unit, role=DatasetToUnit.Role.OWNER)

        # Cleanup external IDs
        for dataset_id, datasets in processed.items():
            Dataset.objects.remove_external_id(Dataset.DataSource.BOD_DATASET, dataset_id)
            for dataset in datasets:
                dataset.refresh_from_db()
                dataset.add_external_id(Dataset.DataSource.BOD_DATASET, dataset_id)
                dataset.save()

        (
            log_metrics["datasets.removed"],
            log_metrics["datasets.obsolete"],
        ) = self.cleanup_objects(
            Dataset, Dataset.DataSource.BOD_DATASET, set(processed), options["clean"]
        )
        self.print_success(f"Dataset import completed. Metrics: {log_metrics}")

    # ##########################################################################
    def import_distributions(self, *args: Any, **options: Any) -> None:  # noqa: ARG002, C901, PLR0912, PLR0915
        """Import dataset distributions from the harvest table.

        For each entry:

        1. Resolve the matching dataset.
        2. Create/update WM(T)S and GeoJSON distributions.
        3. Set the preferred dataset distribution:
        - WM(T): Use the WMTS if available, fallback to WMS.
        - GeoJSON: Use GeoJSON.
        4. Create/update the API3 distribution for searchable or tooltip-enabled layers.

        The import requires the Geoadmin WMTS, WMS, and Geoadmin Features dataservices to exist
        beforehand. These can be crated by loading the dataservice fixture
        (./manage.py loaddata fixtures/dataservice.json).

        """
        # Note: This method is quite complex (the linter complains about it).
        # For now we prioritize having a working version to import the data,
        # even if it's not perfectly clean.

        self.print_success("Importing distributions")

        dynamodb_client: DynamoDBClient = self.session.client(
            "dynamodb", region_name="eu-central-1"
        )
        paginator = dynamodb_client.get_paginator("scan")

        # Try to fetch the Geoadmin WMTS dataservice, which is needed to create WMTS distributions.
        try:
            wmts_dataservice = WMTSDataservice.objects.get(sgid="srv_wmts-geoadminch")
        except WMTSDataservice.DoesNotExist:
            self.print_error(
                "No Geoadmin WMTS Dataservice found, try to load fixtures first "
                "(./manage.py loaddata fixtures/dataservice.json)"
            )
            return

        try:
            wms_dataservice = WMSDataservice.objects.get(sgid="srv_wms-geoadminch")
        except WMSDataservice.DoesNotExist:
            self.print_error(
                "No Geoadmin WMS Dataservice found, try to load fixtures first "
                "(./manage.py loaddata fixtures/dataservice.json)"
            )
            return

        try:
            geoadminfeature_dataservice = GeoadminFeaturesDataservice.objects.get(
                sgid="srv_api3features-geoadminch"
            )
        except GeoadminFeaturesDataservice.DoesNotExist:
            self.print_error(
                "No Geoadmin Features Dataservice found, try to load fixtures first "
                "(./manage.py loaddata fixtures/dataservice.json)"
            )
            return

        ds_mappings = DatasetMapping.table()

        log_metrics = {
            "distributions.total": 0,
            "distributions.failed": 0,
            "distributions.created.wmts": 0,
            "distributions.updated.wmts": 0,
            "distributions.created.wms": 0,
            "distributions.updated.wms": 0,
            "distributions.created.geojson": 0,
            "distributions.updated.geojson": 0,
            "distributions.created.api3feature": 0,
            "distributions.updated.api3feature": 0,
            "distributions.removed": 0,
        }

        processed = {}

        for page in paginator.paginate(TableName=f"harvest-layers-js-{options['target_env']}"):
            for item in page["Items"]:
                log_metrics["distributions.total"] += 1
                try:
                    ljs = LayersJSImport.from_dynamodb_item(item)
                    self.print(f"Parsed layers_js: {ljs.layer_id}")
                except Exception as e:  # noqa: BLE001
                    log_metrics["distributions.failed"] += 1
                    self.print_error(f"Failed to parse item: {item}. Error: {e}")
                    continue

                layer_id = ljs.layer_id
                dataset, mapping = ds_mappings.match(layer_id)
                if mapping and not mapping.enabled_for_bod_distribution:
                    dataset = None
                if dataset:
                    self.print(f"Mapping found for layer_id {layer_id} : {dataset}")
                    if mapping and not mapping.update:
                        continue
                else:
                    datasets = Dataset.objects.filter(
                        external_ids__contains=[{"id": layer_id}],
                        data_source=Dataset.DataSource.BOD_DATASET,
                    ).all()
                    if len(datasets) == 0:
                        self.print_warning(f"No Dataset found for layer_id {layer_id}")
                        continue
                    if len(datasets) > 1:
                        self.print_warning(f"More than one datasets found for layer_id {layer_id}")
                    dataset = datasets[0]

                processed.setdefault(dataset.sgid, {})

                # If the layertype is WMTS we create a WMTS and WMS distribution,
                # if it's WMS only a WMS distribution
                if ljs.layertype == "wmts":
                    dist, created, updated = self.import_wmts_distribution(
                        ljs, dataset, wmts_dataservice
                    )
                    processed[dataset.sgid].setdefault(ExternalWMTSDistribution, set()).add(
                        ljs.layer_id
                    )
                    if created:
                        log_metrics["distributions.created.wmts"] += 1
                    if updated:
                        log_metrics["distributions.updated.wmts"] += 1
                    # Set the preferred distribution to WMTS for WMTS layers
                    for lang in SUPPORTED_LANGS:
                        setattr(dataset, f"preferred_distribution_{lang}", dist)
                    dataset.save()

                if ljs.layertype in ["wms", "wmts"]:
                    dist, created, updated = self.import_wms_distribution(
                        ljs, dataset, wms_dataservice
                    )
                    processed[dataset.sgid].setdefault(ExternalWMSDistribution, set()).add(
                        ljs.layer_id
                    )
                    if created:
                        log_metrics["distributions.created.wms"] += 1
                    if updated:
                        log_metrics["distributions.updated.wms"] += 1

                    # If the preferred distribution is not set yet, we set it to the WMS
                    # distribution
                    for lang in SUPPORTED_LANGS:
                        if not getattr(dataset, f"preferred_distribution_{lang}"):
                            setattr(dataset, f"preferred_distribution_{lang}", dist)
                    dataset.save()

                if ljs.layertype == "geojson":
                    dist, created, updated = self.import_geojson_distribution(ljs, dataset)
                    processed[dataset.sgid].setdefault(ExternalGeoJSONDistribution, set()).add(
                        ljs.layer_id
                    )
                    if created:
                        log_metrics["distributions.created.geojson"] += 1
                    if updated:
                        log_metrics["distributions.updated.geojson"] += 1

                    # If the preferred distribution is not set yet,
                    # we set it to the GeoJSON distribution. Currently,
                    # layers of type geojson only have a GeoJSON distribution.
                    for lang in SUPPORTED_LANGS:
                        if not getattr(dataset, f"preferred_distribution_{lang}"):
                            setattr(dataset, f"preferred_distribution_{lang}", dist)
                    dataset.save()

                if ljs.tooltip or ljs.searchable:
                    # We also create a Geoadmin Features distribution for layers with tooltip=true
                    dist, created, updated = self.import_api3features_distribution(
                        ljs, dataset, geoadminfeature_dataservice
                    )
                    processed[dataset.sgid].setdefault(
                        ExternalGeoadminFeaturesDistribution, set()
                    ).add(ljs.layer_id)
                    if created:
                        log_metrics["distributions.created.api3feature"] += 1
                    if updated:
                        log_metrics["distributions.updated.api3feature"] += 1

        for sgid, types in processed.items():
            dataset = Dataset.objects.get(sgid=sgid)

            obsolete_types = dataset.distribution_set.not_instance_of(*types).filter(
                data_source=Distribution.DataSource.BOD_LAYERS_JS
            )
            obsolete_ids = [
                dist
                for dist_cls, layer_ids in types.items()
                for dist in dataset.distribution_set.instance_of(dist_cls)
                .filter(data_source=Distribution.DataSource.BOD_LAYERS_JS)
                .exclude(
                    Q.create(
                        children=[Q(external_ids__contains=[{"id": i}]) for i in layer_ids],
                        connector=Q.OR,
                    )
                )
            ]
            if obsolete := [*obsolete_types, *obsolete_ids]:
                if options["clean"]:
                    for distribution in obsolete:
                        self.print_warning(f"Removing obsolete distribution {distribution}")
                        distribution.delete()
                else:
                    self.print_warning(
                        f"Obsolete distribution found: {', '.join(str(d) for d in obsolete)}"
                    )
                log_metrics["distributions.removed"] += len(obsolete)

        self.print_success(f"Distribution import completed. Metrics: {log_metrics}")

    def import_wmts_distribution(
        self, ljs: LayersJSImport, dataset: Dataset, wmts_dataservice: WMTSDataservice
    ) -> tuple[Distribution, bool, bool]:
        self.print(f"Importing WMTS Distribution for layer_id {ljs.layer_id}")

        dist, created = ExternalWMTSDistribution.objects.get_or_create(
            dataset=dataset,
            external_ids__contains=[{"id": ljs.layer_id}],
            defaults={
                "sgid": distribution_sgid_from_dataset_sgid(dataset.sgid),
                "data_source": Distribution.DataSource.BOD_LAYERS_JS,
                "supported_languages": ["de", "fr", "en", "it", "rm"],
                "external_ids": [
                    {
                        "source": Distribution.DataSource.BOD_LAYERS_JS,
                        "id": ljs.layer_id,
                    }
                ],
            },
        )

        values = {
            "dataservice": wmts_dataservice,
            "title_de": dataset.title_de,
            "title_fr": dataset.title_fr,
            "title_it": dataset.title_it,
            "title_en": dataset.title_en,
            "title_rm": dataset.title_rm,
            "description_de": dataset.description_de,
            "description_fr": dataset.description_fr,
            "description_it": dataset.description_it,
            "description_en": dataset.description_en,
            "description_rm": dataset.description_rm,
        }

        # opacity must be between 0 (excluded) and 1 (included)
        if ljs.opacity and ljs.opacity <= 1 and ljs.opacity > 0:
            values["opacity"] = ljs.opacity

        updated = False
        for attribute, value in values.items():
            if getattr(dist, attribute) != value:
                updated = True
                setattr(dist, attribute, value)

        if updated:
            dist.save()

        return dist, created, updated

    def import_wms_distribution(
        self, ljs: LayersJSImport, dataset: Dataset, wms_dataservice: WMSDataservice
    ) -> tuple[Distribution, bool, bool]:
        self.print(f"Importing WMS Distribution for layer_id {ljs.layer_id}")

        dist, created = ExternalWMSDistribution.objects.get_or_create(
            dataset=dataset,
            external_ids__contains=[{"id": ljs.layer_id}],
            defaults={
                "sgid": distribution_sgid_from_dataset_sgid(dataset.sgid),
                "data_source": Distribution.DataSource.BOD_LAYERS_JS,
                "external_ids": [
                    {
                        "source": Distribution.DataSource.BOD_LAYERS_JS,
                        "id": ljs.layer_id,
                    }
                ],
                "supported_languages": ["de", "fr", "en", "it", "rm"],
            },
        )

        values = {
            "dataservice": wms_dataservice,
            "title_de": dataset.title_de,
            "title_fr": dataset.title_fr,
            "title_it": dataset.title_it,
            "title_en": dataset.title_en,
            "title_rm": dataset.title_rm,
            "description_de": dataset.description_de,
            "description_fr": dataset.description_fr,
            "description_it": dataset.description_it,
            "description_en": dataset.description_en,
            "description_rm": dataset.description_rm,
        }

        # opacity must be between 0 (excluded) and 1 (included)
        if ljs.opacity and ljs.opacity <= 1 and ljs.opacity > 0:
            values["opacity"] = ljs.opacity

        if ljs.wms_gutter:
            values["gutter"] = ljs.wms_gutter

        updated = False
        for attribute, value in values.items():
            if getattr(dist, attribute) != value:
                updated = True
                setattr(dist, attribute, value)

        if updated:
            dist.save()

        return dist, created, updated

    def import_geojson_distribution(
        self, ljs: LayersJSImport, dataset: Dataset
    ) -> tuple[Distribution, bool, bool]:
        self.print(f"Importing GeoJSON Distribution for layer_id {ljs.layer_id}")

        dist, created = ExternalGeoJSONDistribution.objects.get_or_create(
            dataset=dataset,
            external_ids__contains=[{"id": ljs.layer_id}],
            defaults={
                "sgid": distribution_sgid_from_dataset_sgid(dataset.sgid),
                "data_source": Distribution.DataSource.BOD_LAYERS_JS,
                "external_ids": [
                    {
                        "source": Distribution.DataSource.BOD_LAYERS_JS,
                        "id": ljs.layer_id,
                    }
                ],
                "geojson_url_de": ljs.geojson_url_de,
                "supported_languages": ["de", "fr", "en", "it", "rm"],
            },
        )

        values = {
            "title_de": dataset.title_de,
            "title_fr": dataset.title_fr,
            "title_it": dataset.title_it,
            "title_en": dataset.title_en,
            "title_rm": dataset.title_rm,
            "description_de": dataset.description_de,
            "description_fr": dataset.description_fr,
            "description_it": dataset.description_it,
            "description_en": dataset.description_en,
            "description_rm": dataset.description_rm,
            "geojson_url_de": ljs.geojson_url_de,
            "geojson_url_fr": ljs.geojson_url_fr,
            "geojson_url_it": ljs.geojson_url_it,
            "geojson_url_en": ljs.geojson_url_en,
            "geojson_url_rm": ljs.geojson_url_rm,
            "style_url": None,
        }

        # For now we have maplibre style files for each geojson layer locally.
        # We use the layer_id to match the style file name during distribution import.
        # The style files are uploaded to the correct location on s3 during export.
        style_dir = Path(apps.get_app_config("distribution").path) / "styles"
        style_exists = False
        for style_file in style_dir.iterdir():
            if str(style_file.name).startswith(ljs.layer_id):
                values["style_url"] = f"{settings.OAS_PATH_PREFIX}/{style_file.name}"
                style_exists = True
                self.print(f"Found style {style_file.name} for layer_id {ljs.layer_id}")
                break
        if not style_exists:
            self.print_warning(f"No style found for layer_id {ljs.layer_id}")

        values.update(self.get_geojson_legends(ljs.layer_id))

        updated = False
        for attribute, value in values.items():
            if getattr(dist, attribute) != value:
                updated = True
                setattr(dist, attribute, value)

        if updated:
            dist.save()

        return dist, created, updated

    def get_geojson_legends(self, layer_id: str) -> dict[str, str | None]:
        """Return the legend URL per language, or None if no legend exists for that language."""
        legends: dict[str, str | None] = {}
        geojson_legend_url_template = (
            "https://api3.geo.admin.ch/static/images/legends/{layer_id}_{lang}.png"
        )
        for lang in SUPPORTED_LANGS:
            url = geojson_legend_url_template.format(layer_id=layer_id, lang=lang)
            legends[f"geojson_legend_{lang}"] = url
        return legends

    def import_api3features_distribution(
        self,
        ljs: LayersJSImport,
        dataset: Dataset,
        geoadminfeature_dataservice: GeoadminFeaturesDataservice,
    ) -> tuple[Distribution, bool, bool]:
        self.print(f"Importing Geoadmin Features Distribution for layer_id {ljs.layer_id}")

        dist, created = ExternalGeoadminFeaturesDistribution.objects.get_or_create(
            dataset=dataset,
            external_ids__contains=[{"id": ljs.layer_id}],
            defaults={
                "sgid": distribution_sgid_from_dataset_sgid(dataset.sgid),
                "data_source": Distribution.DataSource.BOD_LAYERS_JS,
                "external_ids": [
                    {
                        "source": Distribution.DataSource.BOD_LAYERS_JS,
                        "id": ljs.layer_id,
                    }
                ],
                "supported_languages": ["de", "fr", "en", "it", "rm"],
            },
        )

        values = {
            "dataservice": geoadminfeature_dataservice,
            "title_de": "Geoadmin Features",
            "title_fr": "Geoadmin Features",
            "title_it": "Geoadmin Features",
            "title_en": "Geoadmin Features",
            "title_rm": "Geoadmin Features",
            "meta_information": True,
            # Note: This information is not reliable in the layers_js table. There are
            # layers with searchable=true that return 404 for search requests on ../SearchServer
            # with `type=features`, which indicates that they are not actually queryable.
            "queryable": ljs.searchable,
            # Note: This distribution is only created if tooltip=true in layers_js
            # so this automatically means the layer is 'renderable' (i.e. has a html tooltip),
            # but we set it explicitly here for clarity.
            "renderable": ljs.tooltip,
        }

        updated = False
        for attribute, value in values.items():
            if getattr(dist, attribute) != value:
                updated = True
                setattr(dist, attribute, value)

        if updated:
            dist.save()

        return dist, created, updated

    # ##########################################################################
    def import_concepts(self, *args: Any, **options: Any) -> None:  # noqa: ARG002, C901
        """Imports concepts from the harvest table.

        Processes all datasets that:

        - originate from the BOD source, and
        - have a corresponding concept entry in the harvest table.

        For each matching dataset:

        1. Retrieve the harvested concept list from DynamoDB.
        2. Process each harvested concept:
        - Create the thesaurus if not yet existing.
        - Create the concept if not yet existing.
        3. Replace the dataset's concept associations with the harvested concepts.

        """

        self.print_success("Importing concepts")

        dynamodb_client: DynamoDBClient = self.session.client(
            "dynamodb", region_name="eu-central-1"
        )

        log_metrics = {
            "concepts.datasets_processed": 0,
            "concepts.thesaurus_created": 0,
            "concepts.concepts_created": 0,
            "concepts.datasets_updated": 0,
        }

        query = Dataset.objects.filter(data_source=Dataset.DataSource.BOD_DATASET)
        for dataset in query.iterator():
            self.print(f"Processing {dataset}")
            log_metrics["concepts.datasets_processed"] += 1

            dataset_ids = [
                entry["id"]
                for entry in dataset.external_ids
                if entry["source"] == Dataset.DataSource.BOD_DATASET
            ]
            if len(dataset_ids) == 0:
                self.print_warning(f"Dataset {dataset} has no external id")
                continue
            if len(dataset_ids) > 1:
                self.print_warning(f"Dataset {dataset} has multiple external ids, using the first")
            dataset_id = dataset_ids[0]

            response = dynamodb_client.get_item(
                TableName=f"harvest-keywords-{options['target_env']}",
                Key={"dataset_id": {"S": dataset_id}},
            )
            item = response.get("Item")

            if not item:
                self.print(f"Dataset {dataset} has no keyword harvest table entry")
                continue

            try:
                keywords = KeywordList.from_dynamodb_item(item)
            except ParsingError as e:
                self.print_error("Failed to parse keyword list for dataset %s: %s", dataset, e)
                continue

            concepts = set()
            for keyword in keywords.keywords:
                if not keyword.thesaurus_id or not keyword.concept:
                    continue

                thesaurus, created = Thesaurus.objects.get_or_create(
                    thesaurus_id=keyword.thesaurus_id
                )
                if created:
                    self.print(f"Added thesaurus {thesaurus}")
                    log_metrics["concepts.thesaurus_created"] += 1
                concept, created = Concept.objects.get_or_create(
                    thesaurus=thesaurus,
                    concept_id=keyword.concept,
                    defaults={
                        "label_de": keyword.translation_de,
                        "label_fr": keyword.translation_fr,
                        "label_en": keyword.translation_en,
                        "label_it": keyword.translation_it,
                        "label_rm": keyword.translation_rm,
                    },
                )
                if created:
                    self.print(f"Added concept {concept.concept_id} to thesaurus {thesaurus}")
                    log_metrics["concepts.concepts_created"] += 1
                concepts.add(concept)

            # Replace dataset concepts, but keep the eCH-0166 concepts (harvested somewhere else)
            concepts = concepts | set(
                dataset.concepts.filter(thesaurus__thesaurus_id=ECH0166_THESAURUS_ID).all()
            )
            if set(dataset.concepts.all()) != concepts:
                dataset.concepts.set(concepts)
                log_metrics["concepts.datasets_updated"] += 1

        self.print_success(f"Concept import completed. Metrics: {log_metrics}")

    # ##########################################################################
    def import_contacts(self, *args: Any, **options: Any) -> None:  # noqa: ARG002, C901, PLR0912, PLR0915
        """Imports contacts from the harvest table.

        Processes all datasets that:

        - originate from the BOD source, and
        - have a corresponding entry in the harvest table.

        For each matching dataset:

        1. Remove all existing dataset-contact associations.
        2. Process each harvested contact:
        - If a valid contact mapping exists, reuse the mapped contact.
        - Otherwise, try to find an existing contact where:
            - the organization matches one of the provided organization names or abbreviations, and
            - the contact matches the harvested position name.
        - If no matching contact is found, create a new contact.
        3. Assign the contact to the dataset using the harvested role.

        """

        self.print_success("Importing contacts")

        dynamodb_client: DynamoDBClient = self.session.client(
            "dynamodb", region_name="eu-central-1"
        )

        mappings = DatasetToContactMapping.table()

        log_metrics = {
            "contacts.datasets_processed": 0,
            "contacts.contacts_created": 0,
            "contacts.contacts_conflicted": 0,
            "contacts.datasets_updated": 0,
        }

        query = Dataset.objects.filter(data_source=Dataset.DataSource.BOD_DATASET)
        for dataset in query.iterator():
            self.print(f"Processing {dataset}")
            log_metrics["contacts.datasets_processed"] += 1

            dataset_ids = [
                entry["id"]
                for entry in dataset.external_ids
                if entry["source"] == Dataset.DataSource.BOD_DATASET
            ]
            if len(dataset_ids) == 0:
                self.print_warning(f"Dataset {dataset} has no external id")
                continue
            if len(dataset_ids) > 1:
                self.print_warning(f"Dataset {dataset} has multiple external ids, using the first")
            dataset_id = dataset_ids[0]

            response = dynamodb_client.get_item(
                TableName=f"harvest-contacts-{options['target_env']}",
                Key={"dataset_id": {"S": dataset_id}},
            )
            item = response.get("Item")

            if not item:
                self.print(f"Dataset {dataset} has no contact harvest table entry")
                continue

            try:
                item_contacts = ContactList.from_dynamodb_item(item)
            except ParsingError as e:
                self.print_error("Failed to parse contact list for dataset %s: %s", dataset, e)
                continue

            dataset.legacy_contacts = item_contacts.model_dump().get("contacts")
            dataset.save()

            DatasetToContact.objects.filter(dataset=dataset).delete()
            for item_contact in item_contacts.contacts:
                role = item_contact.role
                emails = item_contact.contact_electronic_mail_addresses

                online_resource = None
                if item_contact.online_resources:
                    online_resource = item_contact.online_resources[0]
                    if len(item_contact.online_resources) > 1:
                        self.print_warning(
                            f"{dataset}: {role} contains multiple online resources, "
                            "using first entry"
                        )

                country = item_contact.contact_country
                country = country if country and len(country) == 2 else None  # noqa:PLR2004
                if item_contact.contact_country and not country:
                    self.print_warning(
                        f"{dataset}: {role} contains invalid country code "
                        f"{item_contact.contact_country}"
                    )

                contact, _ = mappings[role].match(dataset_id) if role in mappings else (None, None)
                if not contact:
                    organization = self.find_organization(
                        abbreviation_de=item_contact.org_acronym_de,
                        abbreviation_fr=item_contact.org_acronym_fr,
                        name_de=item_contact.org_name_de,
                        name_fr=item_contact.org_name_fr,
                    )

                    if not organization:
                        self.print_warning(f"{dataset}: organization for {role} not found")
                        continue

                    contact = self.find_contact(
                        organization=organization,
                        name_de=item_contact.position_name_de,
                        name_fr=item_contact.position_name_fr,
                    )

                if contact:
                    if any(
                        (
                            contact.name_de != item_contact.position_name_de,
                            contact.name_fr != item_contact.position_name_fr,
                            contact.name_en != item_contact.position_name_en,
                            contact.name_it != item_contact.position_name_it,
                            contact.name_rm != item_contact.position_name_rm,
                            contact.emails != emails,
                            contact.phone != item_contact.contact_voice,
                            contact.address_administrative_area
                            != item_contact.contact_administrative_area,
                            contact.address_delivery_point != item_contact.contact_delivery_point,
                            contact.address_postal_code != item_contact.contact_postal_code,
                            contact.address_city != item_contact.contact_city,
                            contact.address_country != country,
                            contact.url_de != getattr(online_resource, "url_de", None),
                            contact.url_fr != getattr(online_resource, "url_fr", None),
                            contact.url_en != getattr(online_resource, "url_en", None),
                            contact.url_it != getattr(online_resource, "url_it", None),
                            contact.url_rm != getattr(online_resource, "url_rm", None),
                        )
                    ):
                        self.print_warning(
                            f"{dataset}: Existing contact {contact} for {role} differs"
                        )
                        log_metrics["contacts.contacts_conflicted"] += 1
                else:
                    self.print(f"Creating contact for organization {organization}")
                    log_metrics["contacts.contacts_created"] += 1
                    contact = Contact.objects.create(
                        organization=organization,
                        data_source=Contact.DataSource.GEOCAT,
                        name_de=item_contact.position_name_de,
                        name_fr=item_contact.position_name_fr,
                        name_en=item_contact.position_name_en,
                        name_it=item_contact.position_name_it,
                        name_rm=item_contact.position_name_rm,
                        emails=emails,
                        phone=item_contact.contact_voice,
                        address_administrative_area=item_contact.contact_administrative_area,
                        address_delivery_point=item_contact.contact_delivery_point,
                        address_postal_code=item_contact.contact_postal_code,
                        address_city=item_contact.contact_city,
                        address_country=country,
                        url_de=getattr(online_resource, "url_de", None),
                        url_fr=getattr(online_resource, "url_fr", None),
                        url_en=getattr(online_resource, "url_en", None),
                        url_it=getattr(online_resource, "url_it", None),
                        url_rm=getattr(online_resource, "url_rm", None),
                    )

                DatasetToContact.objects.create(dataset=dataset, contact=contact, role=role)
                log_metrics["contacts.datasets_updated"] += 1

        self.print_success(f"Contact import completed. Metrics: {log_metrics}")

    def find_organization(
        self,
        abbreviation_de: str | None,
        abbreviation_fr: str | None,
        name_de: str | None,
        name_fr: str | None,
    ) -> Organization | None:
        """Find an organization which best matches the given abbreviations or name.

        Returns None if none found.
        """

        query = Q()
        if abbreviation_de:
            query |= Q(abbreviation_de=abbreviation_de)
        if abbreviation_fr:
            query |= Q(abbreviation_fr=abbreviation_fr)
        if name_de:
            query |= Q(name_de__icontains=name_de)
        if name_fr:
            query |= Q(name_fr__icontains=name_fr)

        if not query.children:
            return None

        return Organization.objects.filter(query).first()

    def find_contact(
        self,
        organization: Organization,
        name_de: str | None,
        name_fr: str | None,
    ) -> Contact | None:
        """Find a contact which best matches the given names.

        Returns None if none found but a name was given. If no name was given, returns any contact
        of the given organization with no name (default contact)."""

        if name_de or name_fr:
            query = Q()
            if name_de:
                query |= Q(name_de=name_de)
            if name_fr:
                query |= Q(name_fr=name_fr)
            query &= Q(organization=organization)

            return Contact.objects.filter(query).first()

        return Contact.objects.filter(
            (Q(name_de__isnull=True) | Q(name_de="")) & (Q(name_fr__isnull=True) | Q(name_fr=""))
        ).first()
