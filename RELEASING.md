# Releasing

1. Raise the version in `pyproject.toml` and in `shots.py` and describe the change in `CHANGELOG.md`.
2. Merge to `main`, then push the tag: `git tag v0.1.0 && git push origin v0.1.0`.

GitHub Actions runs the tests and publishes to the [Comfy Registry](https://registry.comfy.org); ComfyUI Manager takes new versions from there. The published version cannot be replaced, only followed by a newer one.

## Once, before the first release

1. Sign in at [registry.comfy.org](https://registry.comfy.org) and create the publisher `filmstills`. Its id cannot be changed later. If it is taken, write the new one into `PublisherId` in `pyproject.toml`.
2. Open the publisher and create an API key for it.
3. In the GitHub repository: Settings → Secrets and variables → Actions → New repository secret, name `REGISTRY_ACCESS_TOKEN`, value — that key.

The name of the package, `filmstills-nodes`, cannot be changed after the first release either. It is not `filmstills`, because a folder with that name could hide the Python client `filmstills` from the nodes.

## Tests

The tests run inside the code of ComfyUI, with a fake API:

```bash
git clone --depth 1 https://github.com/Comfy-Org/ComfyUI ../ComfyUI
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cpu
pip install -r ../ComfyUI/requirements.txt -r requirements.txt pytest ruff
ruff check . && ruff format --check .
PYTHONPATH=../ComfyUI pytest
```

To try the nodes against another copy of the site, change `BASE_URL` in `shots.py` to its address, such as `http://localhost:8095/api/v1`, and do not commit that. The nodes read no environment variables on purpose: the security scan of the registry flags versions that do.
