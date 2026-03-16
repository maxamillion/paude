"""Tests for YAML config file support."""

from __future__ import annotations

import warnings
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import typer
from click.exceptions import Exit as ClickExit

from paude.cli.yaml_config import CliDefaults, apply_yaml_defaults, load_cli_defaults


class TestLoadCliDefaults:
    """Tests for load_cli_defaults."""

    def test_valid_yaml_all_fields(self, tmp_path: Path) -> None:
        """All supported fields are parsed correctly."""
        config = tmp_path / "config.yaml"
        config.write_text(
            """\
backend: openshift
agent: gemini
yolo: true
git: true
rebuild: false
allowed_domains:
  - default
  - .example.com
args: '-p "do the thing"'
pvc_size: 20Gi
storage_class: gp3
openshift_context: my-cluster
openshift_namespace: dev
credential_timeout: 120
platform: linux/amd64
"""
        )
        defaults = load_cli_defaults(config)
        assert defaults.backend == "openshift"
        assert defaults.agent == "gemini"
        assert defaults.yolo is True
        assert defaults.git is True
        assert defaults.rebuild is False
        assert defaults.allowed_domains == ["default", ".example.com"]
        assert defaults.args == '-p "do the thing"'
        assert defaults.pvc_size == "20Gi"
        assert defaults.storage_class == "gp3"
        assert defaults.openshift_context == "my-cluster"
        assert defaults.openshift_namespace == "dev"
        assert defaults.credential_timeout == 120
        assert defaults.platform == "linux/amd64"

    def test_partial_yaml(self, tmp_path: Path) -> None:
        """Only specified fields are set, others remain None."""
        config = tmp_path / "config.yaml"
        config.write_text("yolo: true\nagent: gemini\n")
        defaults = load_cli_defaults(config)
        assert defaults.yolo is True
        assert defaults.agent == "gemini"
        assert defaults.backend is None
        assert defaults.git is None
        assert defaults.allowed_domains is None

    def test_empty_yaml(self, tmp_path: Path) -> None:
        """Empty YAML file returns all-None defaults."""
        config = tmp_path / "config.yaml"
        config.write_text("")
        defaults = load_cli_defaults(config)
        assert defaults == CliDefaults()

    def test_file_not_found(self, tmp_path: Path) -> None:
        """Missing file raises typer.Exit."""
        config = tmp_path / "nonexistent.yaml"
        with pytest.raises(ClickExit):
            load_cli_defaults(config)

    def test_invalid_yaml(self, tmp_path: Path) -> None:
        """Malformed YAML raises typer.Exit."""
        config = tmp_path / "config.yaml"
        config.write_text(":\n  - :\n  invalid: [")
        with pytest.raises(ClickExit):
            load_cli_defaults(config)

    def test_non_mapping_yaml(self, tmp_path: Path) -> None:
        """YAML that parses to a list raises typer.Exit."""
        config = tmp_path / "config.yaml"
        config.write_text("- item1\n- item2\n")
        with pytest.raises(ClickExit):
            load_cli_defaults(config)

    def test_unknown_key_warns(self, tmp_path: Path) -> None:
        """Unknown keys produce a warning."""
        config = tmp_path / "config.yaml"
        config.write_text("yoloo: true\n")
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            load_cli_defaults(config)
            assert len(w) == 1
            assert "Unknown config key 'yoloo'" in str(w[0].message)

    def test_excluded_key_warns(self, tmp_path: Path) -> None:
        """Excluded keys (e.g. dry_run) produce a warning."""
        config = tmp_path / "config.yaml"
        config.write_text("dry_run: true\n")
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            load_cli_defaults(config)
            assert len(w) == 1
            assert "not supported" in str(w[0].message)

    def test_bool_field_type_validation(self, tmp_path: Path) -> None:
        """Non-bool value for bool field raises typer.Exit."""
        config = tmp_path / "config.yaml"
        config.write_text("yolo: yes_please\n")
        with pytest.raises(ClickExit):
            load_cli_defaults(config)

    def test_int_field_type_validation(self, tmp_path: Path) -> None:
        """Non-int value for int field raises typer.Exit."""
        config = tmp_path / "config.yaml"
        config.write_text("credential_timeout: fast\n")
        with pytest.raises(ClickExit):
            load_cli_defaults(config)

    def test_int_field_rejects_bool(self, tmp_path: Path) -> None:
        """Bool value for int field raises typer.Exit (bool is subclass of int)."""
        config = tmp_path / "config.yaml"
        config.write_text("credential_timeout: true\n")
        with pytest.raises(ClickExit):
            load_cli_defaults(config)

    def test_str_field_type_validation(self, tmp_path: Path) -> None:
        """Non-str value for str field raises typer.Exit."""
        config = tmp_path / "config.yaml"
        config.write_text("agent: 42\n")
        with pytest.raises(ClickExit):
            load_cli_defaults(config)

    def test_list_field_type_validation(self, tmp_path: Path) -> None:
        """Non-list value for list field raises typer.Exit."""
        config = tmp_path / "config.yaml"
        config.write_text("allowed_domains: example.com\n")
        with pytest.raises(ClickExit):
            load_cli_defaults(config)

    def test_list_field_non_string_items(self, tmp_path: Path) -> None:
        """List with non-string items raises typer.Exit."""
        config = tmp_path / "config.yaml"
        config.write_text("allowed_domains:\n  - 123\n  - true\n")
        with pytest.raises(ClickExit):
            load_cli_defaults(config)

    def test_null_values_ignored(self, tmp_path: Path) -> None:
        """Explicit null values in YAML are treated as unset."""
        config = tmp_path / "config.yaml"
        config.write_text("agent: null\nyolo: true\n")
        defaults = load_cli_defaults(config)
        assert defaults.agent is None
        assert defaults.yolo is True


class TestApplyYamlDefaults:
    """Tests for apply_yaml_defaults."""

    def _make_ctx(
        self,
        params: dict,
        sources: dict,
    ) -> typer.Context:
        """Create a mock typer.Context with given params and sources."""
        ctx = MagicMock(spec=typer.Context)
        ctx.params = params
        from click.core import ParameterSource

        ctx.get_parameter_source = lambda name: sources.get(
            name, ParameterSource.DEFAULT
        )
        return ctx

    def test_yaml_overrides_default(self) -> None:
        """YAML values override hardcoded defaults."""
        from click.core import ParameterSource

        ctx = self._make_ctx(
            params={"agent": "claude", "yolo": False},
            sources={
                "agent": ParameterSource.DEFAULT,
                "yolo": ParameterSource.DEFAULT,
            },
        )
        defaults = CliDefaults(agent="gemini", yolo=True)
        result = apply_yaml_defaults(ctx, defaults)
        assert result["agent"] == "gemini"
        assert result["yolo"] is True

    def test_cli_overrides_yaml(self) -> None:
        """CLI explicit values override YAML values."""
        from click.core import ParameterSource

        ctx = self._make_ctx(
            params={"agent": "claude", "yolo": True},
            sources={
                "agent": ParameterSource.COMMANDLINE,
                "yolo": ParameterSource.COMMANDLINE,
            },
        )
        defaults = CliDefaults(agent="gemini", yolo=False)
        result = apply_yaml_defaults(ctx, defaults)
        assert result["agent"] == "claude"
        assert result["yolo"] is True

    def test_none_yaml_values_dont_override(self) -> None:
        """None YAML values don't override defaults."""
        from click.core import ParameterSource

        ctx = self._make_ctx(
            params={"agent": "claude", "yolo": False},
            sources={
                "agent": ParameterSource.DEFAULT,
                "yolo": ParameterSource.DEFAULT,
            },
        )
        defaults = CliDefaults()  # all None
        result = apply_yaml_defaults(ctx, defaults)
        assert result["agent"] == "claude"
        assert result["yolo"] is False

    def test_args_mapped_to_claude_args(self) -> None:
        """YAML 'args' field maps to CLI 'claude_args' parameter."""
        from click.core import ParameterSource

        ctx = self._make_ctx(
            params={"claude_args": None},
            sources={"claude_args": ParameterSource.DEFAULT},
        )
        defaults = CliDefaults(args='-p "hello"')
        result = apply_yaml_defaults(ctx, defaults)
        assert result["claude_args"] == '-p "hello"'

    def test_mixed_cli_and_yaml(self) -> None:
        """Mix of CLI-explicit and YAML-defaulted values."""
        from click.core import ParameterSource

        ctx = self._make_ctx(
            params={
                "agent": "claude",
                "yolo": False,
                "git": False,
                "pvc_size": "10Gi",
            },
            sources={
                "agent": ParameterSource.COMMANDLINE,
                "yolo": ParameterSource.DEFAULT,
                "git": ParameterSource.DEFAULT,
                "pvc_size": ParameterSource.DEFAULT,
            },
        )
        defaults = CliDefaults(
            agent="gemini", yolo=True, git=True, pvc_size="20Gi"
        )
        result = apply_yaml_defaults(ctx, defaults)
        # CLI wins
        assert result["agent"] == "claude"
        # YAML wins
        assert result["yolo"] is True
        assert result["git"] is True
        assert result["pvc_size"] == "20Gi"
