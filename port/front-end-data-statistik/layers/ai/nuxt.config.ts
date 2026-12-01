import { fileURLToPath } from "node:url";

const dari = (p: string) => fileURLToPath(new URL(p, import.meta.url));

// Layer fitur ai (SPEC Jakpar AI §5): halaman /ai dan dock Jakpar AI. Komponen berawalan `Ai`.
// ai.css salinan byte-per-byte features/ai/ai.css v2; di v2 ikut dimuat di semua halaman lewat dock.
export default defineNuxtConfig({
  css: [dari("./assets/ai.css")],
  components: [{ path: dari("./components"), pathPrefix: false }],
});
