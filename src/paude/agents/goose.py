"""Goose agent implementation."""

from __future__ import annotations

from pathlib import Path

from paude.agents.base import AgentConfig, build_environment_from_config
from paude.mounts import resolve_path

_GOOSE_PASSTHROUGH_VARS = [
    "GOOGLE_CLOUD_PROJECT",
    "GOOSE_MODEL",
    "GOOSE_PROVIDER",
]

_GOOSE_PASSTHROUGH_PREFIXES = [
    "CLOUDSDK_AUTH_",
]


class GooseAgent:
    """Goose agent implementation."""

    def __init__(self) -> None:
        self._config = AgentConfig(
            name="goose",
            display_name="Goose",
            process_name="goose",
            session_name="goose",
            install_script=(
                "curl -fsSL https://github.com/block/goose/releases"
                "/download/stable/download_cli.sh | bash"
            ),
            install_dir=".local/bin",
            env_vars={
                "GOOSE_PROVIDER": "google",
                "GOOSE_DISABLE_KEYRING": "1",
            },
            passthrough_env_vars=list(_GOOSE_PASSTHROUGH_VARS),
            passthrough_env_prefixes=list(_GOOSE_PASSTHROUGH_PREFIXES),
            config_dir_name=".config/goose",
            config_file_name=None,
            config_excludes=["/logs"],
            activity_files=[],
            yolo_flag=None,
            clear_command=None,
            extra_domain_aliases=["goose"],
        )

    @property
    def config(self) -> AgentConfig:
        return self._config

    def dockerfile_install_lines(self, container_home: str) -> list[str]:
        lines = [
            "",
            "# Install Goose CLI",
            "USER paude",
            f"WORKDIR {container_home}",
            (
                "RUN curl -fsSL https://github.com/block/goose/releases"
                "/download/stable/download_cli.sh"
                f" | GOOSE_BIN_DIR={container_home}/.local/bin bash"
            ),
            "",
            "# Fix permissions for OpenShift arbitrary UID compatibility",
            "USER root",
            f"RUN chmod -R g+rwX {container_home}",
        ]
        return lines

    def apply_sandbox_config(self, home: str, workspace: str, args: str) -> str:
        yolo_line = ""
        if args and "auto" in args:
            yolo_line = 'export GOOSE_MODE=auto\n'

        return f"""\
#!/bin/bash
# Configure Goose for container environment
mkdir -p "{home}/.config/goose" 2>/dev/null || true

# Write default config if none exists
if [ ! -f "{home}/.config/goose/config.yaml" ]; then
    cat > "{home}/.config/goose/config.yaml" <<'GOOSE_EOF'
GOOSE_TELEMETRY_ENABLED: false
GOOSE_EOF
fi
{yolo_line}"""

    def launch_command(self, args: str) -> str:
        if args:
            return f"goose session {args}"
        return "goose session"

    def host_config_mounts(self, home: Path) -> list[str]:
        mounts: list[str] = []

        # Goose config seed directory (ro)
        goose_dir = home / ".config" / "goose"
        resolved_goose = resolve_path(goose_dir)
        if resolved_goose and resolved_goose.is_dir():
            mounts.extend(["-v", f"{resolved_goose}:/tmp/goose.seed:ro"])

        return mounts

    def build_environment(self) -> dict[str, str]:
        return build_environment_from_config(self._config)
