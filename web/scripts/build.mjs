// Builds the web app into dist/, which the Pages server serves.
//   node scripts/build.mjs           production build (minified)
//   node scripts/build.mjs --watch   rebuild on change (VS Code runs this before starting the server)
//
// In watch mode it prints plain "[watch] build started" / "[watch] build finished" lines.
// VS Code's pre-launch task waits for "build finished", so the server starts after the first build.
import { build, context } from 'esbuild';
import { watch as watchFile } from 'node:fs';
import { copyFile, mkdir, readFile, rm, writeFile } from 'node:fs/promises';

const watch = process.argv.includes('--watch');

const announce = {
  name: 'announce',
  setup(b) {
    b.onStart(() => console.log('[watch] build started'));
    b.onEnd((result) => {
      if (result.errors.length) console.log(`✘ [ERROR] ${result.errors.length} error(s), see above`);
      console.log('[watch] build finished');
    });
  },
};

const options = {
  // The visual editor (GrapesJS, about 1 MB) and the writing editor (Milkdown) are chunks of their
  // own, loaded only when they're opened.
  entryPoints: { app: 'src/main.tsx' },
  bundle: true,
  format: 'esm',
  splitting: true,
  target: 'es2022',
  outdir: 'dist',
  chunkNames: 'chunks/[name]-[hash]',
  jsx: 'automatic',
  jsxImportSource: 'preact',
  sourcemap: true,
  minify: !watch,
  logLevel: watch ? 'warning' : 'info',
  plugins: watch ? [announce] : [],
};

const STATIC = [
  ['index.html', 'dist/index.html'],
  // Each person's look, for Pages on its own: a copy of StudioHub's /_hub/look.js.
  ['src/look.js', 'dist/look.js'],
  ['node_modules/grapesjs/dist/css/grapes.min.css', 'dist/grapes.css'],
];
// The shared look (@studioapps/ui) first, then Pages' own styles on top of it.
const STYLES = ['node_modules/@studioapps/ui/src/ui.css', 'node_modules/@studioapps/ui/src/app.css', 'src/styles.css'];
const styles = async () => writeFile('dist/styles.css', (await Promise.all(STYLES.map((f) => readFile(f, 'utf8')))).join('\n'));

await rm('dist/chunks', { recursive: true, force: true });
await mkdir('dist', { recursive: true });
for (const [from, to] of STATIC) await copyFile(from, to);
await styles();
if (watch) {
  await (await context(options)).watch();
  // esbuild only watches the code, so copy the page and styles again whenever they change.
  for (const [from, to] of STATIC) {
    watchFile(from, () => copyFile(from, to).then(() => console.log(`[watch] copied ${from}`)).catch(() => {}));
  }
  watchFile('src/styles.css', () => styles().then(() => console.log('[watch] styles')).catch(() => {}));
} else {
  await build(options);
}

// The writing editor's styles (Milkdown Crepe), loaded only when it opens.
await build({ entryPoints: { writer: 'src/writer.css' }, bundle: true, outdir: 'dist', minify: !watch, logLevel: 'warning',
              loader: { '.woff2': 'file', '.woff': 'file', '.svg': 'dataurl' } });
