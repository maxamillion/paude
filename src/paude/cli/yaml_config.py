"""YAML config file support for CLI defaults."""

from __future__ import annotations

import warnings
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

import typer
import yaml
from click.core import ParameterSource


@dataclass
class CliDefaults:
    """CLI parameter defaults loaded from a YAML config file."""

    backend: str | None = None
    agent: str | None = None
    yolo: bool | None = None
    git: bool | None = None
    rebuild: bool | None = None
    allowed_domains: list[str] | None = None
    args: str | None = None
    pvc_size: str | None = None
    storage_class: str | None = None
    openshift_context: str | None = None
    openshift_namespace: str | None = None
    credential_timeout: int | None = None
    platform: str | None = None


# Fields excluded from YAML config (ephemeral/session-specific)
_EXCLUDED_KEYS = frozenset({"dry_run", "verbose", "name", "config"})

# Map from YAML key to expected type for validation
_BOOL_FIELDS = frozenset({"yolo", "git", "rebuild"})
_INT_FIELDS = frozenset({"credential_timeout"})
_STR_FIELDS = frozenset({
    "backend", "agent", "args", "pvc_size",
    "storage_class", "openshift_context", "openshift_namespace", "platform",
})
_LIST_FIELDS = frozenset({"allowed_domains"})

_VALID_KEYS = frozenset(f.name for f in fields(CliDefaults))


def load_cli_defaults(config_path: Path) -> CliDefaults:
    """Load CLI defaults from a YAML config file.

    Raises typer.Exit on file not found or invalid YAML.
    Warns on unknown keys.
    """
    if not config_path.exists():
        typer.echo(
            f"Error: Config file not found: {config_path}", err=True
        )
        raise typer.Exit(1)

    try:
        raw = yaml.safe_load(config_path.read_text())
    except yaml.YAMLError as e:
        typer.echo(f"Error: Invalid YAML in {config_path}: {e}", err=True)
        raise typer.Exit(1) from None

    if raw is None:
        return CliDefaults()

    if not isinstance(raw, dict):
        typer.echo(
            f"Error: Config file must be a YAML mapping, got {type(raw).__name__}",
            err=True,
        )
        raise typer.Exit(1)

    # Warn on unknown keys
    for key in raw:
        if key in _EXCLUDED_KEYS:
            warnings.warn(
                f"Config key '{key}' is not supported in YAML config "
                f"(ephemeral/session-specific option)",
                UserWarning,
                stacklevel=2,
            )
        elif key not in _VALID_KEYS:
            warnings.warn(
                f"Unknown config key '{key}' (possible typo?)",
                UserWarning,
                stacklevel=2,
            )

    # Validate and extract values
    kwargs: dict[str, Any] = {}
    for key in _VALID_KEYS:
        if key not in raw:
            continue
        value = raw[key]
        if value is None:
            continue

        if key in _BOOL_FIELDS:
            if not isinstance(value, bool):
                typer.echo(
                    f"Error: Config key '{key}' must be a boolean, "
                    f"got {type(value).__name__}",
                    err=True,
                )
                raise typer.Exit(1)
        elif key in _INT_FIELDS:
            if not isinstance(value, int) or isinstance(value, bool):
                typer.echo(
                    f"Error: Config key '{key}' must be an integer, "
                    f"got {type(value).__name__}",
                    err=True,
                )
                raise typer.Exit(1)
        elif key in _STR_FIELDS:
            if not isinstance(value, str):
                typer.echo(
                    f"Error: Config key '{key}' must be a string, "
                    f"got {type(value).__name__}",
                    err=True,
                )
                raise typer.Exit(1)
        elif key in _LIST_FIELDS:
            if not isinstance(value, list) or not all(
                isinstance(v, str) for v in value
            ):
                typer.echo(
                    f"Error: Config key '{key}' must be a list of strings",
                    err=True,
                )
                raise typer.Exit(1)

        kwargs[key] = value

    return CliDefaults(**kwargs)


# Map from YAML field name to CLI parameter name (where they differ)
_YAML_TO_CLI: dict[str, str] = {
    "args": "claude_args",
}


def apply_yaml_defaults(
    ctx: typer.Context,
    defaults: CliDefaults,
) -> dict[str, Any]:
    """Return a dict of parameter values with YAML defaults applied.

    For each field in CliDefaults, if the CLI parameter was not explicitly
    set on the command line, substitute the YAML value (if not None).
    """
    result: dict[str, Any] = {}

    for field in fields(defaults):
        yaml_value = getattr(defaults, field.name)
        cli_param_name = _YAML_TO_CLI.get(field.name, field.name)

        source = ctx.get_parameter_source(cli_param_name)
        if source != ParameterSource.COMMANDLINE and yaml_value is not None:
            result[cli_param_name] = yaml_value
        else:
            result[cli_param_name] = ctx.params.get(cli_param_name)

    return result
