import * as zipJs from 'https://cdn.jsdelivr.net/npm/@zip.js/zip.js@2.11.4/+esm';
import * as react from 'https://esm.sh/react';
import * as reactDom from 'https://esm.sh/react-dom/client';
import { maxSatisfying } from 'https://cdn.jsdelivr.net/npm/@renovatebot/pep440@6.0.0/+esm';
import * as mp_mjs from '/_blu_internal/static/micropython.mjs'
import * as util from '/_blu_internal/static/util.js';

bootstrapMicroPython();

async function bootstrapMicroPython() {
  const mp = await mp_mjs.loadMicroPython();
  const config = JSON.parse(document.getElementById('config').textContent);
  await Promise.all([
    addPackageMicroPython('/_blu_internal/app_pkg.zip', '/app', mp),
    addPackageMicroPython('/_blu_internal/blu_pkg.zip', '/blu', mp),
    mpInstall('pathlib', mp),
    mpInstall('functools', mp),
    mpInstall('inspect', mp),
    mpInstall('logging', mp),
    mpInstall('base64', mp),
    mpInstall('types', mp),
    mpInstall('contextlib', mp),
    ...config.packages.map(x => mpInstall(x, mp)),
  ]);
  mp.registerJsModule('_react', react);
  mp.registerJsModule('_react_dom', reactDom);
  mp.registerJsModule('_js_util', util);
  await mp.pyimport('blu._client_main.micropython').main();
}

async function addPackageMicroPython(url, dest, mp) {
  const appZipResponse = await fetch(url);
  const appZipContent = await appZipResponse.blob();
  const zipFileReader = new zipJs.BlobReader(appZipContent);
  const zipReader = new zipJs.ZipReader(zipFileReader);
  mp.FS.mkdir(dest)
  for (const entry of await zipReader.getEntries()) {
    const fullPath = `${dest}/${entry.filename}`;
    if (entry.directory) {
    } else {
      const fArrayBuff = await entry.arrayBuffer();
      const text = new TextDecoder().decode(fArrayBuff);
      writeFileTree(fullPath, fArrayBuff, mp.FS);
    }
  }
  await zipReader.close();
}

const MP_PACKAGE_INDEX_ROOT = 'https://micropython.org/pi/v2'

let mpIndexPromise = null;

function getMpIndex() {
  if (!mpIndexPromise) {
    mpIndexPromise = fetch(`${MP_PACKAGE_INDEX_ROOT}/index.json`).then((r) => r.json());
  }
  return mpIndexPromise;
}

function parseRequirement(requirement) {
  const match = requirement.match(/^(.*?)((?:===|==|~=|!=|<=|>=|<|>).*)$/);
  if (!match) {
    return { name: requirement, specifier: null };
  }
  return { name: match[1].trim(), specifier: match[2].trim() };
}

async function resolveMpVersion(name, specifier) {
  if (!specifier) {
    return 'latest';
  }
  const index = await getMpIndex();
  const pkg = index.packages.find((p) => p.name === name);
  const versions = pkg?.versions?.py ?? [];
  const resolved = maxSatisfying(versions, specifier);
  if (!resolved) {
    throw new Error(`No version of ${name} matches ${specifier}`);
  }
  return resolved;
}

async function mpInstall(requirement, mp) {
  const { name: packageName, specifier } = parseRequirement(requirement);
  const version = await resolveMpVersion(packageName, specifier);
  const metadataUrl = `${MP_PACKAGE_INDEX_ROOT}/package/py/${packageName}/${version}.json`;
  const metadata = await (await fetch(metadataUrl)).json();
  for (const [name, hash] of metadata.hashes) {
    const fileUrl = `${MP_PACKAGE_INDEX_ROOT}/file/${hash.slice(0, 2)}/${hash}`;
    const content = await (await fetch(fileUrl)).arrayBuffer();
    const path = `/${name}`;
    writeFileTree(path, content, mp.FS);
  }
}

function writeFileTree(path, content, FS) {
  const dir = path.split('/').slice(0, -1).join('/');
  FS.mkdirTree(dir);
  FS.writeFile(path, content);
}
