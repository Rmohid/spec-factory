# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/).

## [0.1.0] -- 2026-03-25

### Added

- Core validation engine with three paths: multi-gate, custom validator, auto-generated
- CLI with `validate`, `status`, and `audit` subcommands
- JSONL audit trail with file locking and git blob SHA tracking
- Reusable check helpers: fields, enums, sections, placeholders, language quality, cross-references
- Domain plugin architecture -- single import switches the entire tool
- Example ADR Pipeline domain with 4 artifact types and 5 quality gates
- GitHub Actions CI pipeline: test (3.11/3.12), lint, validate
- Zero runtime dependencies -- Python 3.11+ standard library only
