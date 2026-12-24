"""不调用真实接口：用假 SDK 响应验证 jimeng.generate_video 的提交流程与状态机。"""
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))

from app import jimeng  # noqa: E402
from app import jimeng as jm  # noqa: E402

first = ROOT / "data" / "review" / "ark_test.png"
tail = ROOT / "data" / "review" / "ark_ref_test.png"


class FakeService:
    def __init__(self):
        self.submit_forms = []
        self.result_forms = []
        self.polls = 0

    def cv_sync2async_submit_task(self, form):
        self.submit_forms.append(form)
        return {"code": 10000, "message": "Success", "data": {"task_id": "task-123"}}

    def cv_sync2async_get_result(self, form):
        self.result_forms.append(form)
        self.polls += 1
        if self.polls == 1:
            return {"code": 10000, "data": {"status": "in_queue"}}
        if self.polls == 2:
            return {"code": 10000, "data": {"status": "generating"}}
        return {"code": 10000, "data": {"status": "done", "video_url": "https://example.test/video.mp4"}}


class FakeResp:
    status_code = 200
    content = b"FAKE-MP4"


class FakeClient:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def get(self, url, **kwargs):
        return FakeResp()


fake = FakeService()
jm.available = lambda: True
jm._service = lambda: fake
jm.httpx.AsyncClient = lambda *a, **k: FakeClient()


async def main():
    data, meta = await jm.generate_video({}, first_path=first, tail_path=tail, prompt="测试动作，镜头稳定", frames=121, poll_interval=0.01)
    print("data", data)
    print("meta", meta)
    assert data == b"FAKE-MP4"
    form = fake.submit_forms[0]
    assert form["req_key"] == "jimeng_i2v_first_tail_v30"
    assert len(form["binary_data_base64"]) == 2
    assert form["frames"] == 121
    assert form["prompt"] == "测试动作，镜头稳定"
    assert fake.result_forms[0]["task_id"] == "task-123"
    assert meta["task_id"] == "task-123" and meta["duration"] == 121 / 24
    print("OK")


asyncio.run(main())
