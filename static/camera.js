async function post(path, data) {
  const r = await fetch("/api/" + path, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": $("meta[name=csrf]").content,
    },
    body: JSON.stringify(data),
  });
  if (!r.ok)
    throw Error(
      r.status === 403
        ? "This class is not assigned to you."
        : "Invalid or expired code. Refresh and try again.",
    );
  return r.json();
}
function loadScript(src) {
  return new Promise((ok, fail) => {
    let script = document.createElement("script");
    script.src = "/static/vendor/" + src + ".js";
    script.onload = ok;
    script.onerror = () => fail(Error("Could not load camera tools."));
    document.head.append(script);
  });
}
function suggest(id, method) {
  const row = $('.mark[data-id="' + id + '"]');
  if (!row) return;
  row.querySelector(".scan").textContent = method + " · review";
  if (!row.querySelector(":checked"))
    row.querySelector("[value=yes]").checked = true;
  update();
}
if ($("#qr"))
  $("#qr").onclick = async () => {
    const dialog = $("#show");
    try {
      const { token, image } = await post("qr/" + $("#qr").dataset.id, {});
      $("#code").src = image;
      dialog.showModal();
      let until = Date.now() + 120000;
      const seen = new Set();
      async function poll() {
        if (!dialog.open || dialog.dataset.token !== token) return;
        try {
          let ids = await post("scans", { token });
          if (!dialog.open || dialog.dataset.token !== token) return;
          for (let id of ids)
            if (!seen.has(id)) {
              suggest(id, "QR");
              seen.add(id);
            }
          $("#remaining").textContent =
            seen.size +
            " scanned · " +
            Math.max(0, Math.ceil((until - Date.now()) / 1000)) +
            " seconds left";
          if (Date.now() < until) setTimeout(poll, 2000);
        } catch {
          $("#remaining").textContent =
            "Check-in ended. Close and reopen for a new code.";
        }
      }
      dialog.dataset.token = token;
      poll();
    } catch (e) {
      alert(e.message);
    }
  };
let stream;
function stop() {
  stream?.getTracks().forEach((t) => t.stop());
}
addEventListener("pagehide", stop);
async function camera(dialog, facingMode) {
  dialog.showModal();
  dialog.onclose = stop;
  const video = dialog.querySelector("video");
  $(".feedback").textContent = "Starting camera…";
  if (!navigator.mediaDevices)
    throw Error("Camera access requires HTTPS or localhost.");
  stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode } });
  if (!dialog.open) {
    stop();
    return;
  }
  video.srcObject = stream;
  await video.play();
  return video;
}
if ($("#scan"))
  $("#scan").onclick = async () => {
    try {
      const v = await camera($("#reader"), "environment");
      if (!v) return;
      if (!window.jsQR) await loadScript("jsQR");
      const canvas = document.createElement("canvas"),
        ctx = canvas.getContext("2d", { willReadFrequently: true });
      canvas.width = v.videoWidth;
      canvas.height = v.videoHeight;
      $(".feedback").textContent = "Point the camera at the QR code.";
      while ($("#reader").open) {
        ctx.drawImage(v, 0, 0);
        const frame = ctx.getImageData(0, 0, canvas.width, canvas.height);
        const code = jsQR(frame.data, frame.width, frame.height);
        if (code) {
          stop();
          const result = await post("checkin", { token: code.data });
          $(".feedback").textContent =
            result.title + " · Check-in sent for teacher review.";
          return;
        }
        await new Promise((r) => setTimeout(r, 200));
      }
    } catch (e) {
      stop();
      $(".feedback").textContent = e.message;
    }
  };
const faces = new Map();
let ready;
async function models() {
  if (!window.faceapi) await loadScript("face-api");
  await Promise.all(
    [
      faceapi.nets.tinyFaceDetector,
      faceapi.nets.faceLandmark68TinyNet,
      faceapi.nets.faceRecognitionNet,
    ].map((n) => n.loadFromUri("/static/vendor")),
  );
}
if ($("#face")) {
  $("#face").onclick = async () => {
    $("#consent").checked = false;
    $("#recognize").disabled = $("#enroll").disabled = true;
    try {
      const v = await camera($("#match"), "user");
      if (!v) return;
      $(".feedback").textContent = "Loading face recognition…";
      await (ready ??= models());
      $(".feedback").textContent = faces.size + " enrolled in this tab.";
      $("#recognize").disabled = $("#enroll").disabled = false;
    } catch (e) {
      stop();
      ready = null;
      $(".feedback").textContent = e.message;
    }
  };
  $("#clear").onclick = () => {
    faces.clear();
    $(".feedback").textContent = "All descriptors cleared.";
  };
  for (let mode of ["enroll", "recognize"])
    $("#" + mode).onclick = async () => {
      try {
        if (!$("#consent").checked) throw Error("Confirm consent first.");
        const id = $("#who").value,
          name = $("#who").selectedOptions[0].text;
        $(".feedback").textContent = "Checking…";
        const results = await faceapi
          .detectAllFaces(
            $("#match video"),
            new faceapi.TinyFaceDetectorOptions(),
          )
          .withFaceLandmarks(true)
          .withFaceDescriptors();
        if (!$("#match").open || !$("#consent").checked) return;
        if (results.length !== 1)
          throw Error("Show exactly one face in good light.");
        const descriptor = results[0].descriptor;
        if (mode === "enroll") {
          faces.set(id, { descriptor, name });
          $(".feedback").textContent = "Enrolled " + name;
        } else {
          const sorted = Array.from(faces, ([id, v]) => ({
            id,
            name: v.name,
            d: faceapi.euclideanDistance(v.descriptor, descriptor),
          })).sort((a, b) => a.d - b.d);
          const match = sorted[0];
          if (
            !match ||
            match.d > 0.48 ||
            (sorted[1] && sorted[1].d - match.d < 0.06)
          )
            throw Error("No clear match. Verify manually.");
          $(".feedback").textContent = "Possible match: " + match.name;
          if (
            confirm(
              "Verify identity: " +
                match.name +
                "? Suggest present for review?",
            )
          )
            suggest(match.id, "Face");
        }
      } catch (e) {
        $(".feedback").textContent = e.message;
      }
    };
}
