# Contributing

Thanks for your interest in spec-factory.

## Getting Started

```bash
git clone https://github.com/rmohid/spec-factory.git
cd spec-factory
pip install -e ".[dev]"
pytest
```

## Making Changes

1. Fork the repository and create a feature branch from `main`
2. Make your changes -- keep them focused on a single concern
3. Add or update tests for any changed behavior
4. Run `pytest --cov` and ensure coverage stays above 70%
5. Open a pull request against `main`

## Conventions

- Zero runtime dependencies -- standard library only
- Conventional commits for commit messages (`feat:`, `fix:`, `docs:`, etc.)
- Gate functions follow the signature `(fields, body, content) -> list[CheckResult]`
- Custom validators follow the signature `(filepath) -> list[str]`

## Reporting Issues

Open an issue on GitHub with:
- What you expected to happen
- What actually happened
- Steps to reproduce
- Python version and OS
