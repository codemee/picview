# Publishing PicView

## One-time setup

Add a [pending publisher](https://pypi.org/manage/account/publishing/) in the PyPI account that will own the project:

| Field | Value |
| --- | --- |
| PyPI project name | `picview` |
| GitHub owner | `codemee` |
| Repository name | `picview` |
| Workflow name | `publish.yml` |
| Environment name | `pypi` |

For an existing PyPI project, add the same publisher under the project's Publishing settings instead.

## Release

1. Update the version in `pyproject.toml`, `src/picview/__init__.py`, and the examples in `README.md` and `README.en.md`, then run `uv lock`.
2. Run the test suite and the source launcher smoke check (`uv run python packaging/launcher.py --smoke-test build/source-smoke.json`, with `QT_QPA_PLATFORM=offscreen` and the `build` directory present). The smoke check must close without waiting for any dialog. Commit and push the changes.
3. Publish a GitHub Release with a matching tag, such as `v0.1.0`.
4. The `Publish to PyPI` workflow tests the Windows application, builds and validates the distributions, and uploads them using Trusted Publishing.
5. Verify the latest published command with `uvx --refresh picview@latest --version` so an existing local tool environment does not select an older version.

- For the first PyPI publication of `0.0.1`, manually run `publish.yml` on `main`; the GitHub `v0.0.1` release predates the packaging setup.
- Manual runs publish the version in the selected Git ref. Always use a ref containing the intended release contents.
- PyPI release files cannot be replaced with different contents. Use a new version for subsequent code changes.
- No long-lived PyPI API token is required.

## Documentation

- PicView uses `GPL-3.0-or-later`. Keep the root `LICENSE`, package metadata, and README license notices in sync. Python distributions include the full license text.
- `README.md` is the default Traditional Chinese guide and the PyPI project description. Keep `README.en.md` in sync; `README.zh-TW.md` preserves the former Chinese documentation link.
- Update usage instructions and release notes when behavior changes.
- Keep all links in the published README absolute, including documentation, images, and language links, so they also resolve on PyPI. Verify the built package description before publishing.
- The macOS icon (`src/picview/assets/picview-icon-macos.png`, source of the `.icns`) puts the artwork on its own Apple-template squircle (824px of the 1024px canvas). macOS adds a gray backing plate to transparent-background icons and shows full-bleed icons too large. Regenerate it from `picview-icon.png` with `uv run python scripts/export_macos_icon.py`. The packaged app leaves the Dock icon to the bundle's `.icns` and does not override it at runtime.
- Regenerate light/dark button images with `uv run python scripts/export_doc_icons.py` when icon shapes change. Keep their button backgrounds and HTML `<kbd>` keycaps readable in dark Markdown viewers.

## Desktop releases

- `desktop.yml` builds a Windows x64 ZIP containing the complete PicView application folder and an Apple Silicon macOS DMG containing `PicView.app` and an Applications shortcut.
- Publishing a new GitHub Release triggers both the PyPI and desktop workflows. Desktop files and individual SHA-256 checksums are attached to that release after tests and frozen-app smoke checks pass.
- Desktop builds bundle the license and attach a platform-specific `LICENSE.txt` alongside the downloads. The DMG also includes a readable `LICENSE.txt`.
- Manually run **Build desktop apps** in GitHub Actions to validate the current branch. Manual runs store downloads as workflow artifacts and do not modify an existing release.
- Download and extract the workflow artifact ZIP to obtain the EXE or DMG; the macOS release download itself is a DMG, not an App ZIP.
- Windows builds run on `windows-latest`; Apple Silicon builds run on `macos-15`. Intel macOS builds are not produced.

### Local builds

Run on Windows x64 or an Apple Silicon Mac using native Python:

```sh
uv sync --locked --group build
uv run --frozen --group build python scripts/build_desktop.py
```

- Deliverables are written to `dist/desktop/release/`.
- PyInstaller bundles Python, Qt, image decoders, and the application icon. Users do not need Python or uv.
- The build checks the actual frozen executable by opening a temporary image, rendering it with Qt, and checking the bundled icon, version, and license text in the About dialog.
- macOS builds also verify the bundle's ad-hoc signature and the DMG structure.
- Windows files are unsigned. macOS apps have an ad-hoc signature, not an Apple Developer ID signature or notarization. Public distribution without security prompts requires separately configured signing certificates and, on macOS, notarization credentials.
- The existing `v0.0.1` tag predates desktop packaging. Use a new version and release tag for the first automatic desktop release; do not move the existing tag.

### Building the macOS release on a Mac

GitHub's `macos-15` runners can stay queued until the job is cancelled. The maintainer's Mac can test and build the release instead:

1. Cancel the workflow's macOS job if it is still queued, after the Windows job has finished. Both upload the same file names, and an upload fails if the files already exist.
2. Check out the release tag in a separate worktree. With Python 3.11, run `uv sync --locked --group build` and the full test suite.
3. Run `MACOSX_DEPLOYMENT_TARGET=15.0 uv run --frozen --group build python scripts/build_desktop.py`. Without this setting, a build on a newer macOS makes the Finder service require that newer version.
4. Attach the three files in `dist/desktop/release/` with `gh release upload <tag>`, then download the DMG again and verify its SHA-256.

Do not re-run the workflow's macOS job after attaching the files.
