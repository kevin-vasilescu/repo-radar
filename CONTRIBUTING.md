# Contributing

1. Create a virtual environment and run `pip install -e ".[dev]"`.
2. Make your change with tests. Expected values in tests must be calculated by hand from `docs/formulas.md`, never copied from program output.
3. Run `pytest` and keep it green.
4. Use Conventional Commit messages (`feat(scope): ...`, `fix: ...`, `docs: ...`).
5. Open a pull request describing the change and its effect on the output.
