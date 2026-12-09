// Visitor home page: on a wide screen the clip plays beside the sign-up buttons.
// On a tablet or phone it waits behind the "Watch the demo" button, so it costs no data until asked for.
(() => {
  const box = document.querySelector(".demo-box");
  const video = box.querySelector("video");
  const wide = matchMedia("(min-width: 1025px)");
  const play = () => video.play().catch(() => {});  // a battery saver may refuse; the play control still works

  document.querySelector(".demo-open").addEventListener("click", () => { box.showModal(); play(); });
  box.addEventListener("close", () => video.pause());
  const arrange = () => {
    if (box.open) box.close();
    if (wide.matches) play(); else video.pause();
  };
  wide.addEventListener("change", arrange);
  arrange();
})();
