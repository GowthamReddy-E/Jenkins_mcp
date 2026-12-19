# Security policy

## Supported versions

| Version | Supported |
|---------|-----------|
| 0.2.x   | ✅ |
| < 0.2   | ❌ |

## Reporting a vulnerability

Please **don't open a public issue**. Report privately through
[GitHub Security Advisories](https://github.com/GowthamReddy-E/Jenkins_mcp/security/advisories/new)
("Report a vulnerability"). Include steps to reproduce, the affected version, and the impact.
You'll get an acknowledgement within 7 days.

Examples of what counts: a tool that changes Jenkins while `JENKINS_READ_ONLY=true`, credentials
showing up in tool output or logs, input that reaches Jenkins URLs/XML unvalidated, TLS checks being
skipped, or a way to run arbitrary code on the Jenkins controller.

## Using this server safely

- The server acts with **your Jenkins user's permissions**. Use a dedicated least-privilege account
  where possible, and `JENKINS_READ_ONLY=true` for production instances.
- Use an **API token** (never your password), one token per tool, so each can be revoked alone.
- Keep tokens in your MCP client config or a git-ignored `.env`. `.env.example` must only ever
  contain placeholders.
- **If a token is committed or pasted anywhere public: revoke it in Jenkins immediately.** Rewriting
  git history doesn't remove it from GitHub or from copies.
- Changes made through the server are recorded in an audit log (see `JENKINS_AUDIT_LOG` in the README).
