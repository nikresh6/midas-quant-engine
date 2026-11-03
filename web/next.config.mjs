import path from "node:path";
import { fileURLToPath } from "node:url";
export default {
  poweredByHeader: false,
  // Netlify owns transport compression; avoid double decoding in its proxy.
  compress: false,
  reactStrictMode: true,
  outputFileTracingRoot: path.dirname(fileURLToPath(import.meta.url)),
};
