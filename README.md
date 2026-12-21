# service-control

| Branch | Status |
|--------|-----------|
| develop | ![Build Status](https://codebuild.eu-central-1.amazonaws.com/badges?uuid=eyJlbmNyeXB0ZWREYXRhIjoia2xnRW0xR0wwSm10aFp4UTJJRmRKUEl0blFzZ0RQelFXczFZRnQzVlVrcTBMSUFMdjIxYnZqZXdlQjlqMXBXSlV2V3dPSEFjclEydDZ2QVFsTU5hTDhFPSIsIml2UGFyYW1ldGVyU3BlYyI6IlpxZ2l4b0tncFJqVHpwRnIiLCJtYXRlcmlhbFNldFNlcmlhbCI6MX0%3D&branch=develop) [![codecov-develop](https://codecov.io/gh/swissgeo/service-control/branch/develop/graph/badge.svg)](https://codecov.io/gh/swissgeo/service-control) |
| main | ![Build Status](https://codebuild.eu-central-1.amazonaws.com/badges?uuid=eyJlbmNyeXB0ZWREYXRhIjoia2xnRW0xR0wwSm10aFp4UTJJRmRKUEl0blFzZ0RQelFXczFZRnQzVlVrcTBMSUFMdjIxYnZqZXdlQjlqMXBXSlV2V3dPSEFjclEydDZ2QVFsTU5hTDhFPSIsIml2UGFyYW1ldGVyU3BlYyI6IlpxZ2l4b0tncFJqVHpwRnIiLCJtYXRlcmlhbFNldFNlcmlhbCI6MX0%3D&branch=main) [![codecov-main](https://codecov.io/gh/swissgeo/service-control/branch/main/graph/badge.svg)](https://codecov.io/gh/swissgeo/service-control) |

## Table of Content

- [Table of Content](#table-of-content)
- [Summary Of The Project](#summary-of-the-project)
- [Logging Standard Django Management Commands](#logging-standard-django-management-commands)
- [Local Development](#local-development)
  - [Dependencies](#dependencies)
  - [Setup](#setup)
  - [Pre-Commit Hooks](#pre-commit-hooks)
  - [Using the Admin UI](#using-the-admin-ui)
  - [Updating Packages](#updating-packages)
  - [Running Tests In Parallel](#running-tests-in-parallel)
  - [Visual Studio Code Integration](#visual-studio-code-integration)
    - [Debug from Visual Studio Code](#debug-from-visual-studio-code)
    - [Run Tests From Within Visual Studio Code](#run-tests-from-within-visual-studio-code)
- [Importing Data](#importing-data)
  - [Importing from Harvest Tables](#importing-from-harvest-tables)
  - [Importing from geodienste.ch](#importing-from-geodienstech)
  - [Importing eCH-0166 concepts from geocat.ch](#importing-ech-0166-concepts-from-geocatch)
- [Exporting To OpenSearch](#exporting-to-opensearch)
  - [Atomic Replacement Without Downtime](#atomic-replacement-without-downtime)
  - [Index Structure](#index-structure)
  - [Managing Indices](#managing-indices)
  - [Inspecting The Documents With --dump](#inspecting-the-documents-with---dump)
  - [Running Against A Cluster](#running-against-a-cluster)
  - [Options](#options)
- [Cognito](#cognito)
  - [Local Cognito](#local-cognito)
- [User management](#user-management)
- [OTEL](#otel)
  - [Environment Variables](#environment-variables)
  - [Adding a New Instrumentation](#adding-a-new-instrumentation)
  - [Log Correlation](#log-correlation)
  - [Sampling](#sampling)
  - [Local Telemetry](#local-telemetry)
- [Type Checking](#type-checking)
  - [Library Types](#library-types)

## Summary Of The Project

`service-control` provides and manages the verified permissions.  TBC

## Logging Standard Django Management Commands

This project uses a modified `manage.py` that supports redirecting the output of the standard
Django management commands to the logger. For this, simply add `--redirect-std-to-logger`, e.g.:

```bash
app/manage.py migrate --redirect-std-to-logger
```

## Local Development

### Dependencies

Prerequisites on host for development and build:

- python version 3.15
- [uv](https://docs.astral.sh/uv/getting-started/installation/)
- `docker` and `docker compose`

### Setup

To create and activate a virtual Python environment with all dependencies installed:

```bash
make setup
```

Then run the server

```bash
make serve
```

To seed local development test data (cognito users, organizations and user-role assignments):

```bash
make seed-local-testdata
```

To reset existing seeded users/organizations and re-apply the seed from scratch:

```bash
make reset-local-testdata
```

### Pre-Commit Hooks

This project uses pre-commit hooks to lint and type-check before committing. Pre-commits hooks can
either be bypassed entirely with the `--no-verify` option (`git commit --no-verify ...`), or
individually using the `SKIP` environment variable (`SKIP=lint git commit ...`).

### Using the Admin UI

`service-control` authenticates using an OAuth2 proxy which simply sets some headers. To locally use
the admin UI during development, you can use the local nginx proxy, which runs at http://localhost:8000
and automatically adds these headers.

Alternatively, you can use a browser plugin such as https://mybrowseraddon.com/modify-header-value.html.
What you need are the following headers:

- `X-Auth-Request-User`: any user name or ID
- `X-Auth-Request-Preferred-Username`: any user name
- `X-Auth-Request-Email`: any e-mail address
- `X-Auth-Request-Groups`: the value of OAUTH2_PROXY_DJANGO_ADMIN_GROUPS

### Updating Packages

All packages used in production are pinned to a major version. Automatically updating these packages
will use the latest minor (or patch) version available. Packages used for development, on the other
hand, are not pinned unless they need to be used with a specific version of a production package
(for example, boto3-stubs for boto3).

To update the packages to the latest minor/compatible versions, run:

```bash
uv sync --upgrade
```

To see what major/incompatible releases would be available, run:

```bash
uv pip list --outdated
```

To update packages to a new major release, run:

```bash
uv add logging-utilities~=5.0
```

### Running Tests In Parallel

Run tests with, for example, 16 workers:

```bash
pytest -n 16
```

### Visual Studio Code Integration

There are some possibilities to debug this codebase from within visual studio code.

#### Debug from Visual Studio Code

Start the server with `make serve-debug`. The bootup will wait with the execution until the debugger
is attached, which can most easily done by hitting F5.

#### Run Tests From Within Visual Studio Code

The unit tests can also be invoked inside vs code directly (beaker icon).
To do this you need to have the following settings either in
`.vscode/settings.json` or in your workspace settings:

```json
  "python.testing.pytestArgs": [
    "app"
  ],
  "python.testing.unittestEnabled": false,
  "python.testing.pytestEnabled": true,
```

You can also create this file interactively via menu "Python: Configure Tests"
in the Command Palette (Ctrl+Shift+P).

For the automatic test discovery to work, make sure that vs code has the Python
interpreter of your venv selected (`.venv/bin/python`).
You can change the Python interpreter via menu "Python: Select Interpreter"
in the Command Palette.

## Importing Data

### Importing from Harvest Tables

To import swisstopo data from the harvest tables, run:

```bash
aws sso login --profile swisstopo-swissgeo

app/manage.py loaddata app/fixtures/dataservice.json
app/manage.py loaddata app/fixtures/mapping.json
app/manage.py import_harvest_tables --organizations --datasets --distributions --concepts --contacts --profile swisstopo-swissgeo --target-env prod
app/manage.py sync_from_capabilities --stac
```

To import from

- INT, use `swisstopo-swissgeo` profile and `--target-env int`
- DEV, use `swisstopo-swissgeo-dev` profile and `--target-env dev`

### Attribute Name Test Fixtures

For testing, two fixtures contain an organization, an attribution, a dataset, dataservices and
distributions (one per type) whose attribute values are set to the attribute names:

- `app/fixtures/attribute_names_natural.json`: values are the plain attribute names (e.g.
  `geocat_id` = `"geocat_id"`). Localized texts contain descriptive content in the respective
  language prefixed with the model name instead (e.g. `title_short_de` =
  `"Dataset: Deutscher Kurztitel"`). sgids end with `-attribute-names-natural`.
- `app/fixtures/attribute_names_technical.json`: values are the technical attribute names
  prefixed with the model name (e.g. `title_short_de` = `"dataset.title_short_de"`). sgids end
  with `-attribute-names-technical`.

Load them with:

```bash
app/manage.py loaddata app/fixtures/dataservice.json  # or dataservice_<env>.json
app/manage.py loaddata app/fixtures/attribute_names_natural.json
app/manage.py loaddata app/fixtures/attribute_names_technical.json
```

These fixtures are meant for local, DEV and INT only, never load them on PROD. Loading them
repeatedly is safe, the records are matched by their sgid.

### Importing from geodienste.ch

To import geodienste data from the API, run:

```bash
app/manage.py loaddata app/fixtures/mapping.json
app/manage.py import_geodienste --organizations --contacts --datasets --concepts --distributions
```

To import from INT or DEV, you need to manually download the files and place them in a directory since the are behind a HTTP Basic Auth.

```bash
mkdir services
curl "https://{url}/info/services.json?language=de" > services/services_de.json
curl "https://{url}/info/services.json?language=fr" > services/services_fr.json
curl "https://{url}/info/services.json?language=en" > services/services_en.json
curl "https://{url}/info/services.json?language=it" > services/services_it.json
curl "https://{url}/info/viewer_config?language=de" > services/viewer_config_de.json
curl "https://{url}/info/viewer_config?language=fr" > services/viewer_config_fr.json
curl "https://{url}/info/viewer_config?language=en" > services/viewer_config_en.json
curl "https://{url}/info/viewer_config?language=it" > services/viewer_config_it.json
app/manage.py import_geodienste --organizations --contacts --datasets --concepts --distributions --directory services
```

Use

- `int.geodienste.ch` for INT
- `dev2.geodienste.ch` for DEV


### Importing eCH-0166 concepts from geocat.ch

To import the eCH-0166 concepts for all currently defined datasets (with a geocat id set), run:

```bash
app/manage.py loaddata app/fixtures/ech0166.json
app/manage.py app/manage.py import_geocat --ech0166
```

## Exporting To OpenSearch

The `oar_opensearch_export` command builds OGC API Records documents from the database
and indexes them into OpenSearch:

```bash
uv run app/manage.py oar_opensearch_export
```

Every run processes all record types (or those given with `--types`), each written to its own
index:

| Record type     | OpenSearch index         | Source model   |
| --------------- | ------------------------ | -------------- |
| `services`      | `geoadmin-services`      | `Dataservice`  |
| `datasets`      | `swissgeo-catalog`       | `Dataset`      |
| `distributions` | `swissgeo-distributions` | `Distribution` |
| `organizations` | `swissgeo-organizations` | `Organization` |
| `thesauri`      | `swissgeo-thesauri`      | `Thesaurus`    |

With no flags the command always does the full run: it creates the indices and imports the
documents. Pass `--dump` to build the documents without touching OpenSearch at all (see below).

### Atomic Replacement Without Downtime

A full run replaces the whole collection atomically, so searches never see an empty or
half-filled index. The names above are *aliases*, not indices. Each run:

1. creates new timestamped indices (`swissgeo-catalog-20260722153000`);
2. indexes all documents into them, while readers keep using the previous generation;
3. refreshes the new indices so their documents are actually searchable;
4. repoints all aliases in a **single** `_aliases` request, which OpenSearch applies as
   one atomic cluster-state update;
5. deletes superseded indices, keeping the last `--keep-generations` (default 2) for rollback.

Because all aliases move in one request, the cross-index links between datasets, distributions
and services never point at a stale generation. If any document fails to index, the command
aborts *before* the swap, so a broken export can never reach the aliases.

### Index Structure

The index definitions live in
[`opensearch-indexes/`](app/export/management/commands/opensearch-indexes): one
`opensearch-index-mapping-<name>.json` per index, and `opensearch-index-analysis.json` with the
analyzers, which is merged into every index as `settings.analysis`. Change analyzers only there.

Each document holds one complete record per language, next to the shared `id` and `type`:

```json
{"id": "ch.bafu.moose", "type": "Feature", "de": {"record": "..."}, "fr": {}, "it": {}, "rm": {}, "en": {}}
```

This makes a single request return or search any language without a join or an index per language.
The record of a language is returned as it is from `_source`, and German fields use a dedicated
analyzer (compound splitting) that the other languages do not. `service-oa-records` picks the
subtree from the request language, and reads its queryables from `de.properties` of the mapping, so
**all language subtrees must map the same fields**.

The mappings are `dynamic: "strict"`, at the root and on each language object (nested objects
inherit it). The possible settings differ in what happens to a field missing from the mapping:

| `dynamic` | Unknown field                        | Consequence                                                                     |
| --------- | ------------------------------------ | ------------------------------------------------------------------------------- |
| `true`    | added to the mapping and indexed     | A typo or stray field silently becomes part of the schema, with a guessed type  |
| `false`   | kept in `_source`, but never indexed | A typo or misplaced field is silently not searchable: no error, just no results |
| `"strict"`| the document is rejected             | The export aborts before the alias swap and the error names the field           |

Because of that, **every field a document can contain has to be in the mapping**:

- Fields to search, filter or sort on get a real type. Text fields use the `folding` analyzer, or
  `german_decompound`/`german_search` for `de`. Sortable ones add a `sort` keyword subfield.
- Fields that are only returned are `{"enabled": false}`: they stay in `_source`, but OpenSearch
  does not parse them, so they accept any JSON, cost no index space, and `service-oa-records` does
  not advertise them as queryables. This covers the record envelope (`links`, `linkTemplates`,
  `geometry`) and properties such as `contacts`.

To add a field to a record, add it to the export model and to all five language subtrees of the
mapping in the same change. Otherwise the next export fails, leaving the aliases as they are.
`test_documents_and_mappings_cover_each_other` catches this earlier, in both directions, as long as
its fixtures use the new field.

The tests against a real cluster, including one that searches the dumped documents on their mapped
paths, only run when `OPENSEARCH_TEST_URL` is set, for example:

```bash
OPENSEARCH_TEST_URL=http://localhost:9200 uv run pytest app/tests/export
```

### Managing Indices

`oar_opensearch_indexes` inspects and changes what is in the cluster. All subcommands take the
connection options below.

```bash
# The managed generations with the aliases on them; --all for every index in the cluster
uv run app/manage.py oar_opensearch_indexes list
```

**Rolling back a bad export** points aliases back at an older generation in one atomic request.
Without `--to`, an alias moves to the generation before the current one, and running it again goes
further back. To keep the links between the record types consistent, roll back all aliases together:

```bash
uv run app/manage.py oar_opensearch_indexes rollback geoadmin-services swissgeo-catalog \
    swissgeo-distributions swissgeo-organizations swissgeo-thesauri --dry-run
uv run app/manage.py oar_opensearch_indexes rollback swissgeo-catalog \
    --to swissgeo-catalog-20260722153000
```

Check the document counts it reports: a failed export leaves its generation behind until a later
run prunes it, and it looks like any other generation. Empty generations are refused, but a partly
filled one can only be spotted from its count; use `--to` to skip it. A rollback only lasts until
the next export, so suspend the `opensearch-export` CronJob if the cause is not fixed yet.

**Deleting** is refused, before anything is deleted, for wildcard patterns without
`--allow-wildcard` and for indices still behind an alias without `--force`. `--dry-run` shows the
matches and what would be refused:

```bash
uv run app/manage.py oar_opensearch_indexes delete 'swissgeo-catalog-2026*' --dry-run
uv run app/manage.py oar_opensearch_indexes delete 'swissgeo-catalog-2026*' --allow-wildcard
```

**Renaming** clones the index under the new name, moves its aliases and deletes the original:

```bash
uv run app/manage.py oar_opensearch_indexes rename swissgeo-catalog-20260722153000 my-backup
```

### Inspecting The Documents With --dump

`--dump` writes the generated documents to disk instead of talking to OpenSearch at all, one
JSON file per document, at `<dir>/<index>/<id>.json`. Without a value it writes to the default
`.generated/oar_opensearch_export/`:

```bash
uv run app/manage.py oar_opensearch_export --dump
```

Pass a directory to write there instead:

```bash
uv run app/manage.py oar_opensearch_export --dump /tmp/export
```

This produces, for example:

```text
.generated/oar_opensearch_export/
├── geoadmin-services/
│   └── wms-geoadminch.json
├── swissgeo-catalog/
│   └── ch.bafu.schutzgebiete-luftfahrt.json
└── swissgeo-distributions/
    ├── ch.bafu.schutzgebiete-luftfahrt:wms.json
    └── ch.bafu.schutzgebiete-luftfahrt:wmts.json
```

Each distribution is its own `Feature` document, so the `swissgeo-distributions` index holds
several times as many documents as `swissgeo-catalog`. Field `properties.dataset` holds the
`swissgeo-catalog` id of the dataset the distribution belongs to.

A relative directory is resolved from the current working directory, so run the command from the
repository root. Existing files with the same name are overwritten, but files from an earlier run
are not removed. `.generated/` is git-ignored.

### Running Against A Cluster

Against a local OpenSearch on the default `http://localhost:9200`:

```bash
uv run app/manage.py oar_opensearch_export
```

### Options

| Option              | Default                    | Description                                                                       |
| ------------------- | -------------------------- | --------------------------------------------------------------------------------- |
| `--dump [DIR]`      | `.generated/oar_opensearch_export`                        | Write the documents to `DIR/<index>/<id>.json` instead of talking to OpenSearch at all |
| `--opensearch-url`  | `$OPENSEARCH_URL` or `http://localhost:9200` | OpenSearch endpoint URL                                         |
| `--aws-auth` / `--no-aws-auth` | auto            | Force/disable SigV4 auth (enabled automatically for `https` URLs)                 |
| `--keep-generations`| 2                          | Number of superseded indices to keep after a swap, for rollback                   |
| `--batch-size`      | 500                        | Number of documents per bulk request                                              |

## Cognito

This project uses Amazon Cognito user identity and access management.

### Local Cognito

For local testing the connection to cognito, [cognito-local](https://github.com/jagregory/cognito-local) is used.
`cognito-local` stores all of its data as simple JSON files in its volume (`.volumes/cognito/db/`).

You can also use the AWS CLI together with `cognito-local` by specifying the local endpoint, for example:

```bash
aws --endpoint $COGNITO_ENDPOINT_URL cognito-idp list-users --user-pool-id $COGNITO_POOL_ID
```

To connect to a cognito instance running on AWS using your SSO User modify the client `__init__` to use the local session:

```python
# app/cognito/utils/client.py
class Client:
    """A low level client for managing cognito users and groups."""

    def __init__(self) -> None:
        from boto3 import Session

        session = Session(profile_name="<AWS_PROFILE_NAME>", region_name="<AWS_REGION_NAME>")
        self.user_pool_id = "<USER_POOL_ID>"
        self.client = session.client("cognito-idp")
```

## User management

The standard django `User` model (django.contrib.auth.models) is replaced by the
[CustomUser](./app/user/models.py) model. This model represents human as well as machine users.

Human users must exist in cognito and are created the first time they call service-control with a
valid AccessToken. The RemoteUserBackend (django.contrib.auth.backends) is extended by
[RemoteCustomUserBackend](./app/oauth2_proxy/middleware.py) to also save the cognito username. The
AccessToken uses the cognito user id (sub) as subject and is used as identifier in the
service-control model. Most cognito admin api calls (e.g. AdminUpdateUserAttributes) expect the
cognito username, which is why we also save it in the extended RemoteCustomUserBackend.

Machine users are always created via service-control api that generates a cognito app client. When
a machine user calls the api with an AccessToken, the user already exists and will not be created
by the RemoteCustomUserBackend.

The standard django `Groups` are not used, authorization is done externally via verified permissions.
The only exception is we still use the `is_superuser`/`is_staff` to allow the user to do everything
and log in to the admin UI. For humans these flags (both or none) are set if they are in the cognito
group `OAUTH2_PROXY_DJANGO_ADMIN_GROUPS`. For machine users the flags can be set (via admin ui).

## OTEL

[OpenTelemetry instrumentation](https://opentelemetry.io/docs/concepts/instrumentation/) can be done in many different ways, from fully automated zero-code instrumentation (otel-operator) to purely manual instrumentation.
We use the so called `OTEL programmatical instrumentation` approach where we import the specific instrumentation libraries and initialize them with the instrument() method of each library when serving requests with WSGI and when running management commands.

### Environment Variables

The following env variables can be used to configure OTEL

| Env Variable                                              | Default                    | Description                                                                                                                                          |
| --------------------------------------------------------- | -------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------- |
| OTEL_SDK_DISABLED                                         | false                      | If set to "true", OTEL is disabled. See: https://opentelemetry.io/docs/specs/otel/configuration/sdk-environment-variables/#general-sdk-configuration |
| OTEL_ENABLE_BOTO                                          | false                      | If opentelemetry-instrumentation-botocore should be enabled or not.                                                                                  |
| OTEL_ENABLE_DJANGO                                        | false                      | If opentelemetry-instrumentation-django should be enabled or not.                                                                                    |
| OTEL_ENABLE_PSYCOPG                                       | false                      | If opentelemetry-instrumentation-psycopg should be enabled or not.                                                                                   |
| OTEL_EXPERIMENTAL_RESOURCE_DETECTORS                      |                            | OTEL resource detectors, adding resource attributes to the OTEL output. e.g. `os,process`                                                            |
| OTEL_EXPORTER_OTLP_ENDPOINT                               | http://localhost:4317      | The OTEL Exporter endpoint, e.g. `opentelemetry-kube-stack-gateway-collector.opentelemetry-operator-system:4317`                                     |
| OTEL_EXPORTER_OTLP_HEADERS                                |                            | A list of key=value headers added in outgoing data. https://opentelemetry.io/docs/languages/sdk-configuration/otlp-exporter/#header-configuration    |
| OTEL_EXPORTER_OTLP_INSECURE                               | false                      | If exporter ssl certificates should be checked or not.                                                                                               |
| OTEL_INSTRUMENTATION_HTTP_CAPTURE_HEADERS_SERVER_REQUEST  |                            | A comma separated list of request headers added in outgoing data. Regex supported. Use '.*' for all headers                                          |
| OTEL_INSTRUMENTATION_HTTP_CAPTURE_HEADERS_SERVER_RESPONSE |                            | A comma separated list of request headers added in outgoing data. Regex supported. Use '.*' for all headers                                          |
| OTEL_PYTHON_EXCLUDED_URLS                                 |                            | A comma separated list of url's to exclude, e.g. `checker`                                                                                           |
| OTEL_PYTHON_DJANGO_TRACED_REQUEST_ATTRS                   |                            | A comma separated list of attributes from the django request, e.g. `path_info,content_type`                                                          |
| OTEL_RESOURCE_ATTRIBUTES                                  |                            | A comma separated list of custom OTEL resource attributes, Must contain at least the service-name `service.name=service-shortlink`                   |
| OTEL_TRACES_SAMPLER                                       | parentbased_always_on      | Sampler to be used, see https://opentelemetry-python.readthedocs.io/en/latest/sdk/trace.sampling.html#module-opentelemetry.sdk.trace.sampling.       |
| OTEL_TRACES_SAMPLER_ARG                                   |                            | Optional additional arguments for sampler.                                                                                                           |

### Adding a New Instrumentation

1. Use `uv run --with elastic-opentelemetry edot-bootstrap --action=requirements` to get a list of possible instrumentation libraries
2. Add all or the desired ones to the dependencies in [pyproject.toml](pyproject.toml), e.g. with `uv add`.
3. Add the initialization to [otel.py](app/utils/otel.py) together with a feature flag

### Log Correlation

The OpenTelemetry logging integration automatically injects tracing context into log statements. The following keys are injected into log record objects:

- otelSpanID
- otelTraceID
- otelTraceSampled

Note that although otelServiceName is injected, it will be empty. This is because the logging integration tries to read the service name from the trace provider, but our trace provider instance does not contain this resource attribute.

### Sampling

The python SDK supports ratio based [head sampling](https://opentelemetry.io/docs/concepts/sampling/#head-sampling). To enable, set

- OTEL_TRACES_SAMPLER=parentbased_traceidratio|traceidratio
- and OTEL_TRACES_SAMPLER_ARG=[0.0,1.0]

### Local Telemetry

Local telemetry can be tested by using one of the serve commands that use gunicorn, either 

```bash
make gunicornserve
```

or

```bash
make dockerrun
```

and visiting the Jaeger dashboard at [http://localhost:16686](http://localhost:16686).

## Type Checking

### Library Types

For type-checking, the external library [ty](https://docs.astral.sh/ty) is being used.

Some 3rd party libraries need to have explicit type stubs installed for the type checker
to work. Some of them can be found in [typeshed](https://github.com/python/typeshed). Sometimes dedicated
packages exist, as is the case with [django-stubs](https://pypi.org/project/django-stubs/).

If there aren't any type hints available, they can also be auto-generated with [stubgen](https://mypy.readthedocs.io/en/stable/stubgen.html)
