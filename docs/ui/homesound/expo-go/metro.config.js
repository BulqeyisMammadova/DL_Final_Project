const { getDefaultConfig } = require('expo/metro-config');
require('./prepare-ui.cjs');
module.exports = getDefaultConfig(__dirname);
