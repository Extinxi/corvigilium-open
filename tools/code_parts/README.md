`ui/page/code/parts.js` is CodeMirror 6 and xterm.js in one file, made from `entry.js`. To make it again, in an empty folder:

    npm i --ignore-scripts @codemirror/autocomplete@6.20.4 @codemirror/commands@6.11.2 @codemirror/lang-css@6.3.1 @codemirror/lang-html@6.4.12 @codemirror/lang-javascript@6.2.5 @codemirror/lang-json@6.0.2 @codemirror/lang-markdown@6.5.3 @codemirror/lang-python@6.2.1 @codemirror/language@6.13.1 @codemirror/legacy-modes@6.5.5 @codemirror/lint@6.9.8 @codemirror/merge@6.13.0 @codemirror/search@6.7.3 @codemirror/state@6.7.6 @codemirror/view@6.44.5 @lezer/highlight@1.2.5 @xterm/addon-fit@0.11.0 @xterm/xterm@6.0.0 codemirror@6.0.2 esbuild@0.28.2
    npx esbuild entry.js --bundle --minify --format=iife --global-name=Parts --target=es2022 --legal-comments=none --outfile=parts.js

Chosen instead of Monaco: a tenth of the size, it loads from one local file without workers, and it has the side-by-side view with an arrow for each part.
