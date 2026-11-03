import path from "node:path";
import { fileURLToPath } from "node:url";
export default {
  poweredByHeader: false,
  reactStrictMode: true,
  outputFileTracingRoot: path.dirname(fileURLToPath(import.meta.url)),
};
