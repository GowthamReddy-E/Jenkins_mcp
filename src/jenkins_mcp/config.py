"""Configuration loaded from environment variables (or a .env file)."""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="JENKINS_", env_file=".env", extra="ignore")

    url: str
    # Leave both unset for anonymous access (public Jenkins with read access for everyone).
    username: str | None = None
    api_token: SecretStr | None = None
    # TLS: by default the operating system's trust store is used, so company CAs
    # installed by IT (macOS Keychain, Windows cert store, Linux CA bundle) are trusted.
    verify_ssl: bool = True
    ca_bundle: Path | None = None  # optional extra PEM file, e.g. your company's root CA
    timeout: float = 30.0
    # When true, tools that change Jenkins (trigger/stop builds, enable/disable jobs, ...)
    # are not registered at all. Recommended for production instances.
    read_only: bool = False
    # Comma-separated tool groups and/or presets to load, e.g. "triage" or "jobs,builds".
    # Empty = all except opt-in groups. Groups: insights, jobs, builds, pipeline, queue, nodes,
    # views, system, plugins, credentials, access (opt-in). Presets: triage, ops, all (no opt-ins).
    toolsets: str = ""
    # Audit log (JSON lines) of every tool call that changes Jenkins. "off" disables the file
    # (entries still go to the server log on stderr).
    audit_log: str = "~/.jenkins-mcp/audit.jsonl"

    @model_validator(mode="after")
    def _check(self) -> "Settings":
        if bool(self.username) != bool(self.api_token and self.api_token.get_secret_value()):
            raise ValueError(
                "Set both JENKINS_USERNAME and JENKINS_API_TOKEN, or neither (anonymous access)."
            )
        from jenkins_mcp.tools import PRESETS, TOOLSETS  # local import: avoid import cycle

        unknown = set(self.toolset_list) - set(TOOLSETS)
        if unknown:
            raise ValueError(
                f"Unknown JENKINS_TOOLSETS {sorted(unknown)}; groups: {', '.join(TOOLSETS)}; "
                f"presets: {', '.join(PRESETS)}"
            )
        if self.ca_bundle is not None and not self.ca_bundle.is_file():
            raise ValueError(f"JENKINS_CA_BUNDLE file not found: {self.ca_bundle}")
        return self

    @property
    def toolset_list(self) -> list[str]:
        """Selected tool groups with presets expanded (empty list = all groups)."""
        from jenkins_mcp.tools import expand_toolsets  # local import: avoid import cycle

        return expand_toolsets([x.strip().lower() for x in self.toolsets.split(",") if x.strip()])

    @property
    def auth(self) -> tuple[str, str] | None:
        if self.username and self.api_token:
            return (self.username, self.api_token.get_secret_value())
        return None


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
