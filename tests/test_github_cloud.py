import io
import zipfile

import httpx
import pytest

from src.app.github_cloud import GitHubCloud


def test_dispatch_and_find_correlated_run():
    requests = []
    def handler(req):
        requests.append(req)
        if req.method == "POST":
            return httpx.Response(204)
        return httpx.Response(200, json={"workflow_runs": [{"id": 42, "display_title": "Cloud explainer job_123"}, {"id": 43, "display_title": "another"}]})
    cloud = GitHubCloud("owner/repo", "test-token", client=httpx.Client(transport=httpx.MockTransport(handler)))
    cloud.dispatch("job_123", "A complete financial story. " * 12, voice_speed=0.9)
    assert cloud.find_run("job_123")["id"] == 42
    assert requests[0].headers["Authorization"] == "Bearer test-token"
    assert b'"request_id":"job_123"' in requests[0].content
    with pytest.raises(ValueError):
        cloud.dispatch("../bad", "word " * 40)


def test_download_rejects_zip_paths_outside_allowlist(tmp_path):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("video.mp4", b"sample")
        archive.writestr("../escape.txt", "not permitted")
    def handler(req):
        if req.url.path.endswith("/runs/42/artifacts"):
            return httpx.Response(200, json={"artifacts": [{"id": 99, "name": "finreel-cloud-render", "expired": False}]})
        return httpx.Response(200, content=buffer.getvalue())
    cloud = GitHubCloud("owner/repo", "test-token", client=httpx.Client(transport=httpx.MockTransport(handler)))
    cloud.download_artifact(42, tmp_path / "result")
    assert (tmp_path / "result/video.mp4").read_bytes() == b"sample"
    assert not (tmp_path / "escape.txt").exists()


def test_private_dispatch_does_not_send_script_or_profile_to_github():
    captured = []
    def handler(req):
        captured.append(req)
        return httpx.Response(204)
    cloud = GitHubCloud("owner/repo", "test-token", client=httpx.Client(transport=httpx.MockTransport(handler)))
    cloud.dispatch("req_123", "a private narration", "private take", "private source", private_job_id="job_123")
    assert b"private narration" not in captured[0].content
    assert b"private take" not in captured[0].content
    assert b"private source" not in captured[0].content
    assert b'"private_job_id":"job_123"' in captured[0].content
