module.exports = {
  root: true,
  extends: '@react-native',
  ignorePatterns: ['demo/dist/'],
  overrides: [
    { files: ['demo/**'], env: { browser: true }, rules: { 'react-native/no-inline-styles': 'off' } },
  ],
};
