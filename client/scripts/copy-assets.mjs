// Copies the files that are loaded by address instead of being bundled into public/:
// Swagger UI for /api/docs, and the decoders and fonts PDF.js fetches when a PDF needs them.
import { cpSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("..", import.meta.url));

/** The licences of everything the page ships, in one file at /licenses.txt; they ask to travel with the code. */
function writeLicenses() {
  const { dependencies } = JSON.parse(readFileSync(`${root}package.json`, "utf8"));
  const texts = Object.keys(dependencies).map((name) => {
    const { version } = JSON.parse(readFileSync(`${root}node_modules/${name}/package.json`, "utf8"));
    const text = readFileSync(`${root}node_modules/${name}/LICENSE`, "utf8").trim();
    return `===== ${name} ${version} =====\n\n${text}\n`;
  });
  writeFileSync(`${root}public/licenses.txt`, texts.join("\n"));
}

/** Empties and fills a folder below public/ from a package in node_modules. */
function copy(packageName, names, target) {
  const folder = `${root}public/${target}`;
  rmSync(folder, { recursive: true, force: true });
  mkdirSync(folder, { recursive: true });
  for (const name of names) {
    cpSync(`${root}node_modules/${packageName}/${name}`, `${folder}/${name}`, { recursive: true });
  }
}

copy("pdfjs-dist", ["wasm", "cmaps", "standard_fonts", "iccs", "LICENSE"], "pdfjs");
copy("swagger-ui-dist", ["swagger-ui.css", "swagger-ui-bundle.js", "LICENSE"], "swagger");
writeFileSync(
  `${root}public/swagger/start.js`,
  `// The header tells the server that a change comes from its own page.
window.ui = SwaggerUIBundle({
  url: "/api/openapi.json",
  dom_id: "#swagger-ui",
  deepLinking: true,
  validatorUrl: null,
  requestInterceptor: (request) => {
    request.headers["X-Feschtgsport"] = "1";
    return request;
  },
});
`,
);
writeLicenses();
