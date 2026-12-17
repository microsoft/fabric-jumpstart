"""Tests for repo_ref override in JumpstartInstaller."""

import html
import inspect
from unittest.mock import MagicMock, patch

import pytest
import yaml
from fabric_cicd import FabricWorkspace

from fabric_jumpstart.installer import JumpstartInstaller
from fabric_jumpstart.registry import JumpstartRegistry
from fabric_jumpstart.utils import update_docs_uri_with_ref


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


@pytest.mark.parametrize(
    ("config_folder", "override", "expected"),
    [(None, None, "test-jumpstart"), ("From YAML", None, "From YAML"),
     ("From YAML", "From install", "From install")],
)
def test_prepare_workspace_uses_configured_folder(tmp_path, config_folder, override, expected):
    workspace = tmp_path / "demo"
    item = workspace / "Sample.Notebook"
    item.mkdir(parents=True)
    (item / ".platform").write_text("{}", encoding="utf-8")
    (item / "notebook-content.py").write_text("sample", encoding="utf-8")
    config = _make_config()
    if config_folder is not None:
        config["folder_name"] = config_folder
    options = {"folder_name": override} if override is not None else {}
    installer = JumpstartInstaller(config, "ws", "js", **options)

    with patch("fabric_jumpstart.installer.clone_repository", return_value=tmp_path):
        assert installer.prepare_workspace() == workspace

    assert (workspace / expected / "Sample.Notebook" / "notebook-content.py").is_file()
    manager = installer.initialize_workspace_manager()
    assert manager.repository_directory == workspace
    assert manager.collect_planned_items() == ["Sample.Notebook"]
    fabric_workspace = FabricWorkspace.__new__(FabricWorkspace)
    fabric_workspace.repository_directory = workspace
    fabric_workspace._refresh_repository_folders()
    assert f"/{expected}" in fabric_workspace.repository_folders


def test_prepare_workspace_renames_existing_logical_id_folder(tmp_path):
    workspace = tmp_path / "demo"
    (workspace / "test-jumpstart" / "Sample.Notebook").mkdir(parents=True)
    (workspace / "shared-data-stores" / "Shared.Lakehouse").mkdir(parents=True)
    installer = JumpstartInstaller(_make_config(), "ws", "js", folder_name="Custom")

    with patch("fabric_jumpstart.installer.clone_repository", return_value=tmp_path):
        installer.prepare_workspace()

    assert (workspace / "Custom" / "Sample.Notebook").is_dir()
    assert (workspace / "shared-data-stores" / "Shared.Lakehouse").is_dir()
    assert not (workspace / "test-jumpstart").exists()


def test_folder_name_loaded_from_yaml_controls_deployment(tmp_path):
    registry_dir = tmp_path / "registry" / "core"
    registry_dir.mkdir(parents=True)
    config = _make_config(folder_name="YAML Folder")
    (registry_dir / "test-jumpstart.yml").write_text(
        yaml.safe_dump(config), encoding="utf-8"
    )
    loaded_config = JumpstartRegistry(registry_dir.parent).load()[0]
    workspace = tmp_path / "repo" / "demo"
    (workspace / "Sample.Notebook").mkdir(parents=True)
    installer = JumpstartInstaller(loaded_config, "ws", "js")

    with patch("fabric_jumpstart.installer.clone_repository", return_value=workspace.parent):
        installer.prepare_workspace()

    assert (workspace / "YAML Folder" / "Sample.Notebook").is_dir()


def test_prepare_workspace_rejects_existing_destination(tmp_path):
    workspace = tmp_path / "demo"
    (workspace / "test-jumpstart").mkdir(parents=True)
    (workspace / "Custom").mkdir()
    installer = JumpstartInstaller(_make_config(), "ws", "js", folder_name="Custom")

    with (
        patch("fabric_jumpstart.installer.clone_repository", return_value=tmp_path),
        pytest.raises(ValueError, match="destination already exists"),
    ):
        installer.prepare_workspace()

    assert (workspace / "test-jumpstart").is_dir()
    assert (workspace / "Custom").is_dir()


@pytest.mark.parametrize("folder", ["", " ", ".", "..", "../other", "a/b", r"a\b", "C:foo", "a\x00b"])
def test_invalid_folder_name_rejected_before_clone(folder):
    with (
        patch("fabric_jumpstart.installer.clone_repository") as clone,
        pytest.raises(ValueError, match="folder_name"),
    ):
        JumpstartInstaller(_make_config(), "ws", "js", folder_name=folder)
    clone.assert_not_called()


def test_renamed_folder_preserves_lakehouse_upload_source(tmp_path):
    workspace = tmp_path / "demo"
    source = workspace / "test-jumpstart" / "data"
    source.mkdir(parents=True)
    (source / "input.csv").write_text("example", encoding="utf-8")
    config = _make_config()
    config["source"].update(
        files_source_path="demo/test-jumpstart/data",
        files_destination_lakehouse="Lake",
    )
    installer = JumpstartInstaller(config, "ws", "js", folder_name="Custom")
    with patch("fabric_jumpstart.installer.clone_repository", return_value=tmp_path):
        installer.prepare_workspace()
    with (
        patch("fabric_cicd._parameter._utils._extract_item_attribute", return_value="lake-id"),
        patch("fabric_jumpstart.installer.upload_files_to_lakehouse", return_value=1) as upload,
    ):
        assert installer.upload_files(MagicMock(), None) == 1
    assert upload.call_args.kwargs["source_path"] == workspace / "Custom" / "data"
    assert upload.call_args.kwargs["source_path"].is_dir()


@patch("fabric_jumpstart.core.jumpstart._install_with_config")
def test_install_forwards_folder_override(mock_install):
    from fabric_jumpstart.core import jumpstart

    assert "folder_name" not in inspect.signature(jumpstart.install).parameters
    instance = jumpstart()
    with patch.object(instance, "_get_jumpstart_by_logical_id", return_value=_make_config()):
        instance.install("test-jumpstart", folder_name="Custom")
    assert mock_install.call_args.kwargs["folder_name"] == "Custom"


@patch("fabric_jumpstart.core.jumpstart._install_with_config")
def test_install_from_github_forwards_folder_override(mock_install):
    from fabric_jumpstart.core import jumpstart

    jumpstart()._install_from_github(
        logical_id="my-jumpstart", repo_url="https://github.com/example/repo",
        folder_name="Custom",
    )
    assert mock_install.call_args.kwargs["folder_name"] == "Custom"


def test_conflict_retry_preserves_folder_override():
    from fabric_jumpstart.ui.conflict_resolver import ConflictUI

    rendered = html.unescape(ConflictUI.render_conflict_html(
        ["Sample.Notebook"], "js", "test-jumpstart", "ws", folder_name="Custom"
    ))
    assert rendered.count("folder_name='Custom'") >= 3
