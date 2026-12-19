"""Entry point: `python -m jenkins_mcp` or the `jenkins-mcp` console script."""

from jenkins_mcp.server import create_server


def main() -> None:
    create_server().run()  # stdio transport by default


if __name__ == "__main__":
    main()
