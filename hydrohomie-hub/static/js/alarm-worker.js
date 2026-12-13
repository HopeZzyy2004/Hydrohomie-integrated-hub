// Keeps the SOS check running on time even when the browser tab is in the background.
var timer = null;
onmessage = function (e) {
  if (e.data === "start" && !timer) {
    timer = setInterval(function () { postMessage("tick"); }, 3000);
  }
};
