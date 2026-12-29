export {};
const result = await Bun.build({
  entrypoints: ["src/editor/app.ts"],
  minify: true,
  format: "iife",
});
if (!result.success) throw new AggregateError(result.logs);
const license = await Bun.file("node_modules/three/LICENSE").text();
const script = `/* ${license} */
${await result.outputs[0].text()}`;
const styles =
  (await Bun.file("src/editor/editor.css").text()) +
  (await Bun.file("src/editor/workshop.css").text());
const page = await Bun.file("src/editor/editor.html").text();

await Bun.write(
  "dist/index.html",
  page.replace("/*style*/", () => styles).replace("/*app*/", () => script),
);
