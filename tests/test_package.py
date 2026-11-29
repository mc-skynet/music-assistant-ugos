import base64
import hashlib
import io
import json
import socket
import sys
import tarfile
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "docker")]

import build
import lifecycle
import releases
import smoke


def add_bytes(archive, name, contents):
    member = tarfile.TarInfo(name)
    member.size = len(contents)
    archive.addfile(member, io.BytesIO(contents))


class PackageTests(unittest.TestCase):
    def test_versions(self):
        self.assertEqual(build.parse_version("v2.10.14"), ("2.10.14", "2.10.14", False))
        self.assertEqual(build.parse_version("2.10.14b2"), ("2.10.14b2", "2.10.14", True))
        for invalid in ("latest", "2.10", "../../2.10.14", "2.10.14;ls", "02.10.14"):
            with self.subTest(tag=invalid), self.assertRaises(ValueError):
                build.parse_version(invalid)
        for preview in ("2.10.14-alpha1", "2.10.14-beta1", "2.10.14rc1", "2.10.14-nightly"):
            with self.subTest(tag=preview):
                self.assertFalse(releases.stable({"tag_name": preview, "prerelease": False}))

    def test_the_saved_archive_matches_its_image_and_has_no_restricted_layers(self):
        binary = b'{"architecture":"amd64","os":"linux"}'
        digest = "sha256:" + hashlib.sha256(binary).hexdigest()
        tag = "ghcr.io/music-assistant/server:2.10.14"
        with tempfile.TemporaryDirectory() as directory:
            archive_path = Path(directory) / "image.tar"
            for member in ("usr/bin/ffmpeg", "usr/local/bin/widevine_cdm/private_key.pem"):
                layer = io.BytesIO()
                with tarfile.open(fileobj=layer, mode="w:gz") as file:
                    add_bytes(file, member, b"test")
                with tarfile.open(archive_path, mode="w") as file:
                    add_bytes(file, "config.json", binary)
                    add_bytes(file, "layer.tar.gz", layer.getvalue())
                    add_bytes(file, "manifest.json", json.dumps([{
                        "Config": "config.json", "RepoTags": [tag], "Layers": ["layer.tar.gz"],
                    }]).encode())
                if member.endswith("ffmpeg"):
                    self.assertEqual(build.verify_image_tar(archive_path, tag, digest, True), digest)
                    with self.assertRaisesRegex(ValueError, "pinned image"):
                        build.verify_image_tar(archive_path, tag, "sha256:incorrect", True)
                else:
                    with self.assertRaisesRegex(ValueError, "restricted file"):
                        build.verify_image_tar(archive_path, tag, digest, True)

    def test_both_official_upk_headers_are_accepted(self):
        with tempfile.TemporaryDirectory() as directory:
            package = Path(directory) / "package.upk"
            checksums = package.with_name("SHA256SUMS")
            for header in (b"UGREEN-PKG-FORMATsig:256", b"UGREEN-PKG-V2-FORMAT\n"):
                with self.subTest(header=header):
                    package.write_bytes(header)
                    checksums.write_text(f"{build.sha256(package)}  {package.name}\n")
                    smoke.verify_package(package, checksums)

    def test_schedule_compares_published_and_processed_versions(self):
        upstream = {"tag_name": "2.10.14", "prerelease": False}
        refs = [
            {"ref": "refs/tags/processed-upstream/2.9.99"},
            {"ref": "refs/tags/processed-upstream/2.10.99b3"},
        ]
        existing = {"tag_name": "upk-v2.10.9.0001", "draft": False, "assets": [{"name": "my-app.upk"}]}
        with patch.object(releases, "latest_stable", return_value=upstream), \
             patch.object(releases, "api", return_value=refs), \
             patch.object(releases, "pages", return_value=[existing]):
            self.assertEqual(releases.select("owner/repo", None), upstream)
            refs.append({"ref": "refs/tags/processed-upstream/2.10.14"})
            self.assertIsNone(releases.select("owner/repo", None))

    def test_restricted_package_can_never_publish(self):
        with tempfile.TemporaryDirectory() as directory:
            bundle = Path(directory)
            package = bundle / "package.upk"
            package.write_text("package")
            (bundle / "SHA256SUMS").write_text(f"{build.sha256(package)}  {package.name}\n")
            (bundle / "build-info.json").write_text(json.dumps({
                "package": package.name, "package_version": "2.10.14.0001", "upstream_tag": "2.10.14",
                "upstream_version": "2.10.14", "redistribution_blockers": ["test restriction"],
            }))
            with patch.object(releases, "gh") as gh:
                releases.finalize("owner/repo", "commit", {"tag_name": "2.10.14"}, bundle, True, False)
                gh.assert_not_called()

    def test_managed_draft_is_published_only_after_asset_upload(self):
        with tempfile.TemporaryDirectory() as directory:
            bundle = Path(directory)
            package = bundle / "package.upk"
            package.write_text("package")
            (bundle / "SHA256SUMS").write_text(f"{build.sha256(package)}  {package.name}\n")
            (bundle / "build-info.json").write_text(json.dumps({
                "package": package.name, "package_version": "2.10.14.0001", "upstream_tag": "2.10.14",
                "upstream_version": "2.10.14", "redistribution_blockers": [],
                "catalog": {"appname": "com.example.app"},
            }))
            notes = bundle / "release-notes.md"
            notes.write_text(releases.MANAGED_RELEASE)
            draft = {"tag_name": "upk-v2.10.14.0001", "draft": True, "body": releases.MANAGED_RELEASE}
            selection = {"tag_name": "2.10.14"}
            with patch.object(releases, "pages", return_value=[draft]), patch.object(releases, "gh") as gh:
                gh.side_effect = OSError("upload failure")
                with self.assertRaisesRegex(OSError, "upload failure"):
                    releases.finalize("owner/repo", "commit", selection, bundle, True, False)
                self.assertEqual([("release", "upload")], [call.args[:2] for call in gh.call_args_list])
                gh.reset_mock(side_effect=True)
                releases.finalize("owner/repo", "commit", selection, bundle, True, False)
                self.assertEqual(
                    [("release", "upload"), ("release", "edit")],
                    [call.args[:2] for call in gh.call_args_list],
                )


    def test_unapproved_build_uploads_a_draft_only(self):
        with tempfile.TemporaryDirectory() as directory:
            bundle = Path(directory)
            package = bundle / "amd64_nasync_com.example.app_2.10.14.0001.upk"
            package.write_bytes(b"test package")
            checksum = build.sha256(package)
            (bundle / "SHA256SUMS").write_text(f"{checksum}  {package.name}\n")
            (bundle / "release-notes.md").write_text(releases.MANAGED_RELEASE)
            (bundle / "build-info.json").write_text(json.dumps({
                "package": package.name, "package_version": "2.10.14.0001", "upstream_tag": "2.10.14",
                "upstream_version": "2.10.14", "redistribution_blockers": [],
                "catalog": {"appname": "com.example.app"},
            }))
            with patch.object(releases, "pages", return_value=[]), patch.object(releases, "gh") as gh:
                releases.finalize("owner/repo", "commit", {"tag_name": "2.10.14"}, bundle, False, False)
                self.assertEqual(
                    [("release", "create"), ("release", "upload"), ("release", "edit")],
                    [call.args[:2] for call in gh.call_args_list],
                )
                self.assertIn("--draft", gh.call_args_list[0].args)
                self.assertNotIn("--draft=false", gh.call_args_list[-1].args)
                self.assertIn(checksum, (bundle / "release-notes.md").read_text())

    def test_promotion_requires_the_exact_uploaded_upk(self):
        checksum = "a" * 64
        package = "amd64_nasync_com.example.app_2.10.14.0001.upk"
        draft = {
            "tag_name": "upk-v2.10.14.0001", "draft": True, "prerelease": False,
            "body": f"{releases.MANAGED_RELEASE}\n<!-- Verified UPK SHA-256: {checksum} -->",
            "assets": [{"name": name, "state": "uploaded", "size": 10}
                       for name in releases.RELEASE_SUPPORT_FILES],
        }
        upk = {"name": package, "state": "uploaded", "size": 10, "digest": "sha256:" + "b" * 64}
        draft["assets"].append(upk)
        with patch.object(releases, "pages", return_value=[draft]), patch.object(releases, "gh") as gh:
            releases.publish_approved("owner/repo")
            gh.assert_not_called()
            upk["digest"] = "sha256:" + checksum
            releases.publish_approved("owner/repo")
            gh.assert_called_once_with(
                "release", "edit", "upk-v2.10.14.0001", "--repo", "owner/repo", "--draft=false", "--latest=true",
            )


class CatalogTests(unittest.TestCase):
    def test_repository_catalog_matches_the_sdk_project(self):
        document = json.loads((ROOT / "apps.json").read_text())
        app, = document["apps"]
        project = (ROOT / "ugos/project.yaml").read_text().splitlines()
        self.assertIn(f'app_id: {app["appname"]}', project)
        self.assertRegex(app["upk_version"], r"^\d+\.\d+\.\d+\.\d{4}$")
        self.assertEqual(app["platforms"], ["amd64"])
        for parameter in app["install_params"]:
            self.assertIn(f'  - key: {parameter["key"]}', project)
        self.assertEqual({param["key"] for param in app["install_params"]}, {"DATA_PATH", "MUSIC_PATH"})
        self.assertTrue(app["download_urls"]["amd64"].endswith(build.package_filename(
            app["appname"], app["upk_version"],
        )))

    def test_only_a_complete_published_release_updates_the_catalog(self):
        repo = "owner/repo"
        current = json.loads((ROOT / "apps.json").read_text())
        app, = current["apps"]
        new_version = "2.10.14.0010"
        tag = "upk-v" + new_version
        name = build.package_filename(app["appname"], new_version)
        updated = releases.catalog_document(repo, tag, {
            "catalog": app, "upstream_version": "2.10.14", "package_version": new_version,
            "package": name,
        })
        assets = [{"name": item, "state": "uploaded", "size": 1}
                  for item in ("build-info.json", "SHA256SUMS", "apps.json", name)]
        release = {"tag_name": tag, "draft": True, "prerelease": False, "published_at": "2026-11-29T13:11:00Z",
                   "assets": assets}
        original = {"sha": "current", "content": base64.b64encode(json.dumps(current).encode()).decode()}
        with patch.object(releases, "pages", return_value=[release]), \
             patch.object(releases, "urlopen", return_value=io.BytesIO(json.dumps(updated).encode())) as get, \
             patch.object(releases, "api", return_value=original), patch.object(releases, "gh") as gh:
            releases.sync_catalog(repo)
            get.assert_not_called()
            gh.assert_not_called()
            release["draft"] = False
            releases.sync_catalog(repo)
            gh.assert_called_once()
            payload = gh.call_args.args[-1].removeprefix("content=")
            published, = json.loads(base64.b64decode(payload))["apps"]
            self.assertEqual(published["upk_version"], new_version)
            self.assertEqual(published["updated_at"], "2026-11-29")
            self.assertEqual(published["download_urls"]["amd64"], releases.asset_url(repo, tag, name))
            self.assertEqual(published["install_params"], app["install_params"])
            gh.reset_mock()
            current["apps"][0]["upk_version"] = "2.11.0.0001"
            original["content"] = base64.b64encode(json.dumps(current).encode()).decode()
            get.return_value = io.BytesIO(json.dumps(updated).encode())
            releases.sync_catalog(repo)
            gh.assert_not_called()


class LifecycleTests(unittest.TestCase):
    def test_backup_covers_database_and_settings_and_is_not_overwritten_on_retry(self):
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory)
            (data / "settings.json").write_text("original settings")
            (data / "library.db").write_text("original database")
            (data / ".hidden").write_text("token")
            (data / lifecycle.STATE_DIR).mkdir()
            lifecycle.snapshot(data, "2.10.13.0001")
            (data / "library.db").write_text("migrated database")
            lifecycle.snapshot(data, "2.10.13.0001")
            backup, = (data / lifecycle.BACKUP_DIR).iterdir()
            with tarfile.open(backup) as archive:
                self.assertEqual(archive.getnames(), [".hidden", "library.db", "settings.json"])
                self.assertEqual(archive.extractfile("library.db").read(), b"original database")

    def test_failed_backup_does_not_leave_a_complete_archive(self):
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory)
            (data / "settings.json").write_text("original settings")
            with patch.object(tarfile.TarFile, "add", side_effect=OSError("disk full")):
                with self.assertRaisesRegex(OSError, "disk full"):
                    lifecycle.snapshot(data, "2.10.13.0001")
            self.assertEqual(list((data / lifecycle.BACKUP_DIR).iterdir()), [])
            self.assertEqual((data / "settings.json").read_text(), "original settings")

    def test_port_conflicts_fail_before_startup(self):
        with socket.socket() as listener, ExitStack() as stack:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            with patch.object(lifecycle, "PORTS", (listener.getsockname()[1],)):
                with self.assertRaisesRegex(RuntimeError, "TCP port .* unavailable"):
                    lifecycle.reserve_ports(stack)


if __name__ == "__main__":
    unittest.main()
