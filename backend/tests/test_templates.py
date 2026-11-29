"""v0.29.1: official templates follow the newest file of their own CPU architecture (amd64 by default)."""

from types import SimpleNamespace

from mmn.models import CtTemplate
from mmn.services import templates as T

INDEX = [
    {"filename": "debian-13-standard_13.1-2_amd64.tar.zst", "family": "debian-13-standard", "version": "13.1-2", "arch": "amd64"},
    {"filename": "debian-13-standard_13.6-1_amd64.tar.zst", "family": "debian-13-standard", "version": "13.6-1", "arch": "amd64"},
    {"filename": "debian-13-standard_13.6-1_arm64.tar.zst", "family": "debian-13-standard", "version": "13.6-1", "arch": "arm64"},
    {"filename": "debian-13-standard_13.10-1_arm64.tar.zst", "family": "debian-13-standard", "version": "13.10-1", "arch": "arm64"},
    {"filename": "alpine-3.22-default_20250617_amd64.tar.xz", "family": "alpine-3.22-default", "version": "20250617", "arch": "amd64"},
]


def test_parse_arch():
    assert T.parse_arch("debian-13-standard_13.6-1_arm64.tar.zst") == "arm64"
    assert T.parse_arch("debian-13-standard_13.6-1_amd64.tar.zst") == "amd64"
    assert T.parse_arch("kiestoon.tar.zst") is None


def test_version_key_numeric():
    assert T.version_key("13.10-1") > T.version_key("13.6-1") > T.version_key("13.1-2")


def test_newest_in_family_filters_arch():
    assert T.newest_in_family(INDEX, "debian-13-standard", "amd64")["filename"] == "debian-13-standard_13.6-1_amd64.tar.zst"
    assert T.newest_in_family(INDEX, "debian-13-standard", "arm64")["filename"] == "debian-13-standard_13.10-1_arm64.tar.zst"
    assert T.newest_in_family(INDEX, "debian-13-standard", None)["filename"].endswith("_amd64.tar.zst")
    assert T.newest_in_family(INDEX, "debian-13-standard", "riscv64") is None


def test_move_to_latest_corrects_arm64_entry():
    t = CtTemplate(name="Debian 13", kind="official", family="debian-13-standard",
                   filename="debian-13-standard_13.6-1_arm64.tar.zst", version="13.6-1", arch="amd64",
                   previous_filenames=[], follow_latest=True)
    assert T.move_to_latest(t, INDEX) is True
    assert t.filename == "debian-13-standard_13.6-1_amd64.tar.zst"
    assert t.previous_filenames == ["debian-13-standard_13.6-1_arm64.tar.zst"]
    assert T.move_to_latest(t, INDEX) is False


def test_node_arch_majority_and_default():
    assert T.node_arch([]) == "amd64"
    nodes = [SimpleNamespace(arch="amd64"), SimpleNamespace(arch="amd64"), SimpleNamespace(arch="arm64")]
    assert T.node_arch(nodes) == "amd64"
