# Formero

Build editable profiles and animated machines for the web and Blender.
Change dimensions and inspect assemblies in the browser. Define new parts
and shots in TypeScript.

```sh
bun install --frozen-lockfile
bun run dev
```

Open [the editor](http://127.0.0.1:4173) in a WebGL 2 browser. Choose **Kestrel aircraft**,
select **Crosswind film** and press **Play**. Scrub to six seconds for the
cockpit view. **Export animated GLB** saves the sequence with the current
paint and wing settings. Clear **Crosswind film** to export just the aircraft.

- Trace a profile and save its dimensions as JSON.
- Inspect the aircraft in four assembly stages.
- Export the motion to Blender or render a silent MP4.

See the [manual](docs/readme.md) for the build, scene code and checks.
