// Builds the web app into dist/, which the PublishStudio server serves.
//   node scripts/build.mjs           production build (minified)
//   node scripts/build.mjs --watch   rebuild on change (VS Code runs this before starting the server)
//
// In watch mode it prints plain "[watch] build started" / "[watch] build finished" lines.
// VS Code's pre-launch task waits for "build finished", so the server starts after the first build.
import { build, context } from 'esbuild';
import { watch as watchFile } from 'node:fs';
import { copyFile, mkdir } from 'node:fs/promises';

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
  entryPoints: ['src/main.tsx'],
  bundle: true,
  format: 'esm',
  target: 'es2022',
  outfile: 'dist/app.js',
  jsx: 'automatic',
  jsxImportSource: 'preact',
  sourcemap: true,
  minify: !watch,
  logLevel: watch ? 'warning' : 'info',
  plugins: watch ? [announce] : [],
};

const STATIC = [['index.html', 'dist/index.html'], ['src/styles.css', 'dist/styles.css']];

await mkdir('dist', { recursive: true });
for (const [from, to] of STATIC) await copyFile(from, to);
if (watch) {
  await (await context(options)).watch();
  // esbuild only watches the code, so copy the page and styles again whenever they change.
  for (const [from, to] of STATIC) {
    watchFile(from, () => copyFile(from, to).then(() => console.log(`[watch] copied ${from}`)).catch(() => {}));
  }
} else {
  await build(options);
}
