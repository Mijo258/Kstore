module.exports = {
  darkMode: 'class',
  // Widget classes are declared in store/forms.py, so the scanner must read it
  // as well as the templates. Rebuild with `npm run build:css` after editing.
  content: ['./templates/**/*.html', './store/forms.py'],
  corePlugins: { preflight: false },
  theme: {
    extend: {
      // The checkout glass uses 5-point opacity steps for hairline borders and
      // translucent walnut surfaces. Tailwind's default scale omits these, so
      // extend it once instead of writing arbitrary `/[0.15]` values everywhere.
      opacity: {
        15: '0.15',
        35: '0.35',
        45: '0.45',
        55: '0.55',
        65: '0.65',
        85: '0.85',
      },
    },
  },
};
