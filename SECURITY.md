# Security Policy

## Reporting a Vulnerability

If you discover a security vulnerability, please report it by opening a GitHub issue or emailing the maintainer directly. Do not open a public issue if the vulnerability could be exploited before a fix is available.

## Scope

spec-factory is a local CLI tool that reads and validates Markdown files. It has no network access, no runtime dependencies, and does not execute arbitrary code from artifacts. The primary security surface is the audit trail file locking mechanism (`fcntl.flock`).
