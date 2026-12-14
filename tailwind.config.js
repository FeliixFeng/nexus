module.exports = {
    content: ['./templates/**/*.html', './static/js/**/*.js'],
    darkMode: 'class',
    theme: {
        extend: {
            fontFamily: {
                sans: ['Inter', 'Noto Sans SC', 'system-ui', 'sans-serif'],
                mono: ['JetBrains Mono', 'monospace'],
                display: ['Space Grotesk', 'Inter', 'system-ui', 'sans-serif'],
            },
        },
    },
};
