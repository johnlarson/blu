import 'pyodide';
import * as react from 'react';
import * as reactDom from 'react-dom/client';
import * as util from '/_blu_internal/static/util.js';

bootstrapPyodide();

async function bootstrapPyodide() {
  const config = JSON.parse(document.getElementById('config').textContent);
  const pyodide = await loadPyodide({
    indexURL: new URL(config.pyodideIndexURL, location.href).href,
  });
  // Not new URL(), which would percent-encode micropip's {package_name} placeholder.
  // undefined (not null) when there's no mirror: Pyodide converts undefined to
  // None, but null to jsnull, which micropip can't use as an index URL.
  const pypiIndexURL = config.pypiIndexURL ? location.origin + config.pypiIndexURL : undefined;
  await Promise.all([
    unpackArchivePyodide('/_blu_internal/app_pkg.zip', './app', pyodide),
    unpackArchivePyodide('/_blu_internal/blu_pkg.zip', './blu', pyodide),
    pyodide.registerJsModule('_react', react),
    pyodide.registerJsModule('_react_dom', reactDom),
    pyodide.registerJsModule('_js_util', util),
    pyodide.loadPackage('micropip'),
  ]);
  await pyodide.pyimport('blu._client_main.pyodide').main(config.packages, pypiIndexURL)
}

async function unpackArchivePyodide(url, dest, pyodide) {
  const zipResponse = await fetch(url);
  const buffer = await zipResponse.arrayBuffer();
  await pyodide.unpackArchive(buffer, 'zip', { extractDir: dest });
}
