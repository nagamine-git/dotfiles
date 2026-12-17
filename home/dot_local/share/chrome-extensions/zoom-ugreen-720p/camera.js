// UGREEN 15389 には 640x360 が無く、Zoom がそれを求めると Chrome は 720x480 (3:2) で開く。
// そこに 16:9 の映像が押し込まれて縦に伸びるので、UGREEN のときだけ 1280x720 を求める。
(() => {
  const CAMERA = /UGREEN/i;
  const WIDTH = 1280;
  const HEIGHT = 720;
  const { getUserMedia } = MediaDevices.prototype;
  const { applyConstraints } = MediaStreamTrack.prototype;

  const values = (c) =>
    c && typeof c === "object" && !Array.isArray(c) ? [c.exact ?? c.ideal ?? c.min ?? []].flat() : [c ?? []].flat();

  const to720p = (video) => {
    const { width, height, aspectRatio, advanced, ...rest } = video === true ? {} : video;
    if (values(width)[0] >= WIDTH) return video;
    return { ...rest, width: { ideal: WIDTH }, height: { ideal: HEIGHT } };
  };

  const opensCamera = async (devices, video) => {
    const cameras = (await devices.enumerateDevices()).filter((d) => d.kind === "videoinput");
    const wanted = values(video.deviceId);
    const chosen = wanted.length ? cameras.filter((d) => wanted.includes(d.deviceId)) : cameras.slice(0, 1);
    return chosen.some((d) => CAMERA.test(d.label));
  };

  MediaDevices.prototype.getUserMedia = async function (constraints) {
    const video = constraints?.video;
    // 旧形式 (mandatory / optional) は新形式と混ぜられないので、開いた後で直す
    const modern = video && !video.mandatory && !video.optional;
    const request =
      modern && (await opensCamera(this, video)) ? { ...constraints, video: to720p(video) } : constraints;
    const stream = await getUserMedia.call(this, request);
    // 許可の前は機器の名前が空で見分けられないので、開いた後にも確かめる
    for (const track of stream.getVideoTracks()) {
      if (CAMERA.test(track.label) && track.getSettings().width < WIDTH) {
        await applyConstraints.call(track, to720p(true)).catch(() => {});
      }
    }
    return stream;
  };

  MediaStreamTrack.prototype.applyConstraints = function (constraints) {
    const ours = this.kind === "video" && CAMERA.test(this.label);
    return applyConstraints.call(this, ours ? to720p(constraints ?? {}) : constraints);
  };
})();
