# Publishing to PyPI later

1. Create a PyPI account and reserve the project name `repo-radar`.
2. In the PyPI project settings add a trusted publisher: this repository, workflow `publish.yml`, environment `pypi`.
3. Add a workflow `publish.yml` triggered on release with `permissions: id-token: write`.
4. In it run `python -m build` and publish with `pypa/gh-action-pypi-publish`.
5. No API token is needed with trusted publishing.
6. Bump the version in `pyproject.toml` and `src/repo_radar/__init__.py`.
7. Update `CHANGELOG.md`, tag `vX.Y.Z` and push the tag.
8. The release workflow attaches the sdist and wheel to the GitHub release.
9. Run the publish workflow for the release.
10. Verify with `pip install repo-radar` in a clean environment.
