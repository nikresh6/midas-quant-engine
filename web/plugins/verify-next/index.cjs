const fs = require('node:fs');
const path = require('node:path');
module.exports = {
  onPostBuild({constants, utils}) {
    const root = path.resolve(__dirname, '../..');
    const server = path.join(root, '.netlify/functions-internal/___netlify-server-handler');
    const edge = path.join(root, '.netlify/edge-functions/manifest.json');
    const publish = constants.PUBLISH_DIR;
    if (!fs.existsSync(path.join(server, '.next/BUILD_ID')) || !fs.existsSync(edge))
      return utils.build.failBuild('MiDAS requires the Next SSR function and authentication middleware.');
    for (const name of ['server', 'required-server-files.json', 'BUILD_ID']) {
      if (fs.existsSync(path.join(publish, name)))
        return utils.build.failBuild('Raw Next server files must not be published as static assets.');
    }
    if (!fs.existsSync(path.join(publish, '_next/static')))
      return utils.build.failBuild('Next adapter static assets are missing.');
    console.log('MiDAS verified: SSR, middleware and safe static publication are present.');
  }
};
