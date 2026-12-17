"""Zoom の Web 版で UGREEN だけを 1280x720 で開く Chrome 拡張の試験。"""
import json
from pathlib import Path
import shutil
import subprocess
import unittest

EXTENSION = Path(__file__).resolve().parents[1] / "home/dot_local/share/chrome-extensions/zoom-ugreen-720p"
HARNESS = """
const calls = [];
let cameras = [], opened = {};
class MediaStreamTrack {
  constructor() { this.kind = "video"; this.label = opened.label; }
  getSettings() { return { width: opened.width }; }
  async applyConstraints(c) { calls.push(["apply", c]); }
}
class MediaDevices {
  async enumerateDevices() { return cameras; }
  async getUserMedia(c) { calls.push(["open", c]); const t = new MediaStreamTrack(); return { getVideoTracks: () => c.video ? [t] : [] }; }
}
Object.assign(globalThis, { MediaStreamTrack, MediaDevices });
require(process.argv[1]);
const ugreen = { kind: "videoinput", deviceId: "u", label: "UGREEN 15389: UGREEN 15389" };
const other = { kind: "videoinput", deviceId: "o", label: "Other Camera" };
const run = async (devices, width, constraints, label = "UGREEN 15389") => {
  calls.length = 0; cameras = devices; opened = { label, width };
  await new MediaDevices().getUserMedia(constraints);
  return structuredClone(calls);
};
(async () => {
  const small = { width: 640, height: 360 };
  const out = {
    ugreen: await run([other, ugreen], 1280, { audio: true, video: { ...small, deviceId: { exact: "u" }, frameRate: 30 } }),
    first: await run([ugreen, other], 1280, { video: true }),
    other: await run([ugreen, other], 640, { video: { ...small, deviceId: "o" } }, "Other Camera"),
    large: await run([ugreen], 1920, { video: { width: { ideal: 1920 }, height: 1080 } }),
    unlabeled: await run([{ ...ugreen, label: "" }], 720, { video: small }),
    legacy: await run([ugreen], 720, { video: { mandatory: { maxWidth: 640 } } }),
    audio: await run([ugreen], 0, { audio: true }),
  };
  calls.length = 0; opened = { label: "UGREEN 15389" };
  await new MediaStreamTrack().applyConstraints(small);
  opened = { label: "Other Camera" };
  await new MediaStreamTrack().applyConstraints(small);
  out.apply = calls;
  console.log(JSON.stringify(out));
})();
"""
HD = {"width": {"ideal": 1280}, "height": {"ideal": 720}}
SMALL = {"width": 640, "height": 360}


@unittest.skipUnless(shutil.which("node"), "node が無い")
class ZoomUgreen720p(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        done = subprocess.run(["node", "-e", HARNESS, str(EXTENSION / "camera.js")], capture_output=True, text=True, check=True)
        cls.out = json.loads(done.stdout)

    def test_ugreen_is_opened_in_720p(self):
        self.assertEqual(self.out["ugreen"], [["open", {"audio": True, "video": {"deviceId": {"exact": "u"}, "frameRate": 30, **HD}}]])
        self.assertEqual(self.out["first"], [["open", {"video": HD}]])

    def test_other_requests_are_left_alone(self):
        self.assertEqual(self.out["other"], [["open", {"video": {**SMALL, "deviceId": "o"}}]])
        self.assertEqual(self.out["large"], [["open", {"video": {"width": {"ideal": 1920}, "height": 1080}}]])
        self.assertEqual(self.out["audio"], [["open", {"audio": True}]])

    def test_small_video_is_fixed_after_opening(self):
        self.assertEqual(self.out["unlabeled"], [["open", {"video": SMALL}], ["apply", HD]])
        self.assertEqual(self.out["legacy"], [["open", {"video": {"mandatory": {"maxWidth": 640}}}], ["apply", HD]])

    def test_later_changes_keep_720p_only_for_ugreen(self):
        self.assertEqual(self.out["apply"], [["apply", HD], ["apply", SMALL]])

    def test_runs_only_on_zoom_without_permissions(self):
        manifest = json.loads((EXTENSION / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual([s["matches"] for s in manifest["content_scripts"]], [["https://*.zoom.us/*"]])
        self.assertNotIn("permissions", manifest)
        self.assertNotIn("host_permissions", manifest)


if __name__ == "__main__":
    unittest.main()
