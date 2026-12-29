import "./build";
const server = Bun.serve({
  hostname: "127.0.0.1",
  port: 4173,
  fetch(request) {
    const path = new URL(request.url).pathname;
    if (path === "/" || path === "/index.html")
      return new Response(Bun.file("dist/index.html"));
    return new Response("Not found", { status: 404 });
  },
});
console.log(server.url.href);
