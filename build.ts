export {};
const result = await Bun.build({
  entrypoints: ["app.ts"],
  minify: true,
  format: "iife",
});
if (!result.success) throw new AggregateError(result.logs);
const license = await Bun.file("node_modules/three/LICENSE").text();
const script = `/* ${license} */
${await result.outputs[0].text()}`;
const styles =
  (await Bun.file("editor.css").text()) +
  (await Bun.file("workshop.css").text());
const page = await Bun.file("editor.html").text();

await Bun.write(
  "dist/index.html",
  page.replace("/*style*/", () => styles).replace("/*app*/", () => script),
);
