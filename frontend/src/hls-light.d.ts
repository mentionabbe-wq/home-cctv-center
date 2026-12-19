// hls.js/light memakai API yang sama dengan build penuh (tanpa subtitle, audio alternatif & DRM).
declare module "hls.js/light" {
  export * from "hls.js";
  export { default } from "hls.js";
}
