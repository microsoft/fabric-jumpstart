"""Tests for repository refs and workspace preparation in JumpstartInstaller."""

import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

from fabric_jumpstart.installer import JumpstartInstaller
from fabric_jumpstart.utils import clone_repository, update_docs_uri_with_ref


def test_clone_repository_uses_qualified_tag_over_same_named_branch(tmp_path: Path):
    source = tmp_path / "source"
    source.mkdir()

    def git(*args: str, cwd: Path = source) -> str:
        return subprocess.check_output(
            [
                "git", "-c", "user.name=Test", "-c", "user.email=test@example.com",
                "-c", "commit.gpgSign=false", "-c", "tag.gpgSign=false", *args,
            ],
            cwd=cwd,
            text=True,
        ).strip()

    git("init", "--initial-branch=main")
    git("commit", "--allow-empty", "-m", "Tagged release")
    tagged_commit = git("rev-parse", "HEAD")
    git("tag", "-a", "v1.0.1", "-m", "Release")
    git("checkout", "-b", "v1.0.1")
    git("commit", "--allow-empty", "-m", "Branch advances")

    dest = tmp_path / "clone"
    dest.mkdir()
    with patch("fabric_jumpstart.utils.create_working_directory", return_value=dest):
        clone_repository(str(source), ref="refs/tags/v1.0.1")

    assert git("rev-parse", "HEAD", cwd=dest) == tagged_commit


def _make_config(**overrides):
    """Return a minimal jumpstart config dict."""
    config = {
        "id": 1,
        "logical_id": "test-jumpstart",
        "source": {
            "repo_url": "https://github.com/example/repo.git",
            "repo_ref": "v1.0.0",
            "workspace_path": "demo/",
        },
    }
    config.update(overrides)
    return config


@patch("fabric_jumpstart.installer.clone_repository")
def test_prepare_workspace_uses_config_repo_ref_by_default(mock_clone):
    """Without repo_ref kwarg, the registered config value is used."""
    mock_clone.return_value = MagicMock()
    installer = JumpstartInstaller(_make_config(), workspace_id="ws-123", instance_name="js")
    installer.prepare_workspace()

    mock_clone.assert_called_once()
    _, kwargs = mock_clone.call_args
    assert kwargs["ref"] == "v1.0.0"


@patch("fabric_jumpstart.installer.clone_repository")
def test_prepare_workspace_uses_repo_ref_override(mock_clone):
    """When repo_ref kwarg is provided, it overrides the config value."""
    mock_clone.return_value = MagicMock()
    installer = JumpstartInstaller(
        _make_config(), workspace_id="ws-123", instance_name="js", repo_ref="v2.0.0-beta"
    )
    installer.prepare_workspace()

    mock_clone.assert_called_once()
    _, kwargs = mock_clone.call_args
    assert kwargs["ref"] == "v2.0.0-beta"


def test_effective_docs_uri_returns_original_when_no_override():
    """Without repo_ref override, effective_docs_uri returns the original."""
    config = _make_config(jumpstart_docs_uri="https://github.com/example/repo/blob/v1.0.0/README.md")
    installer = JumpstartInstaller(config, workspace_id="ws-123", instance_name="js")
    assert installer.effective_docs_uri == "https://github.com/example/repo/blob/v1.0.0/README.md"


def test_effective_docs_uri_updates_github_blob_url_with_override():
    """When repo_ref override is provided, GitHub blob URLs are updated."""
    config = _make_config(jumpstart_docs_uri="https://github.com/example/repo/blob/v1.0.0/README.md")
    installer = JumpstartInstaller(
        config, workspace_id="ws-123", instance_name="js", repo_ref="v2.0.0"
    )
    assert installer.effective_docs_uri == "https://github.com/example/repo/blob/v2.0.0/README.md"


def test_effective_docs_uri_preserves_non_github_urls():
    """Non-GitHub URLs are returned unchanged even with repo_ref override."""
    config = _make_config(jumpstart_docs_uri="https://jumpstart.fabric.microsoft.com/docs/")
    installer = JumpstartInstaller(
        config, workspace_id="ws-123", instance_name="js", repo_ref="v2.0.0"
    )
    assert installer.effective_docs_uri == "https://jumpstart.fabric.microsoft.com/docs/"


def test_effective_docs_uri_handles_empty_string():
    """Empty docs_uri is returned unchanged."""
    config = _make_config(jumpstart_docs_uri="")
    installer = JumpstartInstaller(
        config, workspace_id="ws-123", instance_name="js", repo_ref="v2.0.0"
    )
    assert installer.effective_docs_uri == ""


def test_effective_docs_uri_handles_none():
    """None docs_uri is returned unchanged."""
    config = _make_config()  # No jumpstart_docs_uri
    installer = JumpstartInstaller(
        config, workspace_id="ws-123", instance_name="js", repo_ref="v2.0.0"
    )
    assert installer.effective_docs_uri is None


# Tests for update_docs_uri_with_ref utility function

def test_update_docs_uri_with_ref_basic():
    """Basic replacement of ref in GitHub blob URL."""
    result = update_docs_uri_with_ref(
        "https://github.com/microsoft/repo/blob/v1.0.0/README.md",
        "v1.0.0",
        "v2.0.0"
    )
    assert result == "https://github.com/microsoft/repo/blob/v2.0.0/README.md"


def test_update_docs_uri_with_ref_same_ref():
    """Returns original when refs are the same."""
    original = "https://github.com/microsoft/repo/blob/v1.0.0/README.md"
    result = update_docs_uri_with_ref(original, "v1.0.0", "v1.0.0")
    assert result == original


def test_update_docs_uri_with_ref_non_github():
    """Non-GitHub URLs are unchanged."""
    original = "https://docs.example.com/readme"
    result = update_docs_uri_with_ref(original, "v1.0.0", "v2.0.0")
    assert result == original


def test_update_docs_uri_with_ref_github_without_blob():
    """GitHub URLs without /blob/ are unchanged."""
    original = "https://github.com/microsoft/repo"
    result = update_docs_uri_with_ref(original, "v1.0.0", "v2.0.0")
    assert result == original


def test_update_docs_uri_with_ref_ref_not_in_url():
    """Returns original if the original ref is not in the URL."""
    original = "https://github.com/microsoft/repo/blob/main/README.md"
    result = update_docs_uri_with_ref(original, "v1.0.0", "v2.0.0")
    assert result == original


@patch("fabric_jumpstart.core.jumpstart._install_with_config")
def test_install_from_github_requires_only_logical_id_and_repo_url(mock_install):
    """repo_ref, entry_point and items_in_scope are optional and default to None."""
    from fabric_jumpstart.core import jumpstart

    jumpstart()._install_from_github(
        logical_id="my-jumpstart", repo_url="https://github.com/example/repo"
    )

    config = mock_install.call_args.args[0]
    assert config["source"]["repo_ref"] is None
    assert config["source"]["workspace_path"] == "my-jumpstart/"
    assert config["entry_point"] is None
    assert config["items_in_scope"] is None


@patch("fabric_jumpstart.installer.clone_repository")
def test_prepare_workspace_passes_none_repo_ref_to_clone(mock_clone):
    """A missing repo_ref reaches clone_repository as None, which clones 'main'."""
    mock_clone.return_value = MagicMock()
    config = _make_config()
    config["source"]["repo_ref"] = None
    JumpstartInstaller(config, workspace_id="ws-123", instance_name="js").prepare_workspace()

    _, kwargs = mock_clone.call_args
    assert kwargs["ref"] is None


def test_collect_planned_items_without_scope_includes_every_item_type(tmp_path):
    """items_in_scope=None collects every Name.Type folder."""
    from fabric_jumpstart.workspace_manager import WorkspaceManager

    for item in ("nb.Notebook", "lh.Lakehouse", "run.DataPipeline", "model.SemanticModel"):
        (tmp_path / item).mkdir()

    wm = WorkspaceManager("ws-id", tmp_path, None)
    assert wm.collect_planned_items() == [
        "lh.Lakehouse", "model.SemanticModel", "nb.Notebook", "run.DataPipeline"
    ]
