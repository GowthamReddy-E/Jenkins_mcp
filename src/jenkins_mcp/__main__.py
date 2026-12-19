"""Entry point: `python -m jenkins_mcp` or the `jenkins-mcp` console script."""

from jenkins_mcp.server import mcp


def main() -> None:
    mcp.run()  # stdio transport by default


if __name__ == "__main__":
    main()
